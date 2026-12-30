/* 优衣查价 · 前端应用（原生 JS，无外部依赖） */
(function () {
  "use strict";

  const mainEl = document.getElementById("main");
  const toastEl = document.getElementById("toast");
  const navCountEl = document.getElementById("navWatchCount");
  const navLinks = Array.from(document.querySelectorAll(".main-nav a"));

  const TZ = "Asia/Shanghai";
  const DATE_TIME_FMT = new Intl.DateTimeFormat("en-GB", {
    timeZone: TZ,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });

  const PLACEHOLDER_IMG =
    "data:image/svg+xml;charset=utf-8," +
    encodeURIComponent(
      '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 380">' +
        '<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#f4efe7"/><stop offset="1" stop-color="#e8dfd2"/></linearGradient></defs>' +
        '<rect width="320" height="380" fill="url(#g)"/>' +
        '<circle cx="160" cy="160" r="44" fill="#fffdf9" opacity=".8"/>' +
        '<path d="M142 168l12-14 10 10 8-8 12 12" fill="none" stroke="#a79d8f" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>' +
        '<circle cx="147" cy="147" r="4" fill="#a79d8f"/>' +
        '<text x="160" y="232" text-anchor="middle" font-family="sans-serif" font-size="16" fill="#8d8376">暂无商品图</text>' +
      "</svg>"
    );

  const ICONS = {
    search:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="11" cy="11" r="7"></circle><path d="m20 20-3.2-3.2"></path></svg>',
    heart:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path class="heart-path" d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1.1-1.1a5.5 5.5 0 0 0-7.8 7.8l1.1 1.1L12 21.2l7.8-7.7 1.1-1.1a5.5 5.5 0 0 0-.1-7.8Z"></path></svg>',
    back:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 12H5"></path><path d="m11 18-6-6 6-6"></path></svg>',
    refresh:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 0 1-15.5 6.2L3 16"></path><path d="M3 21v-5h5"></path><path d="M3 12a9 9 0 0 1 15.5-6.2L21 8"></path><path d="M21 3v5h-5"></path></svg>',
    external:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17 17 7"></path><path d="M8 7h9v9"></path></svg>',
    copy:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="9" y="9" width="11" height="11" rx="2"></rect><path d="M5 15V6a2 2 0 0 1 2-2h9"></path></svg>',
    clock:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"></circle><path d="M12 7v5l3 2"></path></svg>',
    alert:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.3 3.6 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.6a2 2 0 0 0-3.4 0Z"></path><path d="M12 9v4"></path><path d="M12 17h.01"></path></svg>',
    trash:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"></path><path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"></path><path d="m19 6-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"></path><path d="M10 11v6"></path><path d="M14 11v6"></path></svg>',
    check:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"></circle><path d="m8.5 12.2 2.4 2.4 4.6-5"></path></svg>',
    trendDown:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m3 7 6 6 4-4 8 8"></path><path d="M21 11v6h-6"></path></svg>',
    chart:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 19V5"></path><path d="M4 19h16"></path><path d="m7 15 4-4 3 2 5-6"></path></svg>',
  };

  const LABEL_META = {
    time_doptimal: { text: "限时特优", cls: "tag-red" },
    limited_offer: { text: "限时特优", cls: "tag-red" },
    concessional_rate: { text: "超值精选", cls: "tag-orange" },
    new_product: { text: "新品", cls: "tag-green" },
    new_arrival: { text: "新品", cls: "tag-green" },
    multi_buy: { text: "组合购", cls: "tag-ink" },
  };

  const DEAL_TIER_LABELS = {
    good: "好价购买",
    needed: "按需购买",
    cautious: "谨慎购买",
  };
  const DEAL_TIER_ORDER = ["good", "needed", "cautious", "all"];
  const DEAL_GENDER_ORDER = ["女装", "男装", "童装", "婴幼儿"];

  const COLOR_MAP = [
    ["米白", "#efe6d2"],
    ["奶油", "#f0e2c0"],
    ["深灰", "#4c4b49"],
    ["浅灰", "#b7b3ac"],
    ["深咖", "#5e4537"],
    ["深棕", "#6b4a37"],
    ["藏青", "#24324b"],
    ["藏蓝", "#24324b"],
    ["深蓝", "#2e4a70"],
    ["浅蓝", "#9db8d1"],
    ["牛仔蓝", "#56738c"],
    ["牛仔", "#56738c"],
    ["宝蓝", "#2e5fa3"],
    ["天蓝", "#8bb8da"],
    ["米色", "#d8c5a0"],
    ["杏色", "#e6c49f"],
    ["杏", "#e6c49f"],
    ["卡其", "#b59a6d"],
    ["驼色", "#b58258"],
    ["驼", "#b58258"],
    ["棕色", "#80573d"],
    ["棕", "#80573d"],
    ["咖", "#765440"],
    ["酒红", "#7e2a38"],
    ["砖红", "#a64436"],
    ["正红", "#bb342c"],
    ["红色", "#bb342c"],
    ["红", "#bb342c"],
    ["珊瑚", "#dd8a72"],
    ["橘", "#d88143"],
    ["橙", "#d88143"],
    ["姜黄", "#d4a13e"],
    ["黄色", "#e1bc56"],
    ["黄", "#e1bc56"],
    ["浅粉", "#efc6ce"],
    ["皮粉", "#e6bfc0"],
    ["紫红", "#8d4d64"],
    ["香芋紫", "#b6a3c9"],
    ["紫色", "#80659a"],
    ["紫", "#80659a"],
    ["军绿", "#576341"],
    ["橄榄", "#73744b"],
    ["墨绿", "#294b3d"],
    ["浅绿", "#a9c8a8"],
    ["绿色", "#5b8159"],
    ["绿", "#5b8159"],
    ["黑色", "#23211f"],
    ["黑", "#23211f"],
    ["白色", "#f5f2ea"],
    ["白", "#f5f2ea"],
    ["本色", "#e8ddc7"],
    ["灰", "#93908a"],
    ["蓝", "#4a77ab"],
    ["粉", "#e4a8b4"],
    ["条纹", "#b9a996"],
    ["花", "#c8b8a4"],
  ];

  const STATE = {
    routeToken: 0,
    routeName: "",
    status: null,
    watchlist: null,
    search: null,
    detail: null,
    deals: null,
    dealFilterTier: "good",
    dealGender: "all",
    dealCategory: "all",
    dealVisibleCount: 24,
    dealsRefreshing: false,
    pendingIds: new Set(),
    refreshing: false,
    detailRefreshing: false,
    toastTimer: null,
    resizeTimer: null,
  };

  class ApiError extends Error {
    constructor(message, status) {
      super(message);
      this.name = "ApiError";
      this.status = status;
    }
  }

  const ESC_MAP = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return ESC_MAP[ch];
    });
  }

  function icon(name, className) {
    const raw = ICONS[name] || "";
    if (!className) return raw;
    return raw.replace("<svg ", '<svg class="' + className + '" ');
  }

  function imgSrc(url) {
    const text = String(url || "");
    if (!text) return PLACEHOLDER_IMG;
    if (text.indexOf("data:") === 0 || text.indexOf("/") === 0) return text;
    return "/api/image?url=" + encodeURIComponent(text);
  }

  function fmtPrice(value) {
    if (value === null || value === undefined || value === "") return "—";
    const n = Number(value);
    if (!Number.isFinite(n)) return "—";
    if (Number.isInteger(n)) return String(n);
    return n.toFixed(2).replace(/\.?0+$/, "");
  }

  function fmtCount(value) {
    const n = Number(value || 0);
    if (!Number.isFinite(n)) return "0";
    return n.toLocaleString("zh-CN");
  }

  function formatDiscount(value) {
    if (value === null || value === undefined || value === "") return "";
    const n = Number(value);
    if (!Number.isFinite(n) || n <= 0 || n >= 1) return "";
    return (Math.round(n * 100) / 10).toFixed(1).replace(/\.0$/, "") + "折";
  }

  function dateParts(ts) {
    const seconds = Number(ts);
    if (!Number.isFinite(seconds)) return null;
    const d = new Date(seconds * 1000);
    if (Number.isNaN(d.getTime())) return null;
    const out = {};
    DATE_TIME_FMT.formatToParts(d).forEach(function (part) {
      if (part.type !== "literal") out[part.type] = part.value;
    });
    return out;
  }

  function fmtDateTime(ts) {
    const p = dateParts(ts);
    if (!p) return "—";
    return p.year + "-" + p.month + "-" + p.day + " " + p.hour + ":" + p.minute;
  }

  function fmtDateAuto(ts) {
    const p = dateParts(ts);
    if (!p) return "—";
    const now = dateParts(Math.floor(Date.now() / 1000));
    if (now && p.year === now.year) return p.month + "-" + p.day;
    return p.year + "-" + p.month + "-" + p.day;
  }

  function fmtRelative(ts) {
    const seconds = Number(ts);
    if (!Number.isFinite(seconds)) return "—";
    const diff = Date.now() - seconds * 1000;
    if (diff < 60 * 1000) return "刚刚";
    if (diff < 3600 * 1000) return Math.floor(diff / 60000) + " 分钟前";
    if (diff < 86400 * 1000) return Math.floor(diff / 3600000) + " 小时前";
    if (diff < 7 * 86400 * 1000) return Math.floor(diff / 86400000) + " 天前";
    return fmtDateTime(seconds).slice(0, 10);
  }

  function formatInterval(seconds) {
    const s = Number(seconds || 0);
    if (!s) return "—";
    if (s % 86400 === 0) return s / 86400 + " 天";
    if (s % 3600 === 0) return s / 3600 + " 小时";
    if (s >= 3600) return (s / 3600).toFixed(1).replace(/\.0$/, "") + " 小时";
    return Math.round(s / 60) + " 分钟";
  }

  function promoText(product) {
    const end = Number(product && product.promo_end);
    if (!Number.isFinite(end) || end <= 0) return "";
    const nowMs = Date.now();
    if (end * 1000 <= nowMs) return "";
    const p = dateParts(end);
    const now = dateParts(Math.floor(nowMs / 1000));
    if (!p || !now) return "";
    const timeText = p.hour + ":" + p.minute;
    const dateText =
      p.year === now.year
        ? Number(p.month) + "月" + Number(p.day) + "日 " + timeText
        : p.year + "年" + Number(p.month) + "月" + Number(p.day) + "日 " + timeText;
    const remainDays = Math.ceil((end * 1000 - nowMs) / 86400000);
    let tail = "不足 1 天";
    if (remainDays > 1) tail = "还剩约 " + remainDays + " 天";
    else if (remainDays === 1) tail = "今天截止";
    const prefix = (product && product.status_label) || "促销";
    return prefix + "至 " + dateText + " · " + tail;
  }

  function colorHex(color) {
    const text = ((color && color.color_name) || "") + " " + ((color && color.style_text) || "");
    for (let i = 0; i < COLOR_MAP.length; i += 1) {
      if (text.indexOf(COLOR_MAP[i][0]) !== -1) return COLOR_MAP[i][1];
    }
    return "#c8c0b3";
  }

  function statusBadge(item) {
    if (!item) return "";
    const meta = LABEL_META[item.label];
    if (meta) return '<span class="tag ' + meta.cls + '">' + esc(meta.text) + "</span>";
    if (item.status_label) return '<span class="tag tag-ink">' + esc(item.status_label) + "</span>";
    return "";
  }

  function setNavCount(count) {
    const n = Number(count || 0);
    if (n > 0) {
      navCountEl.hidden = false;
      navCountEl.textContent = n > 99 ? "99+" : String(n);
    } else {
      navCountEl.hidden = true;
      navCountEl.textContent = "0";
    }
  }

  function setActiveNav(name) {
    navLinks.forEach(function (link) {
      link.classList.toggle("is-active", link.dataset.nav === name);
    });
  }

  function toast(message, type, duration) {
    if (STATE.toastTimer) clearTimeout(STATE.toastTimer);
    const kind = type || "info";
    const ms = duration || (kind === "error" ? 4200 : 2700);
    toastEl.textContent = message;
    toastEl.className = "toast is-visible" + (kind === "error" ? " is-error" : "") + (kind === "success" ? " is-success" : "");
    STATE.toastTimer = setTimeout(function () {
      toastEl.className = "toast";
    }, ms);
  }

  async function apiFetch(path, options) {
    const opts = Object.assign({}, options || {});
    const headers = Object.assign(
      { Accept: "application/json", "X-Requested-With": "uq-price" },
      opts.headers || {}
    );
    if (opts.body && typeof opts.body !== "string") {
      headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(opts.body);
    }
    opts.headers = headers;
    let response;
    try {
      response = await fetch(path, opts);
    } catch (err) {
      throw new ApiError("网络连接失败，请确认服务正在运行后重试", 0);
    }
    const text = await response.text();
    let data = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch (err) {
        data = null;
      }
    }
    if (!response.ok) {
      let message = (data && (data.detail || data.message)) || "请求失败（" + response.status + "）";
      if (Array.isArray(message)) message = message.map(function (x) { return x.msg || String(x); }).join("；");
      if (response.status === 401) message = "需要访问密码，请刷新页面后输入 .env 中设置的密码";
      throw new ApiError(String(message), response.status);
    }
    return data;
  }

  async function syncStatusSilently() {
    try {
      const data = await apiFetch("/api/status");
      STATE.status = data;
      setNavCount(data.watchlist_count);
      return data;
    } catch (err) {
      return null;
    }
  }

  function parseHash() {
    const raw = location.hash.replace(/^#\/?/, "");
    const parts = raw.split("/");
    const head = parts[0] || "";
    if (!head) return { name: "home" };
    if (head === "watchlist") return { name: "watchlist" };
    if (head === "deals") {
      const tier = parts[1] || "good";
      let gender = "all";
      let category = "all";
      try {
        if (parts[2]) gender = decodeURIComponent(parts[2]);
        if (parts[3]) category = decodeURIComponent(parts[3]);
      } catch (err) {
        gender = "all";
        category = "all";
      }
      return {
        name: "deals",
        tier: DEAL_TIER_ORDER.indexOf(tier) !== -1 ? tier : "good",
        gender: gender || "all",
        category: category || "all",
      };
    }
    if (head === "search") {
      let query = "";
      try {
        query = decodeURIComponent(parts.slice(1).join("/") || "");
      } catch (err) {
        query = parts.slice(1).join("/") || "";
      }
      return { name: "search", query: query };
    }
    if (head === "product") {
      let productId = "";
      try {
        productId = decodeURIComponent(parts[1] || "");
      } catch (err) {
        productId = parts[1] || "";
      }
      return { name: "product", productId: productId };
    }
    return { name: "home" };
  }

  function navigateToSearch(query) {
    const q = String(query || "").trim();
    if (!q) {
      toast("请输入货号或关键词", "error");
      return;
    }
    const target = "#/search/" + encodeURIComponent(q);
    if (location.hash === target) handleRoute();
    else location.hash = target;
  }

  function goBack() {
    const before = location.hash;
    if (window.history.length > 1) {
      window.history.back();
      window.setTimeout(function () {
        // 如果是直接打开详情页/搜索页且没有站内上一页，浏览器回退无效时兜底回首页。
        if (location.hash === before) location.hash = "#/";
      }, 400);
    } else {
      location.hash = "#/";
    }
  }

  /* ---------- Shared HTML pieces ---------- */
  function statCardHtml(label, value, sub, iconName, tone) {
    return (
      '<div class="stat-card ' + (tone || "") + '">' +
        '<span class="stat-label">' + icon(iconName) + esc(label) + "</span>" +
        '<strong class="stat-value">' + esc(value) + "</strong>" +
        '<span class="stat-sub">' + esc(sub) + "</span>" +
      "</div>"
    );
  }

  function statsSkeletonHtml() {
    let html = "";
    for (let i = 0; i < 4; i += 1) {
      html +=
        '<div class="stat-card">' +
          '<div class="skeleton sk-line short"></div>' +
          '<div class="skeleton sk-line tall" style="width:42%;margin-top:9px"></div>' +
          '<div class="skeleton sk-line mid" style="margin-top:12px;margin-bottom:0"></div>' +
        "</div>";
    }
    return '<div id="statsGrid" class="stats-grid" aria-label="关注概览">' + html + "</div>";
  }

  function refreshNoteText(status) {
    if (!status) return "自动刷新已开启";
    if (status.scheduler_enabled === false) return "自动刷新已关闭，可手动刷新";
    const slots = Array.isArray(status.refresh_slots) ? status.refresh_slots : [];
    let text = slots.length
      ? "自动刷新：每天 " + slots.join("、") + "（北京时间）"
      : "自动刷新：每 " + formatInterval(status.refresh_interval);
    const last = status.last_refresh;
    if (last && last.finished_at) {
      text += " · 上次 " + fmtRelative(last.finished_at);
      if (last.failed > 0) text += "（" + last.failed + " 件失败）";
    }
    if (status.pending_retries > 0) text += " · " + status.pending_retries + " 件等待重试";
    return text;
  }

  function dealScheduleText(schedule, extras) {
    let text = "每天 " + (schedule || "08:15") + " 自动扫描";
    if (Array.isArray(extras) && extras.length) text += "，" + extras.join("、") + " 追加复核";
    return text;
  }

  function statsCardsHtml(status) {
    const last = status.last_refresh;
    const lastSub = last && last.finished_at ? "上次刷新 " + fmtRelative(last.finished_at) : "尚无刷新记录";
    return [
      statCardHtml("关注商品", fmtCount(status.watchlist_count), "正在跟踪的款式", "heart", ""),
      statCardHtml(
        "其中现在有货",
        fmtCount(status.in_stock_count),
        status.out_of_stock_count ? status.out_of_stock_count + " 款暂时无货" : "关注商品均有货或待查询",
        "check",
        "tone-green"
      ),
      statCardHtml(
        "较上次降价",
        fmtCount(status.dropped_count),
        status.dropped_count ? "最近一次调价为下调" : "价格变动会自动记入记录",
        "trendDown",
        "tone-amber"
      ),
      statCardHtml("价格记录", fmtCount(status.snapshot_count), lastSub, "chart", "tone-ink"),
    ].join("");
  }

  function watchlistSkeletonHtml() {
    let cards = "";
    for (let i = 0; i < 2; i += 1) {
      cards +=
        '<div class="sk-watch">' +
          '<div class="skeleton sk-media"></div>' +
          "<div>" +
            '<div class="skeleton sk-line short"></div>' +
            '<div class="skeleton sk-line mid"></div>' +
            '<div class="skeleton sk-line" style="width:55%;height:20px"></div>' +
            '<div class="skeleton sk-line mid" style="margin-bottom:0"></div>' +
          "</div>" +
        "</div>";
    }
    return '<div class="watch-grid">' + cards + "</div>";
  }

  function emptyWatchlistHtml() {
    return (
      '<div class="state-card">' +
        '<div class="state-icon">' + icon("heart") + "</div>" +
        "<h3>还没有关注的商品</h3>" +
        "<p>搜一件想买的优衣库，点「关注」后，这里会显示当前价、尺码有货情况和跟踪期间的最低价。每次刷新发现调价，都会自动写入价位记录。</p>" +
        '<div class="state-actions">' +
          '<a class="btn btn-primary btn-sm" href="#/">去查一件</a>' +
          '<a class="btn btn-soft btn-sm" href="#/search/486819">试查 486819</a>' +
          '<a class="btn btn-soft btn-sm" href="#/search/487424">试查 487424</a>' +
        "</div>" +
      "</div>"
    );
  }

  function errorStateHtml(title, message, allowRetry) {
    return (
      '<div class="state-card">' +
        '<div class="state-icon">' + icon("alert") + "</div>" +
        "<h3>" + esc(title) + "</h3>" +
        "<p>" + esc(message || "请稍后重试") + "</p>" +
        '<div class="state-actions">' +
          (allowRetry === false ? "" : '<button class="btn btn-primary btn-sm" type="button" data-action="retry-route">重新加载</button>') +
          '<a class="btn btn-soft btn-sm" href="#/">返回首页</a>' +
        "</div>" +
      "</div>"
    );
  }

  function watchSectionHtml(title, eyebrow) {
    return (
      '<section class="watch-section" aria-labelledby="watchTitle">' +
        '<div class="section-head">' +
          "<div>" +
            '<p class="eyebrow">' + esc(eyebrow) + "</p>" +
            '<h2 id="watchTitle">' + esc(title) + "</h2>" +
          "</div>" +
          '<div class="section-actions">' +
            '<span class="updated-note" id="watchUpdatedNote">正在读取关注状态…</span>' +
            '<button class="btn btn-soft btn-sm" id="refreshAllBtn" type="button" data-action="refresh-all" disabled>' +
              icon("refresh") +
              '<span class="refresh-label">刷新关注价</span>' +
            "</button>" +
          "</div>" +
        "</div>" +
        '<div id="watchlistBody">' + watchlistSkeletonHtml() + "</div>" +
      "</section>"
    );
  }

  function watchlistItemHtml(item) {
    const stats = item.stats || {};
    const trend = stats.trend || "new";
    const price = Number(item.price);
    const origin = Number(item.origin_price);
    const hasDiscount = Number.isFinite(origin) && origin > price;
    const discount = formatDiscount(item.discount);
    const stock = item.stock || {};
    const stockLabel = stock.label || "库存未知";
    const available = Number(stock.available_skus || 0);
    const total = Number(stock.total_skus || 0);
    const stockDot = stock.has_stock ? "good" : "bad";
    let trendChip = '<span class="trend-chip same">价格持平</span>';
    if (trend === "down") {
      trendChip = '<span class="trend-chip down">↓ 降 ¥' + fmtPrice(Math.abs(Number(stats.price_change || 0))) + "</span>";
    } else if (trend === "up") {
      trendChip = '<span class="trend-chip up">↑ 涨 ¥' + fmtPrice(Math.abs(Number(stats.price_change || 0))) + "</span>";
    } else if (trend === "new") {
      trendChip = '<span class="trend-chip new">首次记录</span>';
    }
    const badges = [
      statusBadge(item),
      stats.at_lowest && stats.snapshot_count > 1 ? '<span class="tag tag-green">跟踪低价</span>' : "",
    ].join("");
    const meta = [];
    if (item.code) meta.push('货号 <span class="code">' + esc(item.code) + "</span>");
    if (item.gender) meta.push(esc(item.gender));
    if (item.season) meta.push(esc(item.season));
    const stockLine =
      total > 0
        ? available + "/" + total + " 码有货"
        : stockLabel;
    return (
      '<article class="watch-card is-' + esc(trend) + '" data-watch-id="' + esc(item.product_id) + '">' +
        '<a class="watch-media" href="#/product/' + encodeURIComponent(item.product_id) + '" aria-label="查看 ' + esc(item.name) + ' 详情">' +
          '<img src="' + esc(imgSrc(item.image_url)) + '" alt="' + esc(item.name) + '" loading="lazy" decoding="async" data-fallback="1">' +
        "</a>" +
        '<div class="watch-body">' +
          (badges ? '<div class="badge-row">' + badges + "</div>" : "") +
          '<h3 class="watch-title"><a href="#/product/' + encodeURIComponent(item.product_id) + '">' + esc(item.name) + "</a></h3>" +
          '<div class="watch-meta">' + meta.join("") + '<span title="' + esc(fmtDateTime(item.updated_at)) + '">更新于 ' + esc(fmtRelative(item.updated_at)) + "</span></div>" +
          '<div class="watch-priceline">' +
            '<span class="price-group">' +
              '<span class="price-now"><span class="currency">¥</span>' + fmtPrice(item.price) + "</span>" +
              (hasDiscount ? '<s class="price-origin">¥' + fmtPrice(item.origin_price) + "</s>" : "") +
              (hasDiscount && discount ? '<span class="discount-text">' + esc(discount) + "</span>" : "") +
            "</span>" +
            trendChip +
          "</div>" +
          '<div class="watch-facts">' +
            '<span class="fact-inline"><span class="stock-dot ' + stockDot + '"></span>' + esc(stockLabel) + "</span>" +
            (total > 0 ? '<span class="fact-inline">' + esc(stockLine) + "</span>" : "") +
            '<span class="fact-inline">跟踪低价 ¥' + fmtPrice(stats.lowest_price) + "</span>" +
          "</div>" +
        "</div>" +
        '<div class="watch-actions">' +
          '<a class="btn btn-outline btn-sm" href="#/product/' + encodeURIComponent(item.product_id) + '">看详情</a>' +
          '<button class="icon-btn" type="button" data-action="unfollow" data-product-id="' + esc(item.product_id) + '" title="取消关注" aria-label="取消关注 ' + esc(item.name) + '">' + icon("trash") + "</button>" +
        "</div>" +
      "</article>"
    );
  }

  function watchlistItemsHtml(data) {
    if (!data || !data.items || !data.items.length) return emptyWatchlistHtml();
    return '<div class="watch-grid">' + data.items.map(watchlistItemHtml).join("") + "</div>";
  }

  function setRefreshButtonsLoading(loading) {
    STATE.refreshing = loading;
    const count = STATE.watchlist && typeof STATE.watchlist.count === "number"
      ? STATE.watchlist.count
      : STATE.status ? Number(STATE.status.watchlist_count || 0) : 0;
    document.querySelectorAll('[data-action="refresh-all"]').forEach(function (button) {
      button.classList.toggle("is-loading", loading);
      button.disabled = loading || count === 0;
      const label = button.querySelector(".refresh-label");
      if (label) label.textContent = loading ? "刷新中…" : "刷新关注价";
    });
  }

  /* ---------- Home & watchlist pages ---------- */
  function heroHtml() {
    const quick = ["486819", "491683", "487424", "羽绒服"];
    return (
      '<section class="hero" aria-labelledby="homeTitle">' +
        '<div class="hero-grid">' +
          '<div class="hero-copy">' +
            '<p class="eyebrow hero-eyebrow">UNIQLO PRICE CHECK · 买前查一下</p>' +
            '<h1 class="hero-title" id="homeTitle">先查价，<br><em>再决定。</em></h1>' +
            '<p class="hero-lede">输入货号或关键词，查看优衣库官网当前价格、促销活动和尺码库存。看中的点个关注，价格变化会自动记下来。</p>' +
          "</div>" +
          '<form class="search-form hero-search" data-search-form novalidate>' +
            '<label class="search-label" for="heroSearchInput">' + icon("search") + "查货号 / 关键词</label>" +
            '<div class="search-box">' +
              icon("search", "search-icon") +
              '<input class="search-input" id="heroSearchInput" name="q" type="search" placeholder="例如 486819、羽绒服、PUFFTECH" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="60" enterkeyhint="search" aria-label="输入货号或关键词">' +
              '<button class="btn btn-primary search-submit" type="submit">查一下</button>' +
            "</div>" +
            '<div class="quick-row"><span class="quick-label">试试</span>' +
              quick.map(function (q) {
                return '<button class="quick-chip" type="button" data-action="quick-search" data-query="' + esc(q) + '">' + esc(q) + "</button>";
              }).join("") +
            "</div>" +
            '<p class="search-hint">支持 6 位货号和中文关键词，价格为优衣库中国官网实时查询结果。</p>' +
          "</form>" +
        "</div>" +
      "</section>"
    );
  }

  function renderHome(token) {
    mainEl.innerHTML =
      '<div class="view home-view">' +
        heroHtml() +
        statsSkeletonHtml() +
        '<div id="homeDealsSummary"></div>' +
        watchSectionHtml("我的关注", "WATCHLIST") +
      "</div>";
    hydrateWatchPage(token, "home");
  }

  function renderWatchlistPage(token) {
    mainEl.innerHTML =
      '<div class="view watch-view">' +
        '<div class="page-head">' +
          '<p class="eyebrow">WATCHLIST</p>' +
          '<h1 class="page-title">关注清单</h1>' +
          '<p class="page-lede">把想买的先关注起来。每次自动刷新都会检查官网当前价和尺码库存，发现价格、促销或有货情况变化，就写入价位记录。</p>' +
        "</div>" +
        statsSkeletonHtml() +
        watchSectionHtml("关注商品", "TRACKED ITEMS") +
      "</div>";
    hydrateWatchPage(token, "watch");
  }

  async function hydrateWatchPage(token, kind) {
    try {
      const results = await Promise.all([apiFetch("/api/status"), apiFetch("/api/watchlist")]);
      if (token !== STATE.routeToken) return;
      const status = results[0];
      const list = results[1];
      STATE.status = status;
      STATE.watchlist = list;
      setNavCount(status.watchlist_count);
      const statsEl = document.getElementById("statsGrid");
      if (statsEl) statsEl.innerHTML = statsCardsHtml(status);
      const noteEl = document.getElementById("watchUpdatedNote");
      if (noteEl) noteEl.textContent = refreshNoteText(status);
      const bodyEl = document.getElementById("watchlistBody");
      if (bodyEl) bodyEl.innerHTML = watchlistItemsHtml(list);
      renderHomeDealSummary(status);
      setRefreshButtonsLoading(STATE.refreshing);
    } catch (err) {
      if (token !== STATE.routeToken) return;
      const statsEl = document.getElementById("statsGrid");
      if (statsEl) statsEl.hidden = true;
      const noteEl = document.getElementById("watchUpdatedNote");
      if (noteEl) noteEl.textContent = "暂时无法读取刷新状态";
      const bodyEl = document.getElementById("watchlistBody");
      if (bodyEl) bodyEl.innerHTML = errorStateHtml("关注清单加载失败", err.message, true);
      renderHomeDealSummary(null);
      setRefreshButtonsLoading(false);
    }
  }

  async function refreshAll(button) {
    if (STATE.refreshing) return;
    STATE.refreshing = true;
    setRefreshButtonsLoading(true);
    try {
      const result = await apiFetch("/api/watchlist/refresh", { method: "POST" });
      if (!result.total) {
        toast("关注清单还是空的，先关注几件商品吧", "info");
      } else if (!result.failed) {
        toast("已刷新 " + result.succeeded + " 件关注商品", "success");
      } else if (!result.succeeded) {
        const msg = result.errors && result.errors[0] ? result.errors[0].message : "官网暂时无法访问";
        toast("刷新失败：" + msg, "error", 4600);
      } else {
        toast("已刷新 " + result.succeeded + " 件，" + result.failed + " 件失败", "error", 4600);
      }
      const route = parseHash();
      if (route.name === "home" || route.name === "watchlist") {
        await hydrateWatchPage(STATE.routeToken, route.name === "home" ? "home" : "watch");
      }
    } catch (err) {
      toast(err.message || "刷新失败，请稍后重试", "error", 4600);
    } finally {
      STATE.refreshing = false;
      setRefreshButtonsLoading(false);
    }
  }

  async function unfollowItem(button) {
    const id = button.dataset.productId || "";
    if (!id || STATE.pendingIds.has(id)) return;
    STATE.pendingIds.add(id);
    button.disabled = true;
    button.style.opacity = "0.5";
    try {
      const result = await apiFetch("/api/watchlist/" + encodeURIComponent(id), { method: "DELETE" });
      setNavCount(result.following_count);
      toast("已取消关注，历史价位记录仍保留", "info");
      const route = parseHash();
      if (route.name === "home" || route.name === "watchlist") {
        await hydrateWatchPage(STATE.routeToken, route.name === "home" ? "home" : "watch");
      } else {
        syncStatusSilently();
      }
    } catch (err) {
      toast(err.message || "取消关注失败", "error", 4200);
      if (button.isConnected) {
        button.disabled = false;
        button.style.opacity = "";
      }
    } finally {
      STATE.pendingIds.delete(id);
    }
  }

  /* ---------- Daily deals & discount tiers ---------- */
  const DEAL_TIER_INFO = {
    good: {
      title: "好价购买",
      tab: "好价购买",
      rule: "≤ 5折",
      desc: "折扣力度 ≥ 50%，是今天力度最大的一档。",
    },
    needed: {
      title: "按需购买",
      tab: "按需购买",
      rule: "5折～7折",
      desc: "折扣力度在 30%～50% 之间；有需要再买，不必为了折扣囤货。",
    },
    cautious: {
      title: "谨慎购买",
      tab: "谨慎购买",
      rule: "> 7折",
      desc: "折扣力度不足 30%；不急可以再等等，或只按原计划购买。",
    },
    all: {
      title: "全部折扣商品",
      tab: "全部",
      rule: "当前全部折扣",
      desc: "今天官网在售的限时特优 / 超值精选商品，按折扣力度从低到高排列。",
    },
  };

  function renderHomeDealSummary(status) {
    const el = document.getElementById("homeDealsSummary");
    if (!el) return;
    const deals = status && status.deals;
    if (!deals) {
      el.innerHTML =
        '<section class="home-deals home-deals-pending">' +
          '<div>' +
            '<p class="eyebrow">DAILY DEALS</p>' +
            '<h2>今日折扣力度</h2>' +
            '<p class="home-deals-sub">今天的折扣扫描还没完成，稍后刷新页面或点右侧查看。</p>' +
          "</div>" +
          '<a class="btn btn-outline btn-sm" href="#/deals">去折扣页 →</a>' +
        "</section>";
      return;
    }
    const counts = deals.counts || {};
    const isToday = deals.is_today !== false;
    const title = isToday ? "今日折扣力度" : "最近一次折扣力度";
    const freshness = isToday
      ? ""
      : "今日尚未扫描，以下为 " + esc(deals.scan_date || "上次") + " 的结果 · ";
    el.innerHTML =
      '<section class="home-deals" aria-label="今日折扣力度">' +
        '<div class="home-deals-head">' +
          "<div>" +
            '<p class="eyebrow">DAILY DEALS</p>' +
            "<h2>" + esc(title) + "</h2>" +
            '<p class="home-deals-sub">' + freshness + esc(dealScheduleText(status && status.deals_schedule, status && status.deals_extra_schedule)) + " · " + esc(fmtRelative(deals.captured_at)) + "更新 · 共 " + fmtCount(deals.total) + " 款折扣商品</p>" +
          "</div>" +
          '<a class="btn btn-outline btn-sm" href="#/deals">查看全部 →</a>' +
        "</div>" +
        '<div class="home-tier-row">' +
          '<a class="home-tier tier-good" href="#/deals/good"><span class="home-tier-label">好价购买</span><strong>' + fmtCount(counts.good || 0) + "</strong><small>≤ 5折</small></a>" +
          '<a class="home-tier tier-needed" href="#/deals/needed"><span class="home-tier-label">按需购买</span><strong>' + fmtCount(counts.needed || 0) + "</strong><small>5折～7折</small></a>" +
          '<a class="home-tier tier-cautious" href="#/deals/cautious"><span class="home-tier-label">谨慎购买</span><strong>' + fmtCount(counts.cautious || 0) + "</strong><small>&gt; 7折</small></a>" +
        "</div>" +
        '<p class="home-deals-note">按优衣库官网原价折扣力度自动分档，仅供参考；未考虑款式新旧、个人喜好和是否急需。</p>' +
      "</section>";
  }

  async function renderDealsPage(tier, gender, category, token) {
    STATE.dealFilterTier = DEAL_TIER_ORDER.indexOf(tier) !== -1 ? tier : "good";
    STATE.dealGender = gender || "all";
    STATE.dealCategory = category || "all";
    STATE.dealVisibleCount = 24;
    mainEl.innerHTML =
      '<div class="view deals-view">' +
        '<div class="page-head">' +
          '<p class="eyebrow">DAILY DEALS</p>' +
          '<h1 class="page-title">每日折扣力度</h1>' +
          '<p class="page-lede">每天定时扫描优衣库官网当前的「限时特优」「超值精选」商品（周五多复核一次），按原价折扣力度分成三档。分档只看价格力度，不代表款式适合你。每次成功扫描都会留档。</p>' +
        "</div>" +
        '<div id="dealsContent"><div class="state-card"><p>正在读取今日折扣数据…</p></div></div>' +
      "</div>";
    try {
      const data = await apiFetch("/api/deals");
      if (token !== STATE.routeToken) return;
      STATE.deals = data;
      renderDealsContent();
    } catch (err) {
      if (token !== STATE.routeToken) return;
      const area = document.getElementById("dealsContent");
      if (area) area.innerHTML = errorStateHtml("折扣数据加载失败", err.message || "请稍后重试", true);
    }
  }

  function tierTabHtml(tier, counts) {
    const info = DEAL_TIER_INFO[tier];
    const count = tier === "all" ? counts.all || 0 : counts[tier] || 0;
    const active = STATE.dealFilterTier === tier;
    return (
      '<button class="tier-tab tier-' + tier + (active ? " is-active" : "") + '" type="button" role="tab" aria-selected="' + (active ? "true" : "false") + '" data-action="filter-deals" data-tier="' + tier + '">' +
        '<span class="tier-tab-top"><span class="tier-tab-title">' + esc(info.tab) + '</span><span class="tier-tab-count">' + fmtCount(count) + "</span></span>" +
        '<span class="tier-tab-range">' + esc(info.rule) + "</span>" +
      "</button>"
    );
  }

  function renderDealsContent() {
    const area = document.getElementById("dealsContent");
    if (!area) return;
    const d = STATE.deals;
    if (!d || !d.items || !d.items.length || !d.scan_date) {
      const lastError = d && d.last_run && d.last_run.error ? String(d.last_run.error) : "";
      area.innerHTML =
        '<div class="state-card">' +
          '<div class="state-icon">' + icon("chart") + "</div>" +
          "<h3>今日折扣数据还没准备好</h3>" +
          "<p>" + (lastError ? "上次扫描失败：" + esc(lastError) + "。可以点下面按钮立即重试。" : "后台会在服务启动后自动扫描一次；现在也可以手动触发。") + "</p>" +
          '<div class="state-actions"><button class="btn btn-primary btn-sm" type="button" data-action="refresh-deals">' + icon("refresh") + '<span class="refresh-label">立即扫描</span></button></div>' +
        "</div>";
      return;
    }
    const counts = d.counts || {};
    const staleToday = d.is_today === false
      ? '<div class="alert alert-warn">' + icon("alert") + "<span>今天（" + esc(d.today || "") + "）的自动扫描还没完成，下面显示的是 " + esc(d.scan_date || "最近一次") + " 的最近结果，价格可能已经变化。</span></div>"
      : "";
    area.innerHTML =
      staleToday +
      '<div class="deals-toolbar">' +
        '<div class="deals-meta"><span class="live-dot"></span>' + esc(dealScheduleText(d.schedule, d.extra_schedule)) + " · 本次扫描于 " + esc(fmtDateTime(d.captured_at)) + " · 共 <strong>" + fmtCount(d.total) + "</strong> 款折扣商品</div>" +
        '<button class="btn btn-soft btn-sm" type="button" data-action="refresh-deals" id="refreshDealsBtn">' + icon("refresh") + '<span class="refresh-label">重新扫描</span></button>' +
      "</div>" +
      '<div class="tier-tabs" role="tablist" aria-label="折扣力度分档">' +
        ["good", "needed", "cautious", "all"].map(function (tier) { return tierTabHtml(tier, counts); }).join("") +
      "</div>" +
      '<p class="tier-explain" id="tierExplain"></p>' +
      '<div id="dealsFilters"></div>' +
      '<div id="dealsGrid"></div>';
    renderDealsGrid();
  }

  function dealFilterChipHtml(action, value, label, count, active) {
    return (
      '<button class="filter-chip' + (active ? " is-active" : "") + '" type="button" data-action="' + action + '" data-value="' + esc(value) + '" aria-pressed="' + (active ? "true" : "false") + '">' +
        esc(label) + '<span class="filter-chip-count">' + fmtCount(count) + "</span>" +
      "</button>"
    );
  }

  function renderDealFacets(tierItems) {
    const wrap = document.getElementById("dealsFilters");
    if (!wrap) return;
    const genderCounts = {};
    tierItems.forEach(function (item) {
      const key = item.gender_group || item.gender || "其他";
      genderCounts[key] = (genderCounts[key] || 0) + 1;
    });
    const genderKeys = DEAL_GENDER_ORDER.filter(function (key) { return genderCounts[key]; }).concat(
      Object.keys(genderCounts).filter(function (key) { return DEAL_GENDER_ORDER.indexOf(key) === -1 && genderCounts[key]; })
    );
    if (STATE.dealGender !== "all" && !genderCounts[STATE.dealGender]) STATE.dealGender = "all";
    const genderFiltered = STATE.dealGender === "all"
      ? tierItems
      : tierItems.filter(function (item) { return (item.gender_group || item.gender || "其他") === STATE.dealGender; });

    const categoryCounts = {};
    genderFiltered.forEach(function (item) {
      const key = item.category || "其他";
      categoryCounts[key] = (categoryCounts[key] || 0) + 1;
    });
    if (STATE.dealCategory !== "all" && !categoryCounts[STATE.dealCategory]) STATE.dealCategory = "all";
    const categoryKeys = Object.keys(categoryCounts).sort(function (a, b) {
      return categoryCounts[b] - categoryCounts[a] || a.localeCompare(b, "zh-CN");
    });

    const genderChips = [dealFilterChipHtml("filter-deal-gender", "all", "全部", tierItems.length, STATE.dealGender === "all")]
      .concat(genderKeys.map(function (key) {
        return dealFilterChipHtml("filter-deal-gender", key, key, genderCounts[key], STATE.dealGender === key);
      })).join("");
    const categoryChips = [dealFilterChipHtml("filter-deal-category", "all", "全部", genderFiltered.length, STATE.dealCategory === "all")]
      .concat(categoryKeys.map(function (key) {
        return dealFilterChipHtml("filter-deal-category", key, key, categoryCounts[key], STATE.dealCategory === key);
      })).join("");

    wrap.className = "deal-filters";
    wrap.innerHTML =
      '<div class="deal-filter-row"><span class="deal-filter-label">人群</span><div class="deal-filter-options" role="group" aria-label="按人群筛选">' + genderChips + "</div></div>" +
      '<div class="deal-filter-row"><span class="deal-filter-label">品类</span><div class="deal-filter-options" role="group" aria-label="按品类筛选">' + categoryChips + "</div></div>";
  }

  function renderDealsGrid() {
    const d = STATE.deals;
    const grid = document.getElementById("dealsGrid");
    const explain = document.getElementById("tierExplain");
    if (!d || !grid) return;
    const tier = STATE.dealFilterTier;
    const info = DEAL_TIER_INFO[tier];
    const allItems = d.items || [];
    const tierItems = tier === "all" ? allItems : allItems.filter(function (item) { return item.tier === tier; });
    if (explain) {
      explain.innerHTML = '<span class="tier-explain-label">' + esc(info.title) + "</span><span>" + esc(info.desc) + "</span>";
    }
    renderDealFacets(tierItems);
    syncDealsHash();
    const gender = STATE.dealGender;
    const category = STATE.dealCategory;
    const filtered = tierItems.filter(function (item) {
      const itemGender = item.gender_group || item.gender || "其他";
      const itemCategory = item.category || "其他";
      return (gender === "all" || itemGender === gender) && (category === "all" || itemCategory === category);
    });
    if (!filtered.length) {
      grid.innerHTML =
        '<div class="state-card">' +
          "<h3>当前筛选下没有商品</h3>" +
          "<p>可以换个人群、品类或折扣档位看看。</p>" +
          '<div class="state-actions"><button class="btn btn-soft btn-sm" type="button" data-action="reset-deal-filters">重置筛选</button></div>' +
        "</div>";
      return;
    }
    const shown = filtered.slice(0, STATE.dealVisibleCount);
    const hasFilter = gender !== "all" || category !== "all";
    const countPrefix = hasFilter ? "筛选出" : "这一档共";
    let html =
      '<div class="results-bar">' +
        '<span class="results-count">' + countPrefix + ' <strong>' + fmtCount(filtered.length) + "</strong> 款" + (filtered.length > shown.length ? "，当前显示 " + shown.length + " 款" : "") + "</span>" +
        '<span class="results-note">按折扣力度从低到高排列，越靠前折扣越大</span>' +
      "</div>" +
      '<div class="product-grid">' + shown.map(productCardHtml).join("") + "</div>";
    if (filtered.length > shown.length) {
      html +=
        '<div class="load-more-wrap">' +
          '<button class="btn btn-outline load-more-btn" type="button" data-action="more-deals">加载更多（还有 ' + (filtered.length - shown.length) + " 款）</button>" +
        "</div>";
    }
    grid.innerHTML = html;
  }

  function switchDealTier(tier) {
    if (DEAL_TIER_ORDER.indexOf(tier) === -1) return;
    STATE.dealFilterTier = tier;
    STATE.dealGender = "all";
    STATE.dealCategory = "all";
    STATE.dealVisibleCount = 24;
    syncDealsHash();
    document.querySelectorAll('[data-action="filter-deals"]').forEach(function (button) {
      const active = button.dataset.tier === tier;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-selected", active ? "true" : "false");
    });
    renderDealsGrid();
  }

  function syncDealsHash() {
    if (STATE.routeName !== "deals") return;
    const hash =
      "#/deals/" +
      encodeURIComponent(STATE.dealFilterTier) +
      "/" +
      encodeURIComponent(STATE.dealGender || "all") +
      "/" +
      encodeURIComponent(STATE.dealCategory || "all");
    if (location.hash !== hash) {
      try {
        history.replaceState(null, "", hash);
      } catch (err) {
        /* 忽略旧浏览器限制 */
      }
    }
  }

  async function refreshDeals(button) {
    if (STATE.dealsRefreshing) return;
    STATE.dealsRefreshing = true;
    document.querySelectorAll('[data-action="refresh-deals"]').forEach(function (btn) {
      btn.disabled = true;
      btn.classList.add("is-loading");
      const label = btn.querySelector(".refresh-label");
      if (label) {
        btn.dataset.originalLabel = label.textContent;
        label.textContent = "扫描中…";
      }
    });
    try {
      await apiFetch("/api/deals/refresh", { method: "POST" });
      toast("今日折扣力度已更新", "success");
      const data = await apiFetch("/api/deals");
      if (STATE.routeName === "deals") {
        STATE.deals = data;
        renderDealsContent();
      }
      syncStatusSilently();
    } catch (err) {
      toast(err.message || "折扣扫描失败，请稍后重试", "error", 4600);
    } finally {
      STATE.dealsRefreshing = false;
      document.querySelectorAll('[data-action="refresh-deals"]').forEach(function (btn) {
        btn.disabled = false;
        btn.classList.remove("is-loading");
        const label = btn.querySelector(".refresh-label");
        if (label) label.textContent = btn.dataset.originalLabel || "重新扫描";
      });
    }
  }

  /* ---------- Search ---------- */
  function followButtonHtml(item, extraClass) {
    const followed = !!item.followed;
    return (
      '<button class="btn btn-follow ' + (extraClass || "") + (followed ? " is-followed" : "") + ' card-follow" type="button" data-action="toggle-follow" data-product-id="' + esc(item.product_id) + '" aria-pressed="' + (followed ? "true" : "false") + '" aria-label="' + (followed ? "取消关注" : "关注") + " " + esc(item.name) + '">' +
        icon("heart") +
        '<span class="follow-label">' + (followed ? "已关注" : "关注") + "</span>" +
      "</button>"
    );
  }

  function productCardHtml(item) {
    const price = Number(item.price);
    const origin = Number(item.origin_price);
    const hasDiscount = Number.isFinite(origin) && origin > price;
    const discount = formatDiscount(item.discount);
    const extraNew = item.is_new && item.label !== "new_product" && item.label !== "new_arrival"
      ? '<span class="tag tag-green">新品</span>'
      : "";
    const tierTag = item.tier && DEAL_TIER_LABELS[item.tier]
      ? '<span class="tag tag-tier-' + item.tier + '">' + esc(DEAL_TIER_LABELS[item.tier]) + "</span>"
      : "";
    const badges = tierTag + statusBadge(item) + extraNew;
    const metaParts = [];
    if (item.category) metaParts.push('<span class="card-cat">' + esc(item.category) + "</span>");
    if (item.gender) metaParts.push("<span>" + esc(item.gender) + "</span>");
    if (item.season) metaParts.push("<span>" + esc(item.season) + "</span>");
    const meta = metaParts.join("");
    return (
      '<article class="product-card" data-product-id="' + esc(item.product_id) + '">' +
        '<a class="card-media" href="#/product/' + encodeURIComponent(item.product_id) + '" aria-label="查看 ' + esc(item.name) + ' 详情">' +
          '<img src="' + esc(imgSrc(item.image_url)) + '" alt="' + esc(item.name) + '" loading="lazy" decoding="async" data-fallback="1">' +
          (badges ? '<span class="badge-stack">' + badges + "</span>" : "") +
        "</a>" +
        '<div class="card-body">' +
          '<div class="card-meta">' + meta + "</div>" +
          '<h3 class="card-title"><a href="#/product/' + encodeURIComponent(item.product_id) + '">' + esc(item.name) + "</a></h3>" +
          '<div class="card-price">' +
            '<span class="price-now"><span class="currency">¥</span>' + fmtPrice(item.price) + "</span>" +
            (hasDiscount ? '<s class="price-origin">¥' + fmtPrice(item.origin_price) + "</s>" : "") +
            (hasDiscount && discount ? '<span class="discount-text">' + esc(discount) + "</span>" : "") +
          "</div>" +
          '<div class="card-actions">' +
            '<a class="btn btn-soft btn-sm" href="#/product/' + encodeURIComponent(item.product_id) + '">看详情</a>' +
            followButtonHtml(item, "btn-sm") +
          "</div>" +
        "</div>" +
      "</article>"
    );
  }

  function searchSkeletonHtml() {
    let cards = "";
    for (let i = 0; i < 8; i += 1) {
      cards +=
        '<div class="sk-card">' +
          '<div class="skeleton sk-img"></div>' +
          '<div class="sk-body">' +
            '<div class="skeleton sk-line short"></div>' +
            '<div class="skeleton sk-line mid" style="height:16px"></div>' +
            '<div class="skeleton sk-line" style="width:48%;height:24px;margin-top:12px"></div>' +
            '<div class="skeleton sk-line mid" style="height:32px;border-radius:999px;margin-top:14px"></div>' +
          "</div>" +
        "</div>";
    }
    return '<div class="product-grid" aria-label="正在查询">' + cards + "</div>";
  }

  async function renderSearchPage(query, token) {
    const q = String(query || "").trim();
    mainEl.innerHTML =
      '<div class="view search-view">' +
        '<div class="page-head">' +
          '<a class="back-link" href="#/" data-action="go-back">' + icon("back") + "返回上一页</a>" +
          '<p class="eyebrow">PRICE CHECK</p>' +
          '<h1 class="page-title">“<span class="query-highlight">' + esc(q) + '</span>” 的查价结果</h1>' +
          '<p class="page-lede" id="searchLede">正在向优衣库官网查询当前价格和促销信息…</p>' +
        "</div>" +
        '<form class="compact-search search-form" data-search-form novalidate>' +
          '<span class="search-icon">' + icon("search") + "</span>" +
          '<input class="search-input" name="q" type="search" value="' + esc(q) + '" placeholder="输入货号或关键词" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="60" enterkeyhint="search" aria-label="输入货号或关键词">' +
          '<button class="btn btn-primary search-submit" type="submit">重新查价</button>' +
        "</form>" +
        '<div id="searchResultsArea">' + (q ? searchSkeletonHtml() : "") + "</div>" +
      "</div>";
    const searchState = {
      query: q,
      page: 0,
      total: 0,
      items: [],
      hasMore: false,
      exact: false,
      loading: false,
      token: token,
    };
    STATE.search = searchState;
    const lede = document.getElementById("searchLede");
    const area = document.getElementById("searchResultsArea");
    if (!q) {
      if (lede) lede.textContent = "请输入货号或关键词，例如 486819 或「羽绒服」。";
      if (area) area.innerHTML = "";
      return;
    }
    try {
      const data = await apiFetch("/api/search?q=" + encodeURIComponent(q) + "&page=1");
      if (token !== STATE.routeToken) return;
      searchState.page = 1;
      searchState.total = data.total;
      searchState.items = data.items || [];
      searchState.hasMore = !!data.has_more;
      searchState.exact = !!data.exact;
      renderSearchResults();
    } catch (err) {
      if (token !== STATE.routeToken) return;
      if (lede) lede.textContent = "查询没有成功，请稍后再试。";
      if (area) area.innerHTML = errorStateHtml("查询失败", err.message, true);
    }
  }

  function renderSearchResults() {
    const s = STATE.search;
    if (!s) return;
    const lede = document.getElementById("searchLede");
    const area = document.getElementById("searchResultsArea");
    if (!lede || !area) return;
    if (s.exact) {
      lede.textContent = "已按货号精确匹配，共 " + s.items.length + " 件商品。价格与促销来自优衣库官网当前查询结果。";
    } else if (s.total > 0 && s.items.length) {
      lede.textContent = "在优衣库官网找到约 " + s.total + " 件相关商品，按官网默认相关度排序。点击商品可以查看各色尺码库存。";
    } else {
      lede.textContent = "没有找到相关商品，可以换个货号或更简短的关键词再试试。";
    }
    if (!s.items.length) {
      area.innerHTML =
        '<div class="state-card">' +
          '<div class="state-icon">' + icon("search") + "</div>" +
          "<h3>没有找到相关商品</h3>" +
          "<p>换个货号或关键词试试，比如 486819、487424、489888 或「羽绒服」。</p>" +
          '<div class="state-actions">' +
            '<a class="btn btn-primary btn-sm" href="#/search/486819">试查 486819</a>' +
            '<a class="btn btn-soft btn-sm" href="#/search/489888">试查 489888</a>' +
            '<a class="btn btn-soft btn-sm" href="#/search/羽绒服">搜羽绒服</a>' +
          "</div>" +
        "</div>";
      return;
    }
    const countText =
      "当前显示 <strong>" + s.items.length + "</strong> 件" +
      (s.total > s.items.length ? " / 共约 " + s.total + " 件" : "");
    const noteText = (s.exact ? "货号精确匹配" : "官网相关度排序") + " · 点击卡片查看各色尺码库存";
    let html =
      '<div class="results-bar">' +
        '<span class="results-count">' + countText + "</span>" +
        '<span class="results-note">' + noteText + "</span>" +
      "</div>" +
      '<div class="product-grid">' + s.items.map(productCardHtml).join("") + "</div>";
    if (s.hasMore) {
      html +=
        '<div class="load-more-wrap">' +
          '<button class="btn btn-outline load-more-btn" type="button" data-action="load-more" id="loadMoreBtn">加载更多</button>' +
        "</div>";
    }
    area.innerHTML = html;
  }

  async function loadMoreResults(button) {
    const s = STATE.search;
    if (!s || s.loading || !s.hasMore || s.token !== STATE.routeToken) return;
    s.loading = true;
    button.disabled = true;
    button.textContent = "加载中…";
    try {
      const nextPage = s.page + 1;
      const data = await apiFetch("/api/search?q=" + encodeURIComponent(s.query) + "&page=" + nextPage);
      if (s !== STATE.search || s.token !== STATE.routeToken) return;
      s.page = nextPage;
      s.items = s.items.concat(data.items || []);
      s.total = data.total;
      s.hasMore = !!data.has_more;
      s.loading = false;
      renderSearchResults();
    } catch (err) {
      s.loading = false;
      if (button.isConnected) {
        button.disabled = false;
        button.textContent = "加载更多";
      }
      toast(err.message || "加载更多失败", "error", 4200);
    }
  }

  /* ---------- Price chart (inline SVG, no external library) ---------- */
  function chartCoord(value) {
    return (Math.round(value * 10) / 10).toFixed(1);
  }

  function formatAxisTick(ts, span, sameDay) {
    const p = dateParts(ts);
    if (!p) return "";
    if (span <= 2 * 86400) {
      if (sameDay) return p.hour + ":" + p.minute;
      return p.month + "-" + p.day + " " + p.hour + ":" + p.minute;
    }
    if (span <= 370 * 86400) return p.month + "-" + p.day;
    return p.year + "-" + p.month;
  }

  function drawChart(container, history) {
    const clean = (history || []).filter(function (item) {
      return item && Number.isFinite(Number(item.price)) && Number.isFinite(Number(item.captured_at));
    });
    container._chartHistory = clean;
    if (!clean.length) {
      container.innerHTML = '<div class="chart-empty">还没有价位记录</div>';
      return;
    }
    const style = window.getComputedStyle(container);
    const padL = parseFloat(style.paddingLeft || "0") || 0;
    const padR = parseFloat(style.paddingRight || "0") || 0;
    const measured = Math.floor(container.clientWidth - padL - padR);
    const W = Math.max(260, measured > 0 ? measured : 720);
    const compact = W < 480;
    const H = compact ? 218 : 272;
    const pad = { left: compact ? 44 : 54, right: compact ? 12 : 22, top: 22, bottom: 33 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;
    const bottomY = pad.top + plotH;

    const changes = [];
    let previousPrice = null;
    clean.forEach(function (item) {
      const price = Number(item.price);
      if (previousPrice === null || price !== previousPrice) {
        changes.push({
          t: Number(item.captured_at),
          price: price,
          label: item.status_label || "",
        });
        previousPrice = price;
      }
    });

    const firstT = Number(clean[0].captured_at);
    const lastT = Number(clean[clean.length - 1].captured_at);
    const nowSec = Math.floor(Date.now() / 1000);
    const maxT = Math.max(lastT, nowSec);
    const minT = firstT;
    let domainStart = minT;
    let domainEnd = maxT;
    if (maxT - minT < 3600) {
      const half = (3600 - (maxT - minT)) / 2;
      domainStart = minT - half;
      domainEnd = maxT + half;
    }
    const domainSpan = Math.max(1, domainEnd - domainStart);

    const prices = changes.map(function (item) { return item.price; });
    const pMin = Math.min.apply(null, prices);
    const pMax = Math.max.apply(null, prices);
    let yMin;
    let yMax;
    if (pMin === pMax) {
      const padPrice = Math.max(10, Math.ceil((pMax * 0.04) / 10) * 10);
      yMin = Math.max(0, Math.floor((pMin - padPrice) / 10) * 10);
      yMax = Math.ceil((pMax + padPrice) / 10) * 10;
    } else {
      const range = pMax - pMin;
      yMin = Math.max(0, Math.floor((pMin - range * 0.18) / 10) * 10);
      yMax = Math.ceil((pMax + range * 0.18) / 10) * 10;
    }
    if (yMax <= yMin) yMax = yMin + 10;

    function xOf(t) {
      return pad.left + ((t - domainStart) / domainSpan) * plotW;
    }
    function yOf(price) {
      return pad.top + ((yMax - price) / (yMax - yMin)) * plotH;
    }

    const parts = [];
    parts.push(
      '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="' + esc(
        "价格历史曲线：首次记录 " + fmtDateAuto(firstT) + " 的 ¥" + fmtPrice(clean[0].price) +
        "，当前 ¥" + fmtPrice(clean[clean.length - 1].price) +
        "，跟踪期间最低 ¥" + fmtPrice(pMin) + "，共 " + changes.length + " 个价格记录点。"
      ) + '">'
    );
    parts.push(
      "<defs>" +
        '<linearGradient id="uqPriceArea" x1="0" y1="0" x2="0" y2="1">' +
          '<stop offset="0%" stop-color="#d53a2c" stop-opacity="0.22"></stop>' +
          '<stop offset="100%" stop-color="#d53a2c" stop-opacity="0.015"></stop>' +
        "</linearGradient>" +
      "</defs>"
    );

    const tickCount = 4;
    for (let i = 0; i <= tickCount; i += 1) {
      const value = yMax - ((yMax - yMin) * i) / tickCount;
      const yy = yOf(value);
      parts.push(
        '<line x1="' + chartCoord(pad.left) + '" y1="' + chartCoord(yy) + '" x2="' + chartCoord(W - pad.right) + '" y2="' + chartCoord(yy) +
        '" stroke="#e9e0d3" stroke-width="1"' + (i === tickCount ? "" : ' stroke-dasharray="3 5"') + "></line>"
      );
      parts.push(
        '<text x="' + chartCoord(pad.left - 8) + '" y="' + chartCoord(yy + 3.5) + '" text-anchor="end" font-size="11.5" font-family="Bahnschrift, \'DIN Alternate\', Arial, sans-serif" fill="#8a8175">' + esc(Math.round(value)) + "</text>"
      );
    }

    const firstX = xOf(firstT);
    let linePath = "M " + chartCoord(firstX) + " " + chartCoord(yOf(changes[0].price));
    for (let i = 1; i < changes.length; i += 1) {
      linePath += " H " + chartCoord(xOf(changes[i].t)) + " V " + chartCoord(yOf(changes[i].price));
    }
    const endX = xOf(Math.max(lastT, nowSec));
    const lastPointX = xOf(changes[changes.length - 1].t);
    if (endX > lastPointX + 0.2) {
      linePath += " H " + chartCoord(endX);
    }
    const hasArea = endX > firstX + 0.2;
    if (hasArea) {
      const areaPath = linePath + " L " + chartCoord(endX) + " " + chartCoord(bottomY) + " L " + chartCoord(firstX) + " " + chartCoord(bottomY) + " Z";
      parts.push('<path d="' + areaPath + '" fill="url(#uqPriceArea)"></path>');
    }
    if (!hasArea) {
      // 只有一条刚记录的价位时，用一条淡虚线表示当前价位基准，避免图表看起来只有一个孤立的点。
      const guideY = chartCoord(yOf(changes[0].price));
      parts.push(
        '<line x1="' + chartCoord(pad.left) + '" y1="' + guideY + '" x2="' + chartCoord(W - pad.right) + '" y2="' + guideY +
        '" stroke="#d53a2c" stroke-opacity="0.24" stroke-width="1.5" stroke-dasharray="4 6"></line>'
      );
    }
    parts.push(
      '<path d="' + linePath + '" fill="none" stroke="#d53a2c" stroke-width="' + (compact ? 2.4 : 2.8) + '" stroke-linecap="round" stroke-linejoin="round"></path>'
    );

    changes.forEach(function (point, index) {
      const isLast = index === changes.length - 1;
      parts.push(
        '<circle cx="' + chartCoord(xOf(point.t)) + '" cy="' + chartCoord(yOf(point.price)) + '" r="' + (isLast ? 5 : 4.3) +
        '" fill="' + (isLast ? "#d53a2c" : "#fffdf8") + '" stroke="#d53a2c" stroke-width="2.2"></circle>'
      );
    });

    const sameDay =
      dateParts(domainStart) && dateParts(domainEnd) &&
      dateParts(domainStart).year === dateParts(domainEnd).year &&
      dateParts(domainStart).month === dateParts(domainEnd).month &&
      dateParts(domainStart).day === dateParts(domainEnd).day;
    const xTicks = [
      { t: domainStart, anchor: "start", x: xOf(domainStart) },
      { t: domainStart + domainSpan / 2, anchor: "middle", x: xOf(domainStart + domainSpan / 2) },
      { t: domainEnd, anchor: "end", x: xOf(domainEnd) },
    ];
    xTicks.forEach(function (tick) {
      parts.push(
        '<text x="' + chartCoord(tick.x) + '" y="' + chartCoord(H - 9) + '" text-anchor="' + tick.anchor +
        '" font-size="11" font-family="Bahnschrift, \'DIN Alternate\', Arial, sans-serif" fill="#92897c">' +
        esc(formatAxisTick(tick.t, domainSpan, sameDay)) + "</text>"
      );
    });
    parts.push("</svg>");
    parts.push('<div class="chart-tip" aria-hidden="true"></div>');
    container.innerHTML = parts.join("");

    const svg = container.querySelector("svg");
    const tip = container.querySelector(".chart-tip");
    if (!svg || !tip) return;
    let lastIndex = -1;
    function showTip(event) {
      const rect = svg.getBoundingClientRect();
      if (!rect.width || !rect.height) return;
      const svgX = ((event.clientX - rect.left) * W) / rect.width;
      let best = 0;
      let bestDistance = Infinity;
      changes.forEach(function (point, index) {
        const distance = Math.abs(xOf(point.t) - svgX);
        if (distance < bestDistance) {
          bestDistance = distance;
          best = index;
        }
      });
      const point = changes[best];
      if (best !== lastIndex) {
        lastIndex = best;
        tip.innerHTML =
          '<span class="chart-tip-date">' + esc(fmtDateTime(point.t)) + "</span>" +
          '<span class="chart-tip-price">¥' + fmtPrice(point.price) + "</span>" +
          (point.label ? '<span class="chart-tip-label">' + esc(point.label) + "</span>" : "");
      }
      const pointPxX = (xOf(point.t) * rect.width) / W;
      const pointPxY = (yOf(point.price) * rect.height) / H;
      const left = Math.min(Math.max(svg.offsetLeft + pointPxX, 72), container.clientWidth - 72);
      tip.style.left = left + "px";
      tip.style.top = svg.offsetTop + pointPxY + "px";
      tip.classList.add("is-visible");
    }
    function hideTip() {
      tip.classList.remove("is-visible");
      lastIndex = -1;
    }
    svg.addEventListener("pointermove", showTip);
    svg.addEventListener("pointerdown", showTip);
    svg.addEventListener("pointerleave", hideTip);
    svg.addEventListener("pointercancel", hideTip);
  }

  function mountChart(container, history) {
    if (!container) return;
    drawChart(container, history);
  }

  function redrawCharts() {
    document.querySelectorAll(".chart-wrap").forEach(function (container) {
      if (container._chartHistory) drawChart(container, container._chartHistory);
    });
  }

  /* ---------- Product detail ---------- */
  function detailSkeletonHtml() {
    return (
      '<div class="view detail-view">' +
        '<div class="detail-topbar"><a class="back-link" href="#/">' + icon("back") + "返回首页</a></div>" +
        '<div class="detail-hero">' +
          '<div class="skeleton" style="width:100%;aspect-ratio:4/4.45;border-radius:24px"></div>' +
          '<div class="detail-info">' +
            '<div class="skeleton sk-line short"></div>' +
            '<div class="skeleton sk-line" style="width:76%;height:34px;margin:12px 0"></div>' +
            '<div class="skeleton sk-line mid"></div>' +
            '<div class="skeleton sk-line" style="width:48%;height:56px;margin:26px 0"></div>' +
            '<div class="skeleton" style="height:64px;border-radius:16px;margin-bottom:16px"></div>' +
            '<div class="skeleton sk-line mid"></div>' +
          "</div>" +
        "</div>" +
        '<div class="panel">' +
          '<div class="skeleton sk-line short"></div>' +
          '<div class="skeleton sk-line mid" style="height:24px;margin-bottom:18px"></div>' +
          '<div class="skeleton" style="height:180px;border-radius:16px"></div>' +
        "</div>" +
      "</div>"
    );
  }

  function stockPanelHtml(data) {
    const colors = data.colors || [];
    const stock = data.stock_summary || {};
    const summaryText =
      Number(stock.total_skus || 0) > 0
        ? "共 " + stock.total_skus + " 个尺码，其中 " + stock.available_skus + " 个有货"
        : "暂无尺码资料";
    let rows = "";
    if (!colors.length) {
      rows = '<div class="history-empty">暂无颜色尺码资料</div>';
    } else {
      rows = colors.map(function (color) {
        const hex = colorHex(color);
        const name = color.color_name || color.style_text || "未命名颜色";
        const code = String(color.color_no || "").replace(/^COL/i, "");
        const sizes = (color.sizes || []).map(function (size) {
          let cls = "in-stock";
          if (!size.in_stock) cls = "out-of-stock";
          else if (Number(size.stock) > 0 && Number(size.stock) <= 5) cls = "low-stock";
          return (
            '<div class="size-tile ' + cls + '" title="' + esc((size.style_text || name) + " · " + (size.stock_label || "")) + '">' +
              '<span class="size-letter">' + esc(size.size) + "</span>" +
              '<span class="size-status">' + esc(size.stock_label || (size.in_stock ? "有货" : "无货")) + "</span>" +
            "</div>"
          );
        }).join("");
        return (
          '<div class="stock-row">' +
            '<div class="color-id">' +
              '<span class="color-swatch" style="background:' + esc(hex) + '"></span>' +
              '<span class="color-text">' +
                '<span class="color-name">' + esc(name) + "</span>" +
                (code ? '<span class="color-code">色号 ' + esc(code) + "</span>" : "") +
              "</span>" +
            "</div>" +
            '<div class="size-grid">' + sizes + "</div>" +
          "</div>"
        );
      }).join("");
    }
    return (
      '<section class="panel stock-panel" aria-labelledby="stockTitle">' +
        '<div class="panel-head">' +
          "<div>" +
            '<p class="eyebrow">STOCK BY COLOR</p>' +
            '<h2 id="stockTitle">各色尺码余量</h2>' +
          "</div>" +
          '<div class="legend" aria-label="库存状态图例">' +
            '<span class="legend-item"><span class="legend-dot"></span>有货</span>' +
            '<span class="legend-item"><span class="legend-dot low"></span>仅剩少量</span>' +
            '<span class="legend-item"><span class="legend-dot out"></span>无货</span>' +
          "</div>" +
        "</div>" +
        '<div class="stock-list">' + rows + "</div>" +
        '<p class="panel-note">' + esc(summaryText) + "。库存状态来自官网线上配送口径的实时查询；数量在接口中可能按上限显示，因此「有货」只代表可下单，具体余量以官网为准。色块为近似示意。</p>" +
      "</section>"
    );
  }

  function historyPanelHtml(data) {
    const history = data.history || [];
    const stats = data.stats || {};
    const rows = history.map(function (item, index) {
      const previous = index > 0 ? Number(history[index - 1].price) : null;
      const current = Number(item.price);
      const diff = previous === null ? 0 : current - previous;
      let changeHtml = "";
      if (diff < 0) changeHtml = '<span class="hist-change down">↓ ¥' + fmtPrice(Math.abs(diff)) + "</span>";
      else if (diff > 0) changeHtml = '<span class="hist-change up">↑ ¥' + fmtPrice(diff) + "</span>";
      else {
        const fields = String(item.changed_fields || "").split(",").filter(Boolean);
        if (fields.length && fields.every(function (field) { return field === "stock"; })) {
          changeHtml = '<span class="hist-change stock">仅库存变动</span>';
        }
      }
      const origin = Number(item.origin_price);
      const hasOrigin = Number.isFinite(origin) && origin > current;
      const badge = statusBadge(item);
      const middle = (hasOrigin ? '<span class="hist-origin">¥' + fmtPrice(origin) + "</span> " : "") + (badge || (!hasOrigin ? "—" : ""));
      const total = Number(item.total_skus || 0);
      const avail = Number(item.available_skus || 0);
      let availText = "—";
      if (total > 0) availText = item.in_stock ? avail + "/" + total + " 个尺码有货" : "全部无货";
      return (
        "<tr>" +
          '<td><span class="hist-date">' + esc(fmtDateTime(item.captured_at)) + "</span></td>" +
          '<td><span class="hist-price">¥' + fmtPrice(item.price) + "</span>" + changeHtml + "</td>" +
          "<td>" + middle + "</td>" +
          '<td><span class="hist-avail">' + esc(availText) + "</span></td>" +
        "</tr>"
      );
    }).reverse().join("");
    const note =
      history.length <= 1
        ? "价位记录从首次查询这件商品开始。目前只有 1 条记录，之后价格、促销信息或有货尺码变化时会自动追加；关注后按固定档期检查。"
        : "曲线只统计本工具开始查询之后的记录。价格未变化的时间段不会重复写入价格点；仅库存变化会留在明细并标注，关注时间越长参考价值越高。";
    return (
      '<section class="panel history-panel" aria-labelledby="historyTitle">' +
        '<div class="panel-head">' +
          "<div>" +
            '<p class="eyebrow">PRICE HISTORY</p>' +
            '<h2 id="historyTitle">价位记录</h2>' +
          "</div>" +
          '<span class="tag tag-outline">' + (stats.tracking_since ? "追踪自 " + esc(fmtDateAuto(stats.tracking_since)) : "暂无记录") + "</span>" +
        "</div>" +
        '<div class="chart-wrap" id="priceChart"></div>' +
        '<p class="chart-note">' + esc(note) + "</p>" +
        (history.length
          ? '<details class="history-details">' +
              '<summary class="history-summary">查看价位明细 <span class="history-count">' + history.length + " 条记录</span></summary>" +
              '<div class="history-table-wrap">' +
                '<table class="history-table">' +
                  "<thead><tr><th>记录时间</th><th>官网现价</th><th>原价 / 促销</th><th>有货尺码</th></tr></thead>" +
                  "<tbody>" + rows + "</tbody>" +
                "</table>" +
              "</div>" +
            "</details>"
          : "") +
      "</section>"
    );
  }

  function renderDetail(data) {
    const product = data.product;
    const stats = data.stats || {};
    const price = Number(product.price);
    const origin = Number(product.origin_price);
    const hasDiscount = Number.isFinite(origin) && origin > price;
    const discount = formatDiscount(product.discount);
    const badges = [
      statusBadge(product),
      product.is_new && product.label !== "new_product" && product.label !== "new_arrival" ? '<span class="tag tag-green">新品</span>' : "",
      product.gender ? '<span class="tag tag-outline">' + esc(product.gender) + "</span>" : "",
      product.season ? '<span class="tag tag-outline">' + esc(product.season) + "</span>" : "",
    ].join("");
    const fullName = product.full_name && product.full_name !== product.name
      ? '<p class="detail-fullname">' + esc(product.full_name) + "</p>"
      : "";
    const promo = promoText(product);
    const trendChip = stats.trend === "down" && stats.price_change !== null && stats.price_change !== undefined
      ? '<span class="trend-chip down">较上次 ↓ ¥' + fmtPrice(Math.abs(Number(stats.price_change))) + "</span>"
      : stats.trend === "up" && stats.price_change !== null && stats.price_change !== undefined
        ? '<span class="trend-chip up">较上次 ↑ ¥' + fmtPrice(Math.abs(Number(stats.price_change))) + "</span>"
        : "";
    const atLowestTag = stats.at_lowest && stats.snapshot_count > 1 ? '<span class="tag tag-green">当前为跟踪低价</span>' : "";
    const previousPrice = stats.previous_price === null || stats.previous_price === undefined
      ? "—"
      : "¥" + fmtPrice(stats.previous_price);
    const lowestPrice = stats.lowest_price === null || stats.lowest_price === undefined
      ? "—"
      : "¥" + fmtPrice(stats.lowest_price);
    const trackingStart = stats.tracking_since ? fmtDateAuto(stats.tracking_since) : "—";
    const warning = data.stale
      ? '<div class="alert alert-warn">' + icon("alert") + "<span>优衣库官网暂时无法访问" + (data.warning ? "（" + esc(data.warning) + "）" : "") + "，以下是 " + esc(fmtDateTime(product.updated_at)) + " 保存的上次查询数据，价格与库存可能已经变化。</span></div>"
      : "";
    const followLabel = product.following ? "已关注 · 点击取消" : "关注这件商品";
    const fetchedText = data.stale
      ? "当前展示的是上次成功查询时保存的数据，更新于 " + fmtDateTime(product.updated_at) + "。"
      : "官网价格与线上库存查询于 " + fmtDateTime(product.updated_at) + "。库存状态为官网公开接口的粗略快照，部分数量按接口上限显示，请以官网商品页为准。";

    mainEl.innerHTML =
      '<div class="view detail-view">' +
        '<div class="detail-topbar">' +
          '<a class="back-link" href="#/" data-action="go-back">' + icon("back") + "返回上一页</a>" +
          '<div class="detail-toolbar">' +
            '<span class="updated-note">查询于 ' + esc(fmtRelative(product.updated_at)) + "</span>" +
            '<button class="btn btn-soft btn-sm" type="button" data-action="refresh-detail" data-product-id="' + esc(product.product_id) + '">' + icon("refresh") + '<span class="refresh-label">刷新当前价</span></button>' +
          "</div>" +
        "</div>" +
        warning +
        '<article class="detail-hero">' +
          '<div class="detail-media">' +
            '<img src="' + esc(imgSrc(product.image_url)) + '" alt="' + esc(product.name) + '" data-fallback="1" decoding="async">' +
          "</div>" +
          '<div class="detail-info">' +
            (badges ? '<div class="badge-row detail-badges">' + badges + "</div>" : "") +
            '<h1 class="detail-title">' + esc(product.name) + "</h1>" +
            fullName +
            '<div class="detail-price">' +
              '<span class="price-now"><span class="currency">¥</span>' + fmtPrice(product.price) + "</span>" +
              (hasDiscount ? '<s class="price-origin">原价 ¥' + fmtPrice(product.origin_price) + "</s>" : "") +
              (hasDiscount && discount ? '<span class="discount-badge">' + esc(discount) + "</span>" : "") +
              trendChip +
              atLowestTag +
            "</div>" +
            (promo ? '<div class="promo-banner">' + icon("clock") + "<span>" + esc(promo) + "</span></div>" : "") +
            '<div class="detail-facts">' +
              '<div class="fact"><span class="fact-label">上次价</span><span class="fact-value">' + esc(previousPrice) + "</span></div>" +
              '<div class="fact"><span class="fact-label">跟踪低价</span><span class="fact-value' + (stats.at_lowest ? " is-low" : "") + '">' + esc(lowestPrice) + "</span></div>" +
              '<div class="fact"><span class="fact-label">跟踪起始</span><span class="fact-value" title="' + esc(fmtDateTime(stats.tracking_since)) + '">' + esc(trackingStart) + "</span></div>" +
            "</div>" +
            '<div class="detail-actions">' +
              '<button class="btn btn-follow btn-lg' + (product.following ? " is-followed" : "") + '" id="detailFollowBtn" type="button" data-action="toggle-follow" data-product-id="' + esc(product.product_id) + '" aria-pressed="' + (product.following ? "true" : "false") + '" data-followed-label="已关注 · 点击取消" data-unfollow-label="关注这件商品">' +
                icon("heart") +
                '<span class="follow-label">' + esc(followLabel) + "</span>" +
              "</button>" +
              '<a class="btn btn-outline btn-lg" href="' + esc(product.product_url) + '" target="_blank" rel="noopener noreferrer">' + icon("external") + "去官网看看</a>" +
              '<button class="btn btn-soft btn-lg" type="button" data-action="copy-code" data-code="' + esc(product.code) + '">' + icon("copy") + "复制货号</button>" +
            "</div>" +
            '<p class="detail-fetched">' + icon("clock") + "<span>" + esc(fetchedText) + "</span></p>" +
          "</div>" +
        "</article>" +
        stockPanelHtml(data) +
        historyPanelHtml(data) +
      "</div>";
    const chart = document.getElementById("priceChart");
    mountChart(chart, data.history || []);
  }

  async function renderDetailPage(productId, token) {
    mainEl.innerHTML = detailSkeletonHtml();
    try {
      const data = await apiFetch("/api/products/" + encodeURIComponent(productId));
      if (token !== STATE.routeToken) return;
      STATE.detail = data;
      renderDetail(data);
    } catch (err) {
      if (token !== STATE.routeToken) return;
      const title = err.status === 404 ? "没有找到这件商品" : "商品详情加载失败";
      const message = err.status === 404 ? "请确认货号或商品链接是否正确，商品可能已经下架。" : (err.message || "请稍后重试");
      mainEl.innerHTML =
        '<div class="view detail-view">' +
          '<div class="detail-topbar"><a class="back-link" href="#/">' + icon("back") + "返回首页</a></div>" +
          errorStateHtml(title, message, err.status !== 404) +
        "</div>";
    }
  }

  async function refreshDetail(button) {
    const id = button.dataset.productId || "";
    if (!id || STATE.detailRefreshing) return;
    STATE.detailRefreshing = true;
    button.disabled = true;
    button.classList.add("is-loading");
    const label = button.querySelector(".refresh-label");
    if (label) label.textContent = "刷新中…";
    try {
      const data = await apiFetch("/api/products/" + encodeURIComponent(id));
      const route = parseHash();
      if (route.name === "product" && route.productId === id) {
        STATE.detail = data;
        renderDetail(data);
        if (data.stale) toast("官网暂时不可用，已显示上次保存的数据", "error", 4200);
        else toast("已刷新当前价格与尺码库存", "success");
      }
    } catch (err) {
      toast(err.message || "刷新失败，请稍后重试", "error", 4600);
      if (button.isConnected) {
        button.disabled = false;
        button.classList.remove("is-loading");
        if (label) label.textContent = "刷新当前价";
      }
    } finally {
      STATE.detailRefreshing = false;
    }
  }

  /* ---------- Follow / copy actions ---------- */
  function setFollowButtonState(button, followed) {
    button.classList.toggle("is-followed", followed);
    button.setAttribute("aria-pressed", followed ? "true" : "false");
    const label = button.querySelector(".follow-label");
    if (label) label.textContent = followed ? (button.dataset.followedLabel || "已关注") : (button.dataset.unfollowLabel || "关注");
  }

  function updateFollowButtons(id, followed) {
    document.querySelectorAll('[data-action="toggle-follow"][data-product-id="' + id + '"]').forEach(function (button) {
      setFollowButtonState(button, followed);
    });
  }

  async function toggleFollow(button) {
    const id = button.dataset.productId || "";
    if (!id || STATE.pendingIds.has(id)) return;
    const wasFollowed = button.getAttribute("aria-pressed") === "true";
    STATE.pendingIds.add(id);
    document.querySelectorAll('[data-action="toggle-follow"][data-product-id="' + id + '"]').forEach(function (btn) {
      btn.disabled = true;
    });
    const label = button.querySelector(".follow-label");
    if (label) label.textContent = wasFollowed ? "取消中…" : "关注中…";
    try {
      const result = await apiFetch("/api/watchlist/" + encodeURIComponent(id), { method: wasFollowed ? "DELETE" : "POST" });
      const nowFollowed = !!result.following;
      updateFollowButtons(id, nowFollowed);
      setNavCount(result.following_count);
      if (STATE.detail && STATE.detail.product && STATE.detail.product.product_id === id) {
        STATE.detail.product.following = nowFollowed;
      }
      if (STATE.search && Array.isArray(STATE.search.items)) {
        STATE.search.items.forEach(function (item) {
          if (item.product_id === id) item.followed = nowFollowed;
        });
      }
      if (STATE.deals && Array.isArray(STATE.deals.items)) {
        STATE.deals.items.forEach(function (item) {
          if (item.product_id === id) item.followed = nowFollowed;
        });
      }
      toast(nowFollowed ? "已加入关注，之后会自动记录价格变化" : "已取消关注，历史价位记录仍保留", nowFollowed ? "success" : "info");
      syncStatusSilently();
    } catch (err) {
      toast(err.message || "操作失败，请稍后重试", "error", 4400);
    } finally {
      STATE.pendingIds.delete(id);
      document.querySelectorAll('[data-action="toggle-follow"][data-product-id="' + id + '"]').forEach(function (btn) {
        if (!btn.isConnected) return;
        btn.disabled = false;
        setFollowButtonState(btn, btn.getAttribute("aria-pressed") === "true");
      });
    }
  }

  async function copyCode(code) {
    if (!code) return;
    let ok = false;
    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(code);
        ok = true;
      }
    } catch (err) {
      ok = false;
    }
    if (!ok) {
      try {
        const textarea = document.createElement("textarea");
        textarea.value = code;
        textarea.setAttribute("readonly", "");
        textarea.style.position = "fixed";
        textarea.style.left = "-9999px";
        textarea.style.opacity = "0";
        document.body.appendChild(textarea);
        textarea.select();
        ok = document.execCommand("copy");
        document.body.removeChild(textarea);
      } catch (err) {
        ok = false;
      }
    }
    toast(ok ? "已复制货号 " + code : "复制失败，请手动记下货号 " + code, ok ? "success" : "error");
  }

  /* ---------- Event wiring & routing ---------- */
  async function onClick(event) {
    const target = event.target.closest ? event.target.closest("[data-action]") : null;
    if (!target || !mainEl.contains(target)) return;
    const action = target.dataset.action;
    if (action === "go-back") {
      event.preventDefault();
      goBack();
    } else if (action === "quick-search") {
      navigateToSearch(target.dataset.query || "");
    } else if (action === "toggle-follow") {
      toggleFollow(target);
    } else if (action === "unfollow") {
      unfollowItem(target);
    } else if (action === "refresh-all") {
      refreshAll(target);
    } else if (action === "refresh-detail") {
      refreshDetail(target);
    } else if (action === "filter-deals") {
      switchDealTier(target.dataset.tier || "good");
    } else if (action === "filter-deal-gender") {
      STATE.dealGender = target.dataset.value || "all";
      STATE.dealCategory = "all";
      STATE.dealVisibleCount = 24;
      renderDealsGrid();
    } else if (action === "filter-deal-category") {
      STATE.dealCategory = target.dataset.value || "all";
      STATE.dealVisibleCount = 24;
      renderDealsGrid();
    } else if (action === "reset-deal-filters") {
      STATE.dealGender = "all";
      STATE.dealCategory = "all";
      STATE.dealVisibleCount = 24;
      renderDealsGrid();
    } else if (action === "refresh-deals") {
      refreshDeals(target);
    } else if (action === "more-deals") {
      STATE.dealVisibleCount += 24;
      renderDealsGrid();
    } else if (action === "retry-route") {
      handleRoute();
    } else if (action === "load-more") {
      loadMoreResults(target);
    } else if (action === "copy-code") {
      copyCode(target.dataset.code || "");
    }
  }

  function onSubmit(event) {
    const form = event.target.closest ? event.target.closest("form[data-search-form]") : null;
    if (!form) return;
    event.preventDefault();
    const input = form.querySelector('input[name="q"]');
    const query = String(input ? input.value : "").trim();
    if (!query) {
      toast("请输入货号或关键词", "error");
      if (input) input.focus();
      return;
    }
    navigateToSearch(query);
  }

  function onImageError(event) {
    const target = event.target;
    if (!(target instanceof HTMLImageElement)) return;
    if (!target.dataset.fallback || target.dataset.failed === "1") return;
    target.dataset.failed = "1";
    target.src = PLACEHOLDER_IMG;
  }

  function handleRoute() {
    const token = ++STATE.routeToken;
    const route = parseHash();
    STATE.routeName = route.name;
    window.scrollTo(0, 0);
    if (route.name === "home") {
      setActiveNav("home");
      renderHome(token);
    } else if (route.name === "watchlist") {
      setActiveNav("watchlist");
      renderWatchlistPage(token);
    } else if (route.name === "deals") {
      setActiveNav("deals");
      renderDealsPage(route.tier, route.gender, route.category, token);
      apiFetch("/api/status").then(function (data) {
        if (token === STATE.routeToken) {
          STATE.status = data;
          setNavCount(data.watchlist_count);
        }
      }).catch(function () {});
    } else if (route.name === "search") {
      setActiveNav("home");
      renderSearchPage(route.query, token);
      apiFetch("/api/status").then(function (data) {
        if (token === STATE.routeToken) {
          STATE.status = data;
          setNavCount(data.watchlist_count);
        }
      }).catch(function () {});
    } else if (route.name === "product") {
      setActiveNav("home");
      renderDetailPage(route.productId, token);
      apiFetch("/api/status").then(function (data) {
        if (token === STATE.routeToken) {
          STATE.status = data;
          setNavCount(data.watchlist_count);
        }
      }).catch(function () {});
    } else {
      location.hash = "#/";
    }
  }

  function init() {
    mainEl.addEventListener("click", onClick);
    mainEl.addEventListener("submit", onSubmit);
    mainEl.addEventListener("error", onImageError, true);
    window.addEventListener("hashchange", handleRoute);
    window.addEventListener("resize", function () {
      if (STATE.resizeTimer) clearTimeout(STATE.resizeTimer);
      STATE.resizeTimer = setTimeout(redrawCharts, 160);
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        document.querySelectorAll(".chart-tip.is-visible").forEach(function (tip) {
          tip.classList.remove("is-visible");
        });
      }
    });
    document.querySelectorAll(".main-nav a").forEach(function (link) {
      link.addEventListener("click", function (event) {
        const targetName = link.dataset.nav || "";
        const onHomeHash = location.hash === "" || location.hash === "#/" || location.hash === "#";
        if (
          (targetName === "home" && STATE.routeName === "home" && onHomeHash) ||
          (targetName === "deals" && STATE.routeName === "deals") ||
          (targetName === "watchlist" && STATE.routeName === "watchlist")
        ) {
          // 已经在该页面时不再跳转（例如在首页点“折扣”不能被误拦），只回到顶部。
          event.preventDefault();
          window.scrollTo({ top: 0, behavior: "smooth" });
        }
      });
    });
    if (!location.hash) {
      try {
        history.replaceState(null, "", "#/");
      } catch (err) {
        location.hash = "#/";
      }
    }
    handleRoute();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
