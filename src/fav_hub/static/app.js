/* Alpine.js 主组件 —— 由 index.html 中 x-data="app()" 引入 */
function app() {
  return {
    // === providers ===
    allProviders: [],         // [{name, label, color, configured}]
    statuses: {},             // {jike: CrawlJobOut, weibo: ...}
    statusTimer: null,

    // === 数据 ===
    items: [],
    authors: [],
    total: 0,
    loading: false,
    detail: null,
    pageInput: 1,

    filters: {
      page: 1,
      size: 20,
      platforms: [],         // 多选，空数组表示全部
      author: '',
      keyword: '',
      type: '',
      has_image: false,
      date_from: '',
      date_to: '',
      order: 'collected_desc',
    },

    get totalPages() {
      return Math.max(1, Math.ceil(this.total / this.filters.size));
    },

    async init() {
      await this.loadHealth();
      // 默认勾选已启用的 provider；若都没启用则不勾选（=全部）
      const enabled = this.allProviders.filter(p => p.configured).map(p => p.name);
      this.filters.platforms = enabled;
      await Promise.all([this.refreshStatuses(), this.reload(), this.loadAuthors()]);
    },

    async loadHealth() {
      try {
        const r = await fetch('/healthz');
        if (!r.ok) return;
        const data = await r.json();
        this.allProviders = data.all_providers || [];
      } catch (e) {
        console.error('健康检查失败', e);
      }
    },

    // === 列表加载 ===
    async reload() {
      this.loading = true;
      const q = new URLSearchParams();
      q.set('page', this.filters.page);
      q.set('size', this.filters.size);
      if (this.filters.platforms.length) q.set('platforms', this.filters.platforms.join(','));
      if (this.filters.author) q.set('author', this.filters.author);
      if (this.filters.keyword) q.set('keyword', this.filters.keyword);
      if (this.filters.type) q.set('type', this.filters.type);
      if (this.filters.has_image) q.set('has_image', 'true');
      if (this.filters.date_from) q.set('from', this.filters.date_from);
      if (this.filters.date_to) q.set('to', this.filters.date_to);
      if (this.filters.order) q.set('order', this.filters.order);

      try {
        const r = await fetch(`/api/favorites?${q.toString()}`);
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const data = await r.json();
        this.items = data.items;
        this.total = data.total;
        this.pageInput = this.filters.page;
      } catch (e) {
        console.error('加载列表失败', e);
      } finally {
        this.loading = false;
      }
    },

    async loadAuthors() {
      try {
        const r = await fetch('/api/favorites/authors?limit=200');
        if (r.ok) this.authors = await r.json();
      } catch (e) {
        console.error('加载作者失败', e);
      }
    },

    goPage(p) {
      const max = this.totalPages;
      this.filters.page = Math.min(Math.max(1, p), max);
      this.reload();
    },

    jumpPage() {
      const n = parseInt(this.pageInput, 10);
      if (!Number.isFinite(n) || n < 1) {
        this.pageInput = this.filters.page;
        return;
      }
      this.goPage(n);
    },

    resetFilters() {
      const enabled = this.allProviders.filter(p => p.configured).map(p => p.name);
      this.filters = {
        ...this.filters,
        page: 1,
        platforms: enabled,
        author: '',
        keyword: '',
        type: '',
        has_image: false,
        date_from: '',
        date_to: '',
        order: 'collected_desc',
      };
      this.reload();
    },

    async openDetail(fav) {
      this.detail = fav;
    },

    // === 多 platform 状态 ===
    async refreshStatuses() {
      try {
        const r = await fetch('/api/crawl/statuses');
        if (!r.ok) return;
        this.statuses = await r.json();
      } catch (e) {
        console.error('状态查询失败', e);
      }
    },

    async triggerCrawl(platform, mode) {
      try {
        const r = await fetch(`/api/crawl?platform=${encodeURIComponent(platform)}`, {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({ mode }),
        });
        if (r.status === 401) {
          this.statuses = {
            ...this.statuses,
            [platform]: { ...(this.statuses[platform] || {}), status: 'auth_error' },
          };
          return;
        }
        if (r.status === 409) {
          alert(`${this.platformLabel(platform)} 已有一次爬取在进行中`);
          return;
        }
        if (!r.ok) {
          alert(`触发失败：HTTP ${r.status}`);
          return;
        }
        const job = await r.json();
        this.statuses = { ...this.statuses, [platform]: job };
        this.startPolling();
      } catch (e) {
        alert(`触发失败：${e.message}`);
      }
    },

    startPolling() {
      if (this.statusTimer) return;
      this.statusTimer = setInterval(async () => {
        await this.refreshStatuses();
        const anyRunning = Object.values(this.statuses).some(s => s?.status === 'running');
        if (!anyRunning) {
          clearInterval(this.statusTimer);
          this.statusTimer = null;
          await this.reload();
          await this.loadAuthors();
        }
      }, 2000);
    },

    // === 平台元数据 ===
    platformLabel(name) {
      const p = this.allProviders.find(x => x.name === name);
      if (p) return p.label;
      return { jike: '即刻', weibo: '微博' }[name] || name || '?';
    },

    // Tailwind CDN 不支持运行时拼接 class，必须用预定义字面量映射
    platformBadgeClass(name) {
      return ({
        jike: 'bg-amber-100 text-amber-700',
        weibo: 'bg-red-100 text-red-700',
      })[name] || 'bg-slate-100 text-slate-600';
    },

    statusChipClass(status) {
      return ({
        success: 'bg-emerald-100 text-emerald-700',
        idle: 'bg-emerald-100 text-emerald-700',
        running: 'bg-amber-100 text-amber-700 animate-pulse',
        failed: 'bg-red-100 text-red-700',
        auth_error: 'bg-red-100 text-red-700',
      })[status] || 'bg-slate-100 text-slate-500';
    },

    statusLabel(status, configured) {
      if (!configured) return '未配置';
      return ({
        success: '✓',
        idle: '空闲',
        running: '爬取中',
        failed: '✗ 失败',
        auth_error: '✗ 鉴权失效',
      })[status] || '空闲';
    },

    // 跳回原平台 —— 按 fav.platform 分发
    platformUrl(fav) {
      if (!fav) return '#';
      const ext = fav.external_id || fav.jike_id;
      if (!ext) return '#';
      if (fav.platform === 'jike') {
        const path = fav.type === 'REPOST' ? 'repost' : 'originalPost';
        return `https://web.okjike.com/${path}/${ext}`;
      }
      if (fav.platform === 'weibo') {
        if (fav.user?.username) {
          return `https://weibo.com/${fav.user.username}/${ext}`;
        }
        return 'https://weibo.com/';
      }
      return '#';
    },

    // === 格式化 ===
    formatDate(s) {
      if (!s) return '';
      const d = new Date(s);
      return d.toLocaleString('zh-CN', { hour12: false });
    },
  };
}
