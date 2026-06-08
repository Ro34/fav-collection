"""爬取编排（平台无关）—— 每个 provider 一个 CrawlerService 单例 + 独立锁."""
from __future__ import annotations

import asyncio
import logging
import traceback
from datetime import datetime, timedelta
from typing import Literal

from sqlmodel import Session, select

from ..config import Settings
from ..database import engine
from ..exceptions import AuthError, CrawlBusyError
from ..models import CrawlJob
from .base import Provider
from .common import upsert

log = logging.getLogger(__name__)

Mode = Literal["incremental", "full"]

# 内存 lock 没释放但 db 里有 running 任务超过这个时长，视为僵尸自动复位
# （正常爬取 4567 条约 4 分钟，给到 10 分钟兜底）
ZOMBIE_JOB_TIMEOUT = timedelta(minutes=10)


class CrawlerService:
    """同一时刻只允许一次该 platform 的爬取；不同 platform 互不阻塞."""

    def __init__(self, provider: Provider, settings: Settings):
        self._provider = provider
        self._settings = settings
        self._lock = asyncio.Lock()

    @property
    def platform(self) -> str:
        return self._provider.name

    @property
    def is_running(self) -> bool:
        return self._lock.locked()

    def _reap_zombie_jobs(self, session: Session) -> int:
        """把 db 中超时仍 running 的 job 标为 failed（适配进程重启 / lock 卡死场景）.

        返回复位的条数. 仅处理当前 platform 的任务.
        """
        cutoff = datetime.utcnow() - ZOMBIE_JOB_TIMEOUT
        stale = session.exec(
            select(CrawlJob)
            .where(
                CrawlJob.platform == self._provider.name,
                CrawlJob.status == "running",
                CrawlJob.started_at < cutoff,
            )
        ).all()
        for job in stale:
            job.status = "failed"
            job.stop_reason = "zombie_reaped"
            job.error_message = (
                f"任务超过 {ZOMBIE_JOB_TIMEOUT} 仍未结束，"
                "可能是上次进程崩溃或 lock 卡死；已自动复位。"
            )
            job.finished_at = datetime.utcnow()
            session.add(job)
        if stale:
            session.commit()
            log.warning(
                "[%s] 复位 %d 条僵尸 job: %s",
                self.platform, len(stale), [j.id for j in stale],
            )
        return len(stale)

    async def trigger(self, mode: Mode) -> CrawlJob:
        """同步建一条 CrawlJob 返回；实际爬取交给后台任务调 run()."""
        if self.is_running:
            raise CrawlBusyError(f"{self._provider.label} 已有一次爬取在进行中")
        with Session(engine) as session:
            # 复位僵尸 job —— 处理 lock 状态卡死等边缘情况
            self._reap_zombie_jobs(session)
            job = CrawlJob(platform=self._provider.name, mode=mode, status="running")
            session.add(job)
            session.commit()
            session.refresh(job)
            return job

    async def run(self, job_id: int, mode: Mode) -> None:
        if self._lock.locked():
            log.warning("[%s] run() 时锁已占用，跳过 job_id=%s", self.platform, job_id)
            return
        async with self._lock:
            await self._do_crawl(job_id, mode)

    async def _do_crawl(self, job_id: int, mode: Mode) -> None:
        log.info("[%s] 开始爬取 job_id=%s mode=%s", self.platform, job_id, mode)
        with Session(engine) as session:
            job = session.get(CrawlJob, job_id)
            if job is None:
                log.error("[%s] CrawlJob %s 不存在", self.platform, job_id)
                return
            try:
                async with self._provider.make_client(self._settings) as client:
                    await self._paginate(client=client, session=session, job=job, mode=mode)
                job.status = "success"
            except AuthError as e:
                log.warning("[%s] 鉴权失败: %s", self.platform, e)
                session.rollback()
                job = session.get(CrawlJob, job_id) or job
                job.status = "auth_error"
                job.stop_reason = "auth_error"
                job.error_message = str(e)
            except RuntimeError as e:
                log.exception("[%s] 爬取失败", self.platform)
                session.rollback()
                job = session.get(CrawlJob, job_id) or job
                job.status = "failed"
                job.stop_reason = "failed"
                job.error_message = str(e)
            except Exception as e:  # noqa: BLE001
                log.exception("[%s] 未预期异常", self.platform)
                session.rollback()
                job = session.get(CrawlJob, job_id) or job
                job.status = "failed"
                job.stop_reason = "failed"
                job.error_message = f"{type(e).__name__}: {e}\n{traceback.format_exc()[:1000]}"
            finally:
                job.finished_at = datetime.utcnow()
                try:
                    session.add(job)
                    session.commit()
                except Exception:  # noqa: BLE001 即使 commit 也失败也不能让任务永远 running
                    log.exception("[%s] commit job status 失败，强制回滚后重试", self.platform)
                    session.rollback()
                    # 用新会话写最终状态，绕开当前脏 session
                    with Session(engine) as fresh:
                        fresh_job = fresh.get(CrawlJob, job_id)
                        if fresh_job:
                            fresh_job.status = job.status
                            fresh_job.stop_reason = job.stop_reason
                            fresh_job.error_message = job.error_message
                            fresh_job.finished_at = job.finished_at
                            fresh.add(fresh_job)
                            fresh.commit()
                log.info(
                    "[%s] 爬取结束 job_id=%s status=%s 新增=%s 更新=%s 页=%s",
                    self.platform, job_id, job.status, job.items_new,
                    job.items_updated, job.pages_fetched,
                )

    async def _paginate(self, *, client, session: Session, job: CrawlJob, mode: Mode) -> None:
        load_more_key = None
        max_pages = self._settings.max_pages_full
        interval = self._settings.request_interval_ms / 1000
        dry_streak = 0

        for _ in range(max_pages):
            nodes, next_key = await client.fetch_page(load_more_key)
            job.pages_fetched += 1
            job.items_fetched += len(nodes)

            page_new = 0
            for node in nodes:
                try:
                    fav_dict = self._provider.parser.parse(node)
                except Exception:  # noqa: BLE001 解析失败不应该中断整页
                    log.exception("[%s] parse 单节点失败，跳过", self.platform)
                    continue
                action, _ = upsert(session, self._provider.name, fav_dict)
                if action == "created":
                    job.items_new += 1
                    page_new += 1
                elif action == "updated":
                    job.items_updated += 1

            session.add(job)
            session.commit()

            if mode == "incremental":
                if page_new == 0 and len(nodes) > 0:
                    dry_streak += 1
                    if dry_streak >= self._provider.incremental_dry_pages:
                        job.stop_reason = "hit_existing"
                        break
                else:
                    dry_streak = 0

            if not next_key or not nodes:
                job.stop_reason = "has_next_false"
                break

            load_more_key = next_key
            await asyncio.sleep(interval)
        else:
            job.stop_reason = "max_pages"
