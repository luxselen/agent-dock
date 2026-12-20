/* Agent Dock（代理坞）· 前端 */
(() => {
  "use strict";

  const ICON = {
    overview: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><rect x="3" y="3" width="7.5" height="7.5" rx="2"/><rect x="13.5" y="3" width="7.5" height="7.5" rx="2"/><rect x="3" y="13.5" width="7.5" height="7.5" rx="2"/><rect x="13.5" y="13.5" width="7.5" height="7.5" rx="2"/></svg>',
    agents: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><circle cx="12" cy="8" r="3.2"/><path d="M5 20c0-3.6 3.1-6 7-6s7 2.4 7 6"/></svg>',
    dispatch: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M4 6h9M4 12h6M4 18h9"/><path d="M17 9l3 3-3 3"/><path d="M13 12h7"/></svg>',
    jobs: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><rect x="3.5" y="4.5" width="17" height="15" rx="2.5"/><path d="M7.5 9.5h9M7.5 13h6"/></svg>',
    schedules: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><circle cx="12" cy="12" r="8.2"/><path d="M12 7.6V12l3 2"/></svg>',
    prompts: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M5 4.5h9l5 5V19a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 19V6A1.5 1.5 0 0 1 5 4.5z"/><path d="M14 4.5V10h5"/></svg>',
    credentials: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><circle cx="8" cy="12" r="4"/><path d="M12 12h8.5M17.5 12v3M20.5 12v2"/></svg>',
    settings: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.6 1.6 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.6 1.6 0 0 0-1.8-.3 1.6 1.6 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.6 1.6 0 0 0-1-1.5 1.6 1.6 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.6 1.6 0 0 0 .3-1.8 1.6 1.6 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.6 1.6 0 0 0 1.5-1 1.6 1.6 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.6 1.6 0 0 0 1.8.3H9a1.6 1.6 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.6 1.6 0 0 0 1 1.5 1.6 1.6 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.6 1.6 0 0 0-.3 1.8V9a1.6 1.6 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.6 1.6 0 0 0-1.5 1z"/></svg>',
    play: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M7 4.5l12 7.5-12 7.5z"/></svg>',
    plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    trash: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M4 7h16M9.5 7V4.5h5V7M6.5 7l1 13h9l1-13"/></svg>',
    x: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
    folder: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M3.5 7.5A1.5 1.5 0 0 1 5 6h4l2 2.5h8a1.5 1.5 0 0 1 1.5 1.5v8A1.5 1.5 0 0 1 19 19.5H5A1.5 1.5 0 0 1 3.5 18z"/></svg>',
    copy: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><rect x="8.5" y="8.5" width="11" height="11" rx="2"/><path d="M15 5.5H6.5A1.5 1.5 0 0 0 5 7v8.5"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M4.5 12.5l5 5 10-11"/></svg>',
    empty: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"><rect x="3.5" y="5" width="17" height="14" rx="2.5"/><path d="M3.5 10h17"/></svg>',
    refresh: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M21 12a9 9 0 1 1-3-6.7"/><path d="M21 3v5h-5"/></svg>',
    doc: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M6 3.5h7l5 5V20a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4.5a1 1 0 0 1 1-1z"/><path d="M13 3.5V9h5M8 13h8M8 16.5h5"/></svg>',
    edit: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="M4 20h4l10-10-4-4L4 16z"/><path d="M13.5 6.5l4 4"/></svg>',
    compose: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><circle cx="6" cy="6" r="2.4"/><circle cx="18" cy="6" r="2.4"/><circle cx="12" cy="18" r="2.4"/><path d="M8.4 6h7.2M7 8l4 7.6M17 8l-4 7.6"/></svg>'
  };

  const NAV = [
    { id: "overview", name: "总览", icon: "overview" },
    { id: "agents", name: "智能体库", icon: "agents" },
    { id: "dispatch", name: "调度台", icon: "dispatch" },
    { id: "compose", name: "编排", icon: "compose" },
    { id: "workflows", name: "工作流", icon: "compose" },
    { id: "jobs", name: "任务", icon: "jobs" },
    { id: "env", name: "环境", icon: "folder" },
    { id: "schedules", name: "定时调度", icon: "schedules" },
    { id: "prompts", name: "提示词", icon: "prompts" },
    { id: "credentials", name: "凭证", icon: "credentials" },
    { id: "settings", name: "设置", icon: "settings" },
    { id: "views", name: "治理视图", icon: "overview", hidden: true }
  ];

  const S = {
    boot: null,
    overview: null,
    agents: [],
    categories: [],
    agentQ: "",
    agentCat: "",
    agentTag: "",
    agentOnlyReady: false,
    agentSelected: new Set(),
    envSummary: null,
    envTasks: [],
    envPageStatus: "all",
    envPageQ: "",
    envShowTest: false,
    envPageTasks: [],
    envPageSummary: {},
    envBatch: null,
    envTimer: null,
    envDetailTimer: null,
    jobsReqSeq: 0,
    draft: { name: "", prompt: "", timeout: 900, priority: 5, steps: [] },
    jobs: [],
    jobsFilter: "",
    jobsShowArchived: false,
    hideNoise: localStorage.getItem("hub.hideNoise") !== "0",
    sideOpen: localStorage.getItem("hub.sideTasks") !== "0",
    side: { pinned: [], recent: [], total: 0, archived_count: 0 },
    task: null,
    taskSel: 0,
    taskLogOff: 0,
    schedules: [],
    prompts: [],
    library: [],
    cred: null,
    credDefs: [],
    profiles: [],
    credQ: "",
    credOnlyMissing: false,
    credImport: false,
    credOptOpen: false,
    settingsAdv: false,
    templates: [],
    settings: {},
    workflows: [],
    wfCat: "",
    wfQ: "",
    wfTab: "templates",
    wfPreview: null,
    compose: { reqId: "", reqText: "", plan: null, candidates: [], check: null, events: [], note: "",
      loaded: "", tpl: null, railOpen: false, eventsAll: false, riskOpen: false, openStep: {} },
    viewCache: [],
    drawer: null,
    logTimer: null,
    pollTimer: null
  };

  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const defaultStepTimeout = () => Number((S.settings || {}).default_timeout) || 900;

  // 主操作防重复点击：只锁当前按钮/操作，不做全局阻塞。
  // key 约定为 "操作:目标 id"，页面重绘后同 key 的点击仍会被 inFlight 拦下。
  const inFlight = new Set();

  function beginAction(btn, key, label) {
    if (!btn) return null;
    const opKey = key || btn.dataset.opKey || "";
    if (!opKey || inFlight.has(opKey)) return null;
    inFlight.add(opKey);
    btn.dataset.opKey = opKey;
    btn.dataset.opPrevDisabled = btn.disabled ? "1" : "0";
    if (label) {
      btn.dataset.opPrevHtml = btn.innerHTML;
      btn.textContent = label;
    }
    btn.disabled = true;
    btn.setAttribute("aria-busy", "true");
    return opKey;
  }

  function endAction(btn, key) {
    if (!key) return;
    inFlight.delete(key);
    if (!btn) return;
    btn.removeAttribute("aria-busy");
    if (!btn.isConnected) return;
    if (btn.dataset.opPrevHtml != null) {
      btn.innerHTML = btn.dataset.opPrevHtml;
      delete btn.dataset.opPrevHtml;
    }
    btn.disabled = btn.dataset.opPrevDisabled === "1";
    delete btn.dataset.opPrevDisabled;
  }

  async function withBusy(btn, key, label, fn) {
    const active = beginAction(btn, key, label);
    if (!active) return false;
    try {
      return await fn();
    } finally {
      endAction(btn, active);
    }
  }

  // README 轻量渲染：先转义再套结构，避免把原始 # 与 ** 直接甩给用户
  function mdLite(src) {
    let t = esc(src || "").replace(/\r\n/g, "\n");
    t = t.replace(/!\[[^\]]*\]\([^)]*\)/g, "");
    t = t.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,
      (m, txt, url) => '<a href="' + url + '" target="_blank" rel="noopener">' + txt + "</a>");
    const lines = t.split("\n");
    const out = [];
    let inList = false;
    lines.forEach((ln) => {
      const s = ln.trim();
      if (/^#{1,6}\s+/.test(s)) {
        if (inList) { out.push("</ul>"); inList = false; }
        out.push('<div class="md-h">' + s.replace(/^#{1,6}\s+/, "") + "</div>");
        return;
      }
      if (/^([-*+]|\d+\.)\s+/.test(s)) {
        if (!inList) { out.push("<ul>"); inList = true; }
        out.push("<li>" + s.replace(/^([-*+]|\d+\.)\s+/, "") + "</li>");
        return;
      }
      if (inList && !s) { out.push("</ul>"); inList = false; return; }
      if (!s) { out.push('<div class="md-gap"></div>'); return; }
      if (inList) { out.push("</ul>"); inList = false; }
      out.push("<p>" + s + "</p>");
    });
    if (inList) out.push("</ul>");
    let html = out.join("");
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    return html;
  }

  function toast(msg, kind = "ok") {
    const wrap = $("#toasts");
    const el = document.createElement("div");
    el.className = "toast " + kind;
    el.innerHTML = (kind === "err" ? ICON.x : ICON.check) + "<span>" + esc(msg) + "</span>";
    wrap.appendChild(el);
    setTimeout(() => { el.classList.add("out"); setTimeout(() => el.remove(), 250); }, 2600);
  }

  async function api(path, opts) {
    const res = await fetch(path, Object.assign({ headers: { "Content-Type": "application/json" } }, opts || {}));
    let data;
    try { data = await res.json(); } catch (e) { throw new Error("响应解析失败"); }
    if (!res.ok || data.ok === false) throw new Error(data.error || ("请求失败 " + res.status));
    return data;
  }

  const fmtTime = (t) => {
    if (!t) return "—";
    const d = new Date(t * 1000);
    const p = (n) => String(n).padStart(2, "0");
    return (d.getMonth() + 1) + "-" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  };
  const fmtDur = (sec) => {
    if (sec == null || isNaN(sec)) return "—";
    if (sec < 60) return Math.round(sec) + " 秒";
    const m = Math.floor(sec / 60), s = Math.round(sec % 60);
    if (m < 60) return m + " 分 " + s + " 秒";
    return Math.floor(m / 60) + " 小时 " + (m % 60) + " 分";
  };
  const STATUS_PLAN = { draft: "待确认", pending: "待确认", confirmed: "已确认", rejected: "已拒绝", failed: "生成失败" };
  const STATUS_CN = { queued: "排队", preparing: "准备", running: "运行中", waiting_approval: "待审批", success: "成功", failed: "失败", stopped: "已停止", canceled: "已取消", timeout: "超时", skipped: "已跳过",
    preparing_venv: "建环境", installing: "装依赖", verifying: "校验中", interrupted: "已中断" };
  const ENV_STATUS_CN = { queued: "排队", preparing_venv: "建环境", installing: "装依赖", verifying: "校验中",
    success: "已就绪", failed: "失败", stopped: "已停止", interrupted: "已中断" };
  const ENV_STAGE_CN = { queued: "排队", create_venv: "创建独立环境", upgrade_pip: "升级 pip", install_requirements: "安装依赖",
    verify: "校验依赖", done: "完成", failed: "失败", stopped: "已停止", interrupted: "已中断" };
  const ENV_MODE_CN = { venv: "独立环境就绪", main: "当前解释器已满足依赖", missing: "缺依赖，需建环境", none: "无依赖清单", unknown: "未知" };
  const ENV_BATCH_ACTION = { created: "已创建", reused: "复用进行中", skipped: "已跳过", error: "失败" };
  const statusBadge = (s) => '<span class="status ' + esc(s) + '"><i></i>' + esc(STATUS_CN[s] || s) + "</span>";
  // 标签行：每行最多 2 个，超出折叠为 +N（N 的 title 里放完整清单）
  const tagRow = (tags, max) => {
    const lim = max || 2;
    const arr = (tags || []).filter(Boolean);
    if (!arr.length) return "";
    const shown = arr.slice(0, lim).join("");
    const rest = arr.length - lim;
    return '<div class="tagrow">' + shown +
      (rest > 0 ? '<span class="more" title="' + esc(arr.slice(lim).join("、")) + '">+' + rest + "</span>" : "") + "</div>";
  };
  const KIND_CN = { streamlit: "streamlit", script: "脚本", api: "服务", web: "前端", gradio: "gradio", skill: "技能", notebook: "笔记本", unknown: "文档" };

  // ------------------------------------------------------------------ 数据加载
  async function boot() {
    const data = await api("/api/bootstrap");
    S.settings = data.settings;
    S.overview = data.overview;
    S.categories = data.categories || [];
    S.templates = data.templates || [];
    S.library = data.builtin_prompts || [];
    await loadAgents();
    await loadProfiles();
    await loadWorkflows();
    await loadEnvBadge();
    renderNav();
    await loadSideTasks();
    setInterval(() => { if (!document.hidden) { loadSideTasks(); loadEnvBadge(); } }, 15000);
    bindGlobalSearch();
    route();
    setInterval(tickClock, 1000);
    tickClock();
  }

  async function loadAgents() {
    const data = await api("/api/agents");
    S.agents = data.agents || [];
  }

  async function loadProfiles() {
    try {
      const data = await api("/api/model-profiles");
      S.profiles = data.profiles || [];
      S.profileDefault = data.default_id || "";
      S.providers = data.providers || [];
    } catch (e) { /* 设置页会提示 */ }
  }

  async function loadWorkflows() {
    try {
      const data = await api("/api/workflows");
      S.workflows = data.workflows || [];
    } catch (e) { /* 模板加载失败不阻塞启动 */ }
  }

  async function loadOverview(silent) {
    try {
      const data = await api("/api/overview");
      S.overview = data.overview;
      S.categories = data.overview.categories || S.categories;
      if (!silent) renderNav();
    } catch (e) { /* 轮询失败静默 */ }
  }

  // 顶栏全局搜索：输入即跳智能体库，"/" 聚焦
  function bindGlobalSearch() {
    const el = $("#global-q");
    if (!el) return;
    el.addEventListener("input", () => {
      S.agentQ = el.value;
      if (S.view !== "agents") { go("agents"); return; }
      const aq = $("#aq");
      if (aq && aq.value !== S.agentQ) aq.value = S.agentQ;
      paintAgents();
    });
    document.addEventListener("keydown", (e) => {
      const tag = (document.activeElement && document.activeElement.tagName) || "";
      if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(tag)) {
        e.preventDefault(); el.focus(); el.select();
      } else if (e.key === "Escape" && document.activeElement === el) {
        el.blur();
      }
    });
  }

  function tickClock() {
    const d = new Date();
    const p = (n) => String(n).padStart(2, "0");
    $("#clock").textContent = d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) + " " +
      p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds());
  }

  // ------------------------------------------------------------------ 导航
  function renderNav() {
    const ov = S.overview || {};
    const envs = S.envSummary || (ov.env_tasks || {});
    const counts = {
      agents: ov.agents_total || 0,
      jobs: (ov.jobs && (ov.jobs.queued + ov.jobs.running)) || 0,
      env: (envs.active || 0) + (envs.failed || 0),
      schedules: ov.schedules || 0,
      prompts: (S.prompts || []).length || 0,
      credentials: S.cred ? Math.max(0, (S.cred.total_required || 0) - (S.cred.configured_required || 0)) : 0
    };
    const activeId = S.view === "tasks" ? "jobs" : S.view;
    $("#nav").innerHTML = '<div class="gname">工作区</div>' + NAV.filter((n) => !n.hidden).map((n) => {
      const c = counts[n.id];
      return '<div class="nav-item' + (activeId === n.id ? " active" : "") + '" data-go="' + n.id + '">' +
        ICON[n.icon] + "<span>" + n.name + "</span>" +
        (c ? '<span class="count">' + c + "</span>" : "") + "</div>";
    }).join("") +
      '<div class="side-tasks" id="side-tasks"></div>';
    $$("#nav [data-go]").forEach((el) => el.addEventListener("click", () => go(el.dataset.go)));
    paintSideTasks();
  }

  // 左侧「我的任务」：保留 ≤5 + 最近 ≤8，只放摘要，右上角省略号给操作
  function paintSideTasks() {
    const host = $("#side-tasks");
    if (!host) return;
    const s = S.side || { pinned: [], recent: [], total: 0 };
    // 保留的任务不受降噪影响：用户点名要留在侧栏的，就必须看得见
    const pinList = s.pinned || [];
    const recAll = s.recent || [];
    const recList = S.hideNoise ? recAll.filter((j) => !isNoiseJob(j)) : recAll;
    const folded = recAll.length - recList.length;
    const row = (j) => '<div class="st-row' + (S.view === "tasks" && S.task && S.task.job.id === j.id ? " on" : "") +
      '" data-task="' + esc(j.id) + '">' +
      '<i class="dot ' + (j.status === "success" ? "ok" : (j.status === "failed" || j.status === "timeout" ? "bad" : "idle")) + '"></i>' +
      '<span class="st-name" title="' + esc(j.name) + '">' + esc(j.name) + "</span>" +
      (j.pinned ? '<span class="st-pin">钉</span>' : "") +
      '<button class="st-more" data-stmenu="' + esc(j.id) + '" title="任务操作">…</button></div>';
    host.innerHTML =
      '<div class="st-head" id="st-toggle"><span class="gname">我的任务</span>' +
      '<span class="spacer"></span><span class="st-ic">' + (S.sideOpen ? "收起" : "展开") + "</span></div>" +
      (S.sideOpen
        ? '<div class="st-body">' +
          (pinList.length ? '<div class="st-group">保留</div>' + pinList.map(row).join("") : "") +
          (recList.length ? '<div class="st-group">最近</div>' + recList.map(row).join("")
            : (pinList.length ? "" : '<div class="st-empty">还没有任务</div>')) +
          (folded ? '<div class="st-empty">已折叠 ' + folded + " 条验收类</div>" : "") +
          '<div class="nav-item st-all" data-go="jobs"><span>全部任务 →</span></div>' +
          "</div>"
        : "");
    const toggle = $("#st-toggle");
    if (toggle) toggle.addEventListener("click", () => {
      S.sideOpen = !S.sideOpen;
      localStorage.setItem("hub.sideTasks", S.sideOpen ? "1" : "0");
      paintSideTasks();
    });
    $$("#side-tasks [data-task]").forEach((el) => el.addEventListener("click", (e) => {
      if (e.target.dataset.stmenu) return;
      go("tasks/" + el.dataset.task);
    }));
    $$("#side-tasks [data-stmenu]").forEach((el) => el.addEventListener("click", (e) => {
      e.stopPropagation();
      openJobMenu(el.dataset.stmenu);
    }));
    $$("#side-tasks [data-go]").forEach((el) => el.addEventListener("click", () => go(el.dataset.go)));
  }

  async function loadEnvBadge() {
    try {
      const d = await api("/api/env/summary");
      S.envSummary = d.summary || {};
      if (S.overview) S.overview.env_tasks = S.envSummary;
      if (S.view !== "env") renderNav();
    } catch (e) { /* 静默 */ }
  }

  async function loadSideTasks() {
    try {
      const d = await api("/api/jobs/sidebar?pinned_limit=5&recent_limit=8");
      S.side = { pinned: d.pinned || [], recent: d.recent || [], total: d.total || 0,
        archived_count: d.archived_count || 0 };
      paintSideTasks();
    } catch (e) { /* 静默：侧栏失败不该影响主流程 */ }
  }

  // 任务操作菜单（重命名/固定/归档/打开），侧栏与任务列表共用
  async function openJobMenu(id) {
    let job;
    try { job = (await api("/api/jobs/" + id)).job; } catch (e) { toast(e.message, "err"); return; }
    const body =
      '<div class="sum" style="margin-bottom:12px"><span class="mono-sm">#' + esc(job.id.slice(0, 6)) + "</span>" +
      '<span class="sep"></span>' + statusBadge(job.status) +
      '<span class="spacer"></span><span class="mono-sm">' + esc(job.agents || "—") + "</span></div>" +
      '<div class="row" style="gap:6px;flex-wrap:wrap">' +
      '<button class="btn sm" id="jm-open">打开工作区</button>' +
      '<button class="btn sm" id="jm-rename">重命名</button>' +
      '<button class="btn sm" id="jm-pin">' + (job.pinned ? "取消保留" : "保留到侧栏") + "</button>" +
      '<button class="btn sm" id="jm-arch">' + (job.archived_at ? "取消归档" : "归档") + "</button>" +
      "</div>" +
      (job.archived_at ? '<div class="note" style="margin-top:12px">已归档：' + esc(job.archived_at) + "，任务页默认不显示。</div>" : "") +
      (job.pinned ? '<div class="note" style="margin-top:12px">已保留：清理与轮转不会删它的运行目录与日志。</div>' : "");
    showDrawer(job.name, "任务操作", body, "", "jobmenu-" + id);
    $("#jm-open").addEventListener("click", () => { closeLayer(); go("tasks/" + id); });
    $("#jm-pin").addEventListener("click", async () => {
      await patchJob(id, { pinned: !job.pinned });
      closeLayer();
    });
    $("#jm-arch").addEventListener("click", async () => {
      await patchJob(id, { archived: !job.archived_at });
      closeLayer();
    });
    $("#jm-rename").addEventListener("click", () => {
      const box = document.createElement("div");
      box.className = "row";
      box.style.marginTop = "12px";
      box.innerHTML = '<input class="input" id="jm-name" value="' + esc(job.name) + '" maxlength="120">' +
        '<button class="btn primary sm" id="jm-save">保存</button>';
      $("#layer .d-body").appendChild(box);
      $("#jm-name").focus();
      $("#jm-save").addEventListener("click", async () => {
        await patchJob(id, { name: $("#jm-name").value });
        closeLayer();
      });
    });
  }

  async function patchJob(id, patch) {
    try {
      const r = await api("/api/jobs/" + id, { method: "PATCH", body: JSON.stringify(patch) });
      const what = r.changed && r.changed.length ? r.changed.join("、") : "无变化";
      toast("已更新：" + { renamed: "重命名", pinned: "保留", unpinned: "取消保留",
        archived: "归档", unarchived: "取消归档" }[r.changed[0]] || what);
      await loadSideTasks();
      if (S.view === "jobs") await loadJobs();
      else if (S.view === "tasks" && S.task && S.task.job.id === id) renderTaskWorkspace(id);
      if (S.task && S.task.job.id === id) S.task.job = Object.assign(S.task.job, r.job);
      return r;
    } catch (e) { toast(e.message, "err"); return null; }
  }

  function go(view) {
    if (S.logTimer) { clearTimeout(S.logTimer); S.logTimer = null; }
    if (S.pollTimer) { clearInterval(S.pollTimer); S.pollTimer = null; }
    location.hash = "#/" + view;
  }

  function route() {
    const raw = location.hash.replace(/^#\//, "") || "overview";
    const segs = raw.split("?")[0].split("/");
    const view = segs[0] || "overview";
    const qs = new URLSearchParams(raw.split("?")[1] || "");
    S.view = view === "tasks" ? "tasks" : (NAV.some((n) => n.id === view) ? view : "overview");
    renderNav();
    const meta = NAV.find((n) => n.id === S.view) || (S.view === "tasks" ? { id: "tasks", name: "任务工作区" } : NAV[0]);
    $("#crumb").innerHTML = esc(meta.name) + "<small>" + crumbSub(S.view) + "</small>";
    const viewEl = $("#view");
    viewEl.scrollTop = 0;
    if (S.view === "overview") { viewEl.innerHTML = renderOverview(); bindOverview(); startPoll(loadOverviewRefresh, 8000); }
    else if (S.view === "agents") {
      if (qs.get("tag")) S.agentTag = qs.get("tag");
      if (qs.get("cat")) S.agentCat = qs.get("cat");
      if (qs.get("q")) S.agentQ = qs.get("q");
      renderAgentsView();
      if (qs.get("a")) openAgent(qs.get("a"));
    }
    else if (S.view === "dispatch") { viewEl.innerHTML = renderDispatch(); bindDispatch(); }
    else if (S.view === "compose") {
      const pid = qs.get("p");
      if (pid) {
        renderComposeView();
        if (pid !== S.compose.loaded) loadComposePlan(pid);
      } else {
        // 从模板/旧计划返回编排首页时清理计划与模板状态，需求输入状态独立保留
        resetComposeState(false);
        renderComposeView();
      }
    }
    else if (S.view === "jobs") { renderJobsView(); if (qs.get("j")) openJob(qs.get("j")); }
    else if (S.view === "env") { renderEnvView(); }
    else if (S.view === "workflows") { renderWorkflowsPage(); }
    else if (S.view === "tasks") { renderTaskWorkspace(segs[1] || ""); }
    else if (S.view === "schedules") { renderSchedulesView(); }
    else if (S.view === "prompts") { renderPromptsView(); }
    else if (S.view === "credentials") { if (qs.get("import")) S.credImport = true; renderCredentialsView(); }
    else if (S.view === "settings") { renderSettingsView(); }
    else if (S.view === "views") { renderViewsPage(); }
  }

  function crumbSub(view) {
    if (view === "overview") return (S.overview && S.overview.registry_root) || "";
    if (view === "agents") return (S.overview && S.overview.agents_total ? S.overview.agents_total + " 个代理" : "");
    if (view === "dispatch") return "选择代理、下发任务、链式接力";
    if (view === "compose") return "";
    if (view === "workflows") return "场景模板与批量实例化";
    if (view === "jobs") return "队列与运行记录";
    if (view === "env") return "独立环境与依赖安装任务";
    if (view === "tasks") return S.task ? ("#" + S.task.job.id.slice(0, 6)) : "";
    if (view === "schedules") return "cron 定时触发";
    if (view === "prompts") return "模板与本地提示词资产";
    if (view === "credentials") return "全代理凭证一次配齐";
    if (view === "settings") return "运行环境与凭证";
    if (view === "views") return "8 张只读快照";
    return "";
  }

  function startPoll(fn, ms) {
    if (S.pollTimer) clearInterval(S.pollTimer);
    S.pollTimer = setInterval(fn, ms);
  }

  async function loadOverviewRefresh() {
    if (S.view !== "overview") return;
    const el = $("#view");
    const top = el.scrollTop;
    await loadOverview(true);
    // 只有数字真的变了才重绘，避免 8 秒一次的闪动
    const ov = S.overview || {};
    const sig = JSON.stringify([ov.agents_total, ov.agents_ready, ov.agents_needs_key,
      (ov.jobs || {}).running, (ov.jobs || {}).queued, (ov.jobs || {}).today_success,
      (ov.jobs || {}).today_failed, ov.alerts, ov.retrying, (ov.recent || []).slice(0, 5).map((r) => r.id + r.status)]);
    if (sig === S.overviewSig) return;
    S.overviewSig = sig;
    el.innerHTML = renderOverview();
    bindOverview();
    el.scrollTop = top;
  }

  // ------------------------------------------------------------------ 总览
  function renderOverview() {
    const ov = S.overview || {};
    const j = ov.jobs || {};
    const rawRecent = (ov.recent || []).filter((r) => !S.hideNoise || !isNoiseJob(r));
    const hiddenRecent = (ov.recent || []).length - rawRecent.length;
    const recent = rawRecent.slice(0, 5).map((r) =>
      '<div class="recent-row" data-job="' + esc(r.id) + '">' +
      '<span class="rn">' + esc(r.name) + "</span>" +
      statusBadge(r.status) +
      '<span class="rd">' + fmtDur((r.ended_at || Date.now() / 1000) - (r.created_at || 0)) + "</span></div>").join("");

    return "" +
      ((ov.alerts || 0) > 0
        ? '<div class="note err" style="margin-bottom:12px">' + ov.alerts + " 个定时任务连续失败已达阈值" +
          ((ov.retrying || 0) ? "，" + ov.retrying + " 个等待重试" : "") +
          ' <button class="link-btn" data-go="schedules">去处理 →</button></div>'
        : ((ov.retrying || 0) > 0
          ? '<div class="note warn" style="margin-bottom:12px">' + ov.retrying + ' 个定时任务失败后等待重试 <button class="link-btn" data-go="schedules">查看 →</button></div>' : "")) +
      '<div class="kpi">' +
      '<div><div class="k-label">代理总数</div><div class="k-value">' + (ov.agents_total || 0) + "</div></div>" +
      '<div><div class="k-label">可调度</div><div class="k-value">' + (ov.agents_ready || 0) + "</div>" +
      '<div class="k-sub">' + (ov.agents_needs_key || 0) + " 个待配凭证</div></div>" +
      '<div><div class="k-label">在途</div><div class="k-value">' + ((j.running || 0) + (j.queued || 0)) + "</div>" +
      '<div class="k-sub">运行 ' + (j.running || 0) + " · 排队 " + (j.queued || 0) + "</div></div>" +
      '<div><div class="k-label">今日成功</div><div class="k-value">' + (j.today_success || 0) + "</div>" +
      '<div class="k-sub">失败 ' + (j.today_failed || 0) + "</div></div>" +
      "</div>" +
      weekBar(ov.week) +
      '<div class="ghead"><span class="gt">治理视图</span><span class="gn">只读快照</span>' +
      '<span class="spacer"></span><button class="link-btn" data-go="views">查看全部视图 →</button></div>' +
      '<div class="vgrid two" id="views-wrap"><div class="vcard"><div class="note">读取中…</div></div></div>' +
      '<div class="panel" style="margin-top:16px"><div class="phead"><span class="pt">最近任务</span>' +
      (hiddenRecent ? '<span class="psub">已折叠 ' + hiddenRecent + " 条验收类</span>" : "") +
      '<span class="spacer"></span><button class="link-btn" data-go="jobs">全部任务 →</button></div>' +
      (recent ? '<div class="recent">' + recent + "</div>"
        : '<div class="empty">' + ICON.empty + "<span>还没有任务，去调度台下第一单</span></div>") +
      "</div>";
  }

  // 近 7 天成功率细条（纯 CSS，不引图表库）
  function weekBar(w) {
    const days = (w && w.days) || [];
    const done = (w && (w.success || 0) + (w.failed || 0)) || 0;
    if (!days.length || !w || !w.total || !done) {
      return '<div class="weekbar"><span class="wb-title">近 7 天</span>' +
        '<span class="wb-empty">还没有可统计的任务，跑几单后这里会出现逐日成功率</span></div>';
    }
    const segs = days.map((d) => {
      const n = (d.success || 0) + (d.failed || 0);
      const title = d.date + " 周" + d.weekday + "：成功 " + d.success + " · 失败 " + d.failed +
        (n ? "（" + d.success_rate + "%）" : "（无任务）");
      const okw = n ? Math.max(2, Math.round((d.success / n) * 100)) : 0;
      return '<span class="wb-seg' + (n ? "" : " idle") + '" title="' + esc(title) + '">' +
        (n ? '<i class="ok" style="width:' + okw + '%"></i>' +
             (d.failed ? '<i class="bad" style="width:' + (100 - okw) + '%"></i>' : "") : "") +
        "</span>";
    }).join("");
    return '<div class="weekbar"><span class="wb-title">近 7 天</span>' +
      '<span class="wb-bars">' + segs + "</span>" +
      '<span class="wb-rate"><b>' + w.success_rate + '%</b> 成功</span>' +
      '<span class="wb-note">' + w.success + " 成功 · " + w.failed + " 失败 · 按已出结果的任务算</span>" +
      '<span class="spacer"></span>' +
      '<span class="wb-axis">' + esc(days[0].label) + " → " + esc(days[days.length - 1].label) + "</span></div>";
  }

  // ------------------------------------------------------------------ 智能体视图
  function viewCard(v, snap, compact) {
    const p = (snap && snap.payload) || { kind: "text", text: (v.fallback_text || "视图暂不可用") };
    const gen = snap && snap.generated_at ? fmtTime(snap.generated_at) : "未生成";
    let inner = "";
    if (p.kind === "metric") {
      inner = '<div class="v-metrics">' + (p.metrics || []).map((m) =>
        '<div><div class="k-label">' + esc(m.label) + '</div><div class="k-value">' + esc(m.value) + "</div></div>").join("") + "</div>";
    } else if (p.kind === "table") {
      const rows = (p.rows || []).slice(0, compact ? 5 : 8);
      inner = rows.length
        ? '<div class="table-wrap"><table class="data"><thead><tr>' +
          (p.columns || []).map((c) => "<th>" + esc(c) + "</th>").join("") + "</tr></thead><tbody>" +
          rows.map((r) => "<tr>" + r.map((c) => '<td class="num">' + esc(c) + "</td>").join("") + "</tr>").join("") +
          "</tbody></table></div>"
        : '<div class="note">暂无数据</div>';
    } else if (p.kind === "trend") {
      const pts = p.points || [];
      const max = Math.max(1, ...pts.map((x) => x.total));
      inner = '<div class="v-trend">' + pts.map((x) => {
        const h = Math.max(2, Math.round((x.total / max) * 56));
        const okh = x.total ? Math.max(1, Math.round((x.success / max) * 56)) : 0;
        return '<div class="v-bar" title="' + esc(x.date) + "：" + x.total + " 单，成功 " + x.success + '">' +
          '<i style="height:' + h + 'px"></i><b style="height:' + okh + 'px"></b><span>' + esc(x.date) + "</span></div>";
      }).join("") + "</div>";
    } else if (p.kind === "distribution") {
      const items = p.items || [];
      const max = Math.max(1, ...items.map((x) => x.value));
      inner = items.length ? items.map((x) =>
        '<div class="row" style="gap:8px;align-items:center;padding:4px 0">' +
        '<span class="mono-sm" style="width:120px;flex:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap" title="' +
        esc(x.label) + '">' + esc(x.label) + "</span>" +
        '<span style="flex:1;height:4px;border-radius:2px;background:var(--surface2)"><span style="display:block;height:100%;border-radius:2px;width:' +
        Math.round((x.value / max) * 100) + '%;background:var(--accent)"></span></span>' +
        '<span class="num mono-sm" style="width:36px;text-align:right">' + x.value + "</span></div>").join("")
        : '<div class="note">暂无数据</div>';
    } else if (p.kind === "status_list") {
      inner = (p.items || []).map((it) =>
        '<div class="row" style="justify-content:space-between;padding:5px 0;border-bottom:.5px solid var(--line)">' +
        '<span class="row" style="gap:6px"><i class="dot ' + (it.ok ? "ok" : "bad") + '"></i>' + esc(it.label) + "</span>" +
        '<span class="mono-sm" style="color:var(--text-dim)">' + esc(it.detail) + "</span></div>").join("") ||
        '<div class="note">暂无数据</div>';
    } else {
      inner = '<div class="note">' + esc(p.text || v.fallback_text || "暂无数据") + "</div>";
    }
    return '<div class="vcard" data-view="' + esc(v.view_id) + '">' +
      '<div class="phead"><span class="pt">' + esc(v.title) + "</span>" +
      '<span class="psub">' + esc(gen) + "</span><span class=\"spacer\"></span>" +
      '<button class="icon-btn" data-vrefresh="' + esc(v.view_id) + '" title="刷新视图">' + ICON.refresh + "</button></div>" +
      inner + "</div>";
  }

  async function fetchViews() {
    let views = [];
    try { views = (await api("/api/views")).views || []; } catch (e) { return []; }
    let snaps = await Promise.all(views.map((v) =>
      api("/api/views/" + v.view_id + "/data").then((r) => r.view).catch(() => null)));
    const empty = views.filter((v, i) => !snaps[i] || snaps[i].status === "empty");
    if (empty.length) {
      await Promise.all(empty.map((v) =>
        api("/api/views/" + v.view_id + "/refresh", { method: "POST", body: "{}" }).catch(() => null)));
      snaps = await Promise.all(views.map((v) =>
        api("/api/views/" + v.view_id + "/data").then((r) => r.view).catch(() => null)));
    }
    return views.map((v, i) => ({ view: v, snap: snaps[i] }));
  }

  function wireViewRefresh(root) {
    $$("[data-vrefresh]", root || document).forEach((el) => el.addEventListener("click", async () => {
      el.disabled = true;
      try {
        const r = await api("/api/views/" + el.dataset.vrefresh + "/refresh", { method: "POST", body: "{}" });
        toast("已刷新：" + (r.view.status === "success" ? "成功" : "降级"));
        if (S.view === "views") renderViewsPage();
        else paintViews();
      } catch (e) { toast(e.message, "err"); el.disabled = false; }
    }));
  }

  async function paintViews() {
    const host = $("#views-wrap");
    if (!host) return;
    const all = await fetchViews();
    const want = ["task_summary_metrics", "failure_reasons"];
    let picks = want.map((id) => all.find((x) => x.view.view_id === id)).filter(Boolean);
    if (picks.length < 2) picks = picks.concat(all.filter((x) => picks.indexOf(x) < 0)).slice(0, 2);
    host.innerHTML = picks.map((x) => viewCard(x.view, x.snap, true)).join("");
    wireViewRefresh(host);
  }

  async function renderViewsPage() {
    const el = $("#view");
    el.innerHTML = '<div class="views-page"><div class="phead"><span class="pt">全部治理视图</span>' +
      '<span class="psub">只读快照 · 单卡刷新</span></div><div id="all-views"><div class="note">读取中…</div></div></div>';
    const all = await fetchViews();
    const host = $("#all-views");
    if (!host) return;
    host.innerHTML = '<div class="vgrid">' + all.map((x) => viewCard(x.view, x.snap, false)).join("") +
      '<div class="vcard"><div class="phead"><span class="pt">任务分布</span><span class="psub">按注册表分类</span></div>' +
      '<div class="cat-list">' + (S.categories || []).map((c) => {
        const max = Math.max(1, ...(S.categories || []).map((k) => k.count));
        return '<div class="cat-row" data-cat="' + esc(c.key) + '"><div class="cr-name">' + esc(c.name) + "</div>" +
          '<div class="cr-bar"><i style="width:' + Math.max(4, Math.round((c.count / max) * 100)) + '%"></i></div>' +
          '<div class="cr-num">' + c.count + "</div></div>";
      }).join("") + "</div></div></div>";
    wireViewRefresh(host);
    $$("#all-views [data-cat]").forEach((row) => row.addEventListener("click", () => {
      S.agentCat = row.dataset.cat; S.agentQ = ""; S.agentTag = ""; go("agents");
    }));
  }

  function bindOverview() {
    $$("#view [data-go]").forEach((el) => el.addEventListener("click", (e) => { e.stopPropagation(); go(el.dataset.go); }));
    $$("#view [data-job]").forEach((el) => el.addEventListener("click", () => openJob(el.dataset.job)));
    paintViews();
  }

  // ------------------------------------------------------------------ 智能体库
  // 全部标签按出现频次排序，用于顶部分区筛选
  function tagStats() {
    const m = new Map();
    (S.agents || []).forEach((a) => (a.tags || []).forEach((t) => m.set(t, (m.get(t) || 0) + 1)));
    return Array.from(m.entries()).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0], "zh"));
  }

  function renderAgentsView() {
    const el = $("#view");
    const cats = [{ key: "", name: "全部" }].concat(S.categories.map((c) => ({ key: c.key, name: c.name, count: c.count })));
    if (!cats.some((c) => c.key === "custom")) {
      const n = S.agents.filter((a) => a.custom).length;
      cats.push({ key: "custom", name: "自定义", count: n });
    }
    const tags = tagStats().slice(0, 18);
    el.innerHTML =
      '<div class="toolbar">' +
      '<input class="input" id="aq" placeholder="搜名称、能力、标签" style="max-width:260px" value="' + esc(S.agentQ) + '">' +
      '<div class="row" style="gap:6px">' + cats.map((c) =>
        '<span class="chip' + (S.agentCat === c.key ? " on" : "") + '" data-cat="' + esc(c.key) + '">' + esc(c.name) +
        (c.count ? " " + c.count : "") + "</span>").join("") + "</div>" +
      '<span class="spacer"></span>' +
      '<label class="row" style="gap:7px;font-size:12px;color:var(--muted);cursor:pointer">' +
      '<span class="switch' + (S.agentOnlyReady ? " on" : "") + '" id="aonly"></span>仅可调度</label>' +
      '<button class="btn sm" id="arefresh">' + ICON.refresh + "重扫仓库</button>" +
      '<button class="btn sm" id="abatch" title="为选中的缺依赖代理批量创建独立环境">批量建环境（已选 <span id="abatch-n">' +
      (S.agentSelected ? S.agentSelected.size : 0) + "</span>）</button>" +
      '<button class="btn sm primary" id="aadd">' + ICON.plus + "添加代理</button>" +
      "</div>" +
      '<div class="toolbar" style="margin-bottom:12px;gap:6px">' +
      '<span class="mono-sm" style="letter-spacing:.06em">能力</span>' +
      '<button class="mini' + (S.agentTag === "" ? " on" : "") + '" data-tag="">全部</button>' +
      tags.map((t) => '<button class="mini' + (S.agentTag === t[0] ? " on" : "") + '" data-tag="' + esc(t[0]) + '">' +
        esc(t[0]) + " " + t[1] + "</button>").join("") +
      "</div>" +
      '<div id="agrid"></div>';
    $("#aq").value = S.agentQ;
    $("#aq").addEventListener("input", (e) => {
      S.agentQ = e.target.value;
      const gq = $("#global-q"); if (gq) gq.value = S.agentQ;
      paintAgents();
    });
    $("#aonly").addEventListener("click", () => {
      S.agentOnlyReady = !S.agentOnlyReady;
      $("#aonly").classList.toggle("on", S.agentOnlyReady);
      paintAgents();
    });
    $$("#view .chip[data-cat]").forEach((c) => c.addEventListener("click", () => {
      S.agentCat = c.dataset.cat;
      $$("#view .chip[data-cat]").forEach((x) => x.classList.toggle("on", x === c));
      paintAgents();
    }));
    $$("#view .mini[data-tag]").forEach((b) => b.addEventListener("click", () => {
      S.agentTag = b.dataset.tag;
      $$("#view .mini[data-tag]").forEach((x) => x.classList.toggle("on", x === b));
      paintAgents();
    }));
    $("#arefresh").addEventListener("click", async (e) => {
      const btn = e.currentTarget;
      btn.disabled = true; btn.innerHTML = "扫描中…";
      try {
        const r = await api("/api/agents/refresh", { method: "POST" });
        await loadAgents();
        toast("已重扫，共 " + r.count + " 个代理");
        paintAgents();
      } catch (err) { toast(err.message, "err"); }
      btn.disabled = false; btn.innerHTML = ICON.refresh + "重扫仓库";
    });
    $("#aadd").addEventListener("click", () => openCustomForm(null));
    const ab = $("#abatch");
    if (ab) ab.addEventListener("click", () => {
      const ids = Array.from(S.agentSelected || []).filter((id) => S.agents.some((a) => a.id === id));
      if (!ids.length) { toast("先勾选要建环境的代理", "err"); return; }
      openBatchConfirm(ids);
    });
    paintAgents();
  }

  function paintAgents() {
    const q = S.agentQ.toLowerCase().trim();
    const list = S.agents.filter((a) => {
      if (S.agentCat && a.category_key !== S.agentCat) return false;
      if (S.agentOnlyReady && !a.ready) return false;
      if (S.agentTag && (a.tags || []).indexOf(S.agentTag) < 0) return false;
      if (q) {
        const hay = [a.name, a.zh, a.desc, a.rel, a.category, (a.tags || []).join(" ")].join(" ").toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    const box = $("#agrid");
    if (!box) return;
    if (!list.length) {
      box.innerHTML = '<div class="empty">' + ICON.empty + "<span>没有匹配的代理</span></div>";
      return;
    }
    const bn = $("#abatch-n");
    if (bn) bn.textContent = String((S.agentSelected || new Set()).size);
    box.innerHTML = '<div class="ghead"><span class="gt">' + list.length + ' 个智能体</span><span class="gn">' +
      (S.agentTag ? "#" + esc(S.agentTag) : "全部能力") + "</span></div>" +
      '<div class="agent-grid">' + list.map((a) => {
        const ev = a.env || {};
        const envTag = !ev.has_requirements ? ""
          : ev.needs_env ? '<span class="tag warn">缺依赖</span>'
            : ev.mode === "venv" ? '<span class="tag ok">独立环境</span>'
              : ev.mode === "main" ? '<span class="tag ghost">主环境可用</span>' : "";
        const picked = S.agentSelected && S.agentSelected.has(a.id);
        return '<div class="agent-card' + (a.custom && !a.enabled ? " off" : "") + '" data-agent="' + esc(a.id) + '">' +
          '<div class="ac-top"><label class="row" style="gap:6px;min-width:0;cursor:pointer" title="选中后可批量建环境">' +
          '<input type="checkbox" class="ac-pick" data-pick="' + esc(a.id) + '"' + (picked ? " checked" : "") + ">" +
          '<div class="ac-name">' + esc(a.zh || a.name) + "</div></label>" +
          '<span class="row" style="gap:5px;flex:none">' + envTag +
          (a.ready ? '<span class="tag ok">可调度</span>'
            : a.custom && !a.enabled ? '<span class="tag ghost">已禁用</span>'
              : '<span class="tag ghost">待配置</span>') + "</span></div>" +
          (a.custom ? '<div class="ac-tags"><span class="mini">自定义</span>' +
            '<span class="mini">' + esc(KIND_CN[a.kind] || a.kind) + "</span></div>" : "") +
          "</div>";
      }).join("") + "</div>";
    $$("#agrid [data-pick]").forEach((cb) => {
      cb.addEventListener("click", (e) => e.stopPropagation());
      cb.addEventListener("change", () => {
        if (!S.agentSelected) S.agentSelected = new Set();
        if (cb.checked) S.agentSelected.add(cb.dataset.pick); else S.agentSelected.delete(cb.dataset.pick);
        const n = $("#abatch-n"); if (n) n.textContent = String(S.agentSelected.size);
      });
    });
    $$("#agrid [data-agent]").forEach((el) => el.addEventListener("click", (e) => {
      if (e.target && e.target.closest && e.target.closest(".ac-pick")) return;
      openAgent(el.dataset.agent);
    }));
  }

  function openOverrideForm(a) {
    const ov = a.override || {};
    const cats = (S.overview && S.overview.categories) || [];
    const KINDS = ["streamlit", "script", "web", "gradio", "skill", "unknown"];
    const curKind = ov.kind || a.kind;
    const kindKeep = KINDS.indexOf(curKind) < 0; // api / notebook 等不在覆盖白名单时，保留原形态不改
    const kindOpts = (kindKeep ? '<option value="" selected>（保持 ' + (KIND_CN[curKind] || curKind) + " 不变）</option>" : "") +
      KINDS.map((k) => '<option value="' + k + '"' + (curKind === k ? " selected" : "") + ">" + (KIND_CN[k] || k) + "</option>").join("");
    const catOpts = '<option value="">（不改）</option>' + cats.map((c) =>
      '<option value="' + esc(c.name) + '"' + ((ov.category || "") === c.name ? " selected" : "") + ">" + esc(c.name) + "</option>").join("");
    const body =
      '<div class="note" style="margin-bottom:12px">覆盖层只改中台这一侧的登记，不动仓库源码。保存后立即重扫并刷新卡片。</div>' +
      '<div class="field" style="margin-bottom:10px"><label>入口文件（相对代理目录）</label>' +
      '<input class="input mono" id="ov-entry" value="' + esc(ov.entry || a.entry || "") + '" placeholder="agent.py 或 frontend/Home.py"></div>' +
      '<div class="grid-2" style="margin-bottom:10px">' +
      '<div class="field"><label>形态</label><select class="select" id="ov-kind">' + kindOpts + "</select></div>" +
      '<div class="field"><label>分类</label><select class="select" id="ov-cat">' + catOpts + "</select></div></div>" +
      '<div class="field" style="margin-bottom:10px"><label>显示名称</label>' +
      '<input class="input" id="ov-name" value="' + esc(ov.name || "") + '" placeholder="留空用原目录名"></div>' +
      '<div class="grid-2" style="margin-bottom:10px">' +
      '<div class="field"><label>必需凭证（逗号分隔）</label>' +
      '<input class="input mono" id="ov-envre" value="' + esc((ov.env_required || a.env_required || []).join(",")) + '" placeholder="OPENAI_API_KEY"></div>' +
      '<div class="field"><label>可选变量</label>' +
      '<input class="input mono" id="ov-envop" value="' + esc((ov.env_optional || a.env_optional || []).join(",")) + '" placeholder="OPENAI_MODEL"></div></div>' +
      '<div class="field" style="margin-bottom:10px"><label>默认超时（秒，留空不改）</label>' +
      '<input class="input num" id="ov-timeout" type="number" min="30" value="' + esc(ov.timeout || "") + '"></div>' +
      '<div class="field" style="margin-bottom:10px"><label>备注</label>' +
      '<textarea class="textarea" id="ov-note" placeholder="为什么这么改，便于以后回看">' + esc(ov.note || "") + "</textarea></div>" +
      '<div class="note">入口必须是相对路径且文件真实存在；形态只能是 streamlit / script / web / gradio / skill / unknown。不合法会直接返回 400，不会写盘。</div>';
    const foot = (a.override_of ? '<button class="btn ghost sm" id="ov-del">删除覆盖</button>' : "") +
      '<button class="btn primary sm" id="ov-save">' + ICON.check + "保存覆盖</button>";
    showDrawer("编辑覆盖层", a.name, body, foot, "ov-" + a.id);

    const collect = () => {
      const patch = {
        entry: $("#ov-entry").value.trim(),
        kind: $("#ov-kind").value,
        name: $("#ov-name").value.trim(),
        note: $("#ov-note").value.trim(),
        env_required: $("#ov-envre").value.trim(),
        env_optional: $("#ov-envop").value.trim(),
      };
      const cat = $("#ov-cat").value;
      if (cat) patch.category = cat;
      if (!patch.kind) delete patch.kind;
      const t = $("#ov-timeout").value.trim();
      if (t) patch.timeout = parseInt(t, 10);
      return patch;
    };
    $("#ov-save").addEventListener("click", (e) => withBusy(e.currentTarget,
      "override:save:" + a.id, "保存中…", async () => {
      try {
        const id = a.id;
        await api("/api/overrides", { method: "POST", body: JSON.stringify({ patch: { [id]: collect() } }) });
        toast("覆盖已保存，正在重扫");
        await loadAgents();
        await loadOverview(true);
        closeLayer();
        openAgent(id);
      } catch (e) {
        toast(e.message, "err");
      }
    }));
    const del = $("#ov-del");
    if (del) del.addEventListener("click", async () => {
      try {
        await api("/api/overrides", { method: "POST", body: JSON.stringify({ delete: [a.id] }) });
        toast("已删除覆盖");
        await loadAgents();
        closeLayer();
        openAgent(a.id);
      } catch (e) { toast(e.message, "err"); }
    });
  }

  function openAgent(id) {
    const a = S.agents.find((x) => x.id === id);
    if (!a) return;
    const body =
      '<div class="cap"><div class="cap-k">能做什么</div>' +
      '<div class="cap-t">' + esc(a.zh || a.desc) + "</div>" +
      ((a.tags || []).length ? '<div class="ac-tags" style="margin-top:9px">' +
        a.tags.map((t) => '<span class="mini">' + esc(t) + "</span>").join("") + "</div>" : "") +
      '<div class="cap-src">' + (a.ready ? "运行条件齐备，可直接加入调度台。"
        : (a.custom && !a.enabled ? "该自定义代理已禁用，启用后才能加入调度台。"
          : "加入调度台前需先补齐下方标红的条件")) +
      "</div></div>" +
      '<div class="kv">' +
      "<div class=\"k\">分类</div><div class=\"v\">" + esc(a.category) + "</div>" +
      "<div class=\"k\">形态</div><div class=\"v\">" + esc(KIND_CN[a.kind] || a.kind) + (a.modes.length ? " / " + a.modes.join(" / ") : "") + "</div>" +
      "<div class=\"k\">入口</div><div class=\"v\">" + esc(a.entry || "—") + "</div>" +
      "<div class=\"k\">目录</div><div class=\"v\" style=\"font-size:11px\">" + esc(a.path) + "</div>" +
      "<div class=\"k\">凭证</div><div class=\"v\">" + (a.env_keys.length ? esc(a.env_keys.join(", ")) : "无需凭证") + "</div>" +
      (a.custom ? "<div class=\"k\">副作用</div><div class=\"v\">" + esc(a.side_effect || "—") +
        (a.unattended ? " · 可无人值守" : " · 需人工盯着") + "</div>" : "") +
      "<div class=\"k\">依赖</div><div class=\"v\" style=\"font-size:11px\">" + (a.requirements.length ? esc(a.requirements.join(", ")) : "—") + "</div>" +
      "</div>" +
      (a.custom ? '<div class="note" style="margin-top:12px">自定义登记：代码在你自己的目录里，中台只登记路径与凭证键名，不复制、不修改、不自动装依赖。' +
        (a.notes ? "<br>" + esc(a.notes) : "") + "</div>" : "") +
      (a.override_of ? '<div class="note" style="margin-top:12px">人工覆盖：入口/形态由 <span class="mono-sm">data/overrides.json</span> 指定' +
        (a.override_note ? "<br>" + esc(a.override_note) : "") + "</div>" : "") +
      '<div id="agent-runtime"></div>' +
      (a.reasons.length ? '<div class="note err" style="margin-top:12px">' + a.reasons.map(esc).join("<br>") + "</div>" : "") +
      (a.warnings.length ? '<div class="note warn" style="margin-top:10px">' + a.warnings.map(esc).join("<br>") + "</div>" : "") +
      '<div class="divider"></div>' +
      '<div class="ghead"><span class="gt">原项目说明</span><span class="gn">' +
      (a.custom ? "自定义代理备注" : "来源 README") + "</span></div>" +
      '<div class="md" id="agent-readme">读取说明中…</div>';
    const foot = a.custom
      ? '<button class="btn ghost sm" id="d-open-dir">' + ICON.folder + "打开目录</button>" +
        '<button class="btn ghost sm" id="d-preview">预览命令</button>' +
        '<button class="btn ghost sm" id="d-edit">' + ICON.edit + "编辑</button>" +
        '<button class="btn ghost sm" id="d-toggle">' + (a.enabled ? "禁用" : "启用") + "</button>" +
        '<button class="btn ghost sm" id="d-del">删除登记</button>' +
        '<button class="btn primary sm" id="d-to-dispatch" ' + (a.modes.length ? "" : "disabled") + ">" + ICON.play + "加入调度台</button>"
      : '<button class="btn ghost sm" id="d-open-dir">' + ICON.folder + "打开目录</button>" +
        '<button class="btn ghost sm" id="d-override">' + ICON.edit + "编辑覆盖层</button>" +
        '<button class="btn primary sm" id="d-to-dispatch" ' + (a.modes.length ? "" : "disabled") + ">" + ICON.play + "加入调度台</button>";
    showDrawer(a.name, a.rel, body, foot, "agent-" + a.id);
    if (a.custom) {
      $("#d-edit").addEventListener("click", () => openCustomForm(a));
      $("#d-preview").addEventListener("click", () => openCustomPreview(a));
      $("#d-toggle").addEventListener("click", async () => {
        try {
          await api("/api/custom-agents/" + encodeURIComponent(a.id), {
            method: "PATCH", body: JSON.stringify({ enabled: !a.enabled }) });
          await loadAgents();
          closeLayer();
          toast(a.enabled ? "已禁用" : "已启用");
          if (S.view === "agents") renderAgentsView();
        } catch (e) { toast(e.message, "err"); }
      });
      $("#d-del").addEventListener("click", () => openCustomDelete(a));
    } else {
      $("#d-override").addEventListener("click", () => openOverrideForm(a));
    }
    $("#d-open-dir").addEventListener("click", () => api("/api/open", { method: "POST", body: JSON.stringify({ path: a.path }) }).catch((e) => toast(e.message, "err")));
    $("#d-to-dispatch").addEventListener("click", () => {
      addStep(a.id);
      closeLayer();
      go("dispatch");
      toast("已加入调度台第 " + S.draft.steps.length + " 步");
    });
    api("/api/agents/" + encodeURIComponent(a.id)).then((d) => {
      const box = $("#agent-readme");
      const raw = (d.agent.readme || "").trim();
      if (box) box.innerHTML = raw ? mdLite(raw.slice(0, 12000)) : '<div class="md-gap"></div><p>该目录没有 README。</p>';
      paintAgentRuntime(a, d);
    }).catch(() => {
      const box = $("#agent-readme"); if (box) box.textContent = "读取失败";
    });
  }

  // ---------------------------------------------------------------- 自定义代理
  const CUSTOM_KINDS = [["script", "命令行脚本"], ["streamlit", "Streamlit 页面"], ["web", "前端工程"],
    ["gradio", "Gradio 页面"], ["skill", "技能包（只登记，不调度）"]];
  const CUSTOM_SIDE = [["read_only", "只读"], ["local_write", "写本地文件"],
    ["external_api", "调外部接口"], ["destructive", "有破坏性"]];

  function customCollect() {
    const on = (id) => { const el = $(id); return !!(el && el.classList.contains("on")); };
    const data = {
      name: $("#cf-name").value.trim(),
      description_zh: $("#cf-desc").value.trim(),
      tags: $("#cf-tags").value.trim(),
      root_dir: $("#cf-root").value.trim(),
      entry: $("#cf-entry").value.trim(),
      kind: $("#cf-kind").value,
      side_effect: $("#cf-side").value,
      timeout_sec: Number($("#cf-timeout").value || 300),
      unattended: on("#cf-unattended"),
      env_required: $("#cf-envreq").value.trim(),
      env_optional: $("#cf-envopt").value.trim(),
      notes: $("#cf-notes").value.trim(),
      acknowledged: on("#cf-ack"),
      enabled: on("#cf-enabled"),
    };
    return data;
  }

  function paintPreview(pv) {
    const box = $("#cf-pv");
    if (!box) return;
    const rows = [
      ["命令", "<span class=\"mono-sm\">" + esc(pv.command_line || "") + "</span>"],
      ["工作目录", "<span class=\"mono-sm\">" + esc(pv.workdir || "") + "</span>"],
      ["解释器", "<span class=\"mono-sm\">" + esc(pv.python || "") + "</span>"],
      ["形态 / 模式", esc(pv.kind_cn || pv.kind) + " / " + esc(pv.mode || "")],
      ["注入凭证", pv.inject && pv.inject.length ? esc(pv.inject.join(", ")) + "（只注入键名对应的值，不回显）" : "无"],
      ["缺凭证", pv.missing_env && pv.missing_env.length ? esc(pv.missing_env.join(", ")) : "无"],
      ["超时", esc(String(pv.timeout_sec ?? 300)) + " 秒"],
      ["无人值守", pv.unattended ? "是" : "否"],
    ];
    box.innerHTML = '<div class="pv">' +
      rows.map((r) => '<div class="pv-k">' + r[0] + '</div><div class="pv-v">' + r[1] + "</div>").join("") +
      '<div class="pv-k">可执行</div><div class="pv-v">' + (pv.will_run ? "是（保存并启用后可调度）" : "否（先启用并确认）") + "</div></div>" +
      '<div class="note" style="margin-top:8px">' + esc(pv.notice || "") + "</div>";
  }

  function openCustomForm(agent) {
    const a = agent || {};
    const isNew = !a.id;
    const kindOpts = CUSTOM_KINDS.map((k) =>
      '<option value="' + k[0] + '"' + ((a.kind || "script") === k[0] ? " selected" : "") + ">" + k[1] + "</option>").join("");
    const sideOpts = CUSTOM_SIDE.map((k) =>
      '<option value="' + k[0] + '"' + ((a.side_effect || "local_write") === k[0] ? " selected" : "") + ">" + k[1] + "</option>").join("");
    const body =
      '<div class="note" style="margin-bottom:12px">中台只登记路径与凭证键名：代码仍在你的目录里，不复制、不修改、不自动装依赖、不自动执行。' +
      "目录只能是代理仓库根或其子目录，或 <span class=\"mono-sm\">data/custom_agents/</span> 下的目录。</div>" +
      '<div class="grid-2" style="margin-bottom:10px">' +
      '<div class="field"><label>名称</label><input class="input" id="cf-name" value="' + esc(a.name || "") + '" placeholder="我的回执脚本"></div>' +
      '<div class="field"><label>标签（逗号分隔）</label><input class="input" id="cf-tags" value="' +
      esc((a.tags || []).join(",")) + '" placeholder="示例,本地"></div></div>' +
      '<div class="field" style="margin-bottom:10px"><label>中文描述（一句话说清能做什么）</label>' +
      '<input class="input" id="cf-desc" value="' + esc(a.description_zh || "") + '"></div>' +
      '<div class="field" style="margin-bottom:10px"><label>目录（绝对路径）</label>' +
      '<input class="input mono" id="cf-root" value="' + esc(a.root_dir || "") + '" placeholder="~/awesome-llm-apps/my_agent"></div>' +
      '<div class="field" style="margin-bottom:10px"><label>入口（相对目录，禁绝对路径与 ..）</label>' +
      '<input class="input mono" id="cf-entry" value="' + esc(a.entry || "") + '" placeholder="app.py 或 sub/main.py"></div>' +
      '<div class="grid-2" style="margin-bottom:10px">' +
      '<div class="field"><label>形态</label><select class="select" id="cf-kind">' + kindOpts + "</select></div>" +
      '<div class="field"><label>副作用</label><select class="select" id="cf-side">' + sideOpts + "</select></div></div>" +
      '<div class="grid-2" style="margin-bottom:10px">' +
      '<div class="field"><label>必需凭证键名</label><input class="input mono" id="cf-envreq" value="' +
      esc((a.env_required || []).join(",")) + '" placeholder="OPENAI_API_KEY（只填键名）"></div>' +
      '<div class="field"><label>可选变量键名</label><input class="input mono" id="cf-envopt" value="' +
      esc((a.env_optional || []).join(",")) + '" placeholder="OPENAI_MODEL"></div></div>' +
      '<div class="grid-2" style="margin-bottom:10px">' +
      '<div class="field"><label>超时（秒，10–7200）</label><input class="input num" id="cf-timeout" type="number" min="10" max="7200" value="' +
      esc(a.timeout_sec ?? 300) + '"></div>' +
      '<div class="field"><label>是否可无人值守</label><div class="row" style="gap:8px;align-items:center;height:34px">' +
      '<span class="switch' + (a.unattended ? " on" : "") + '" id="cf-unattended"></span>' +
      '<span class="mono-sm" style="color:var(--muted)">允许不进人也能跑完</span></div></div></div>' +
      '<div class="field" style="margin-bottom:10px"><label>备注</label>' +
      '<textarea class="textarea" id="cf-notes" placeholder="这脚本做什么、什么时候用、注意什么">' + esc(a.notes || "") + "</textarea></div>" +
      '<div class="pv-actions"><button class="btn sm" id="cf-preview">预览将执行什么</button>' +
      '<span class="mono-sm" style="color:var(--muted)">保存前先看一眼命令与目录</span></div>' +
      '<div id="cf-pv"></div>' +
      '<div class="trust">' +
      '<label class="row" style="gap:8px;align-items:flex-start;cursor:pointer">' +
      '<span class="switch' + (a.acknowledged ? " on" : "") + '" id="cf-ack"></span>' +
      '<span>我确认这段代码是我自己的或我信任的，允许中台按上面登记的路径执行它</span></label>' +
      '<label class="row" style="gap:8px;align-items:flex-start;cursor:pointer;margin-top:10px">' +
      '<span class="switch' + (a.enabled ? " on" : "") + '" id="cf-enabled"></span>' +
      '<span>启用并允许加入调度（未勾选信任确认时不能启用）</span></label></div>';
    const foot = '<button class="btn ghost sm" id="cf-cancel">取消</button>' +
      '<button class="btn primary sm" id="cf-save">' + ICON.check + (isNew ? "登记代理" : "保存修改") + "</button>";
    showDrawer(isNew ? "添加自定义代理" : "编辑自定义代理", isNew ? "登记本地代码" : a.name, body, foot, "cf");
    ["cf-ack", "cf-enabled", "cf-unattended"].forEach((id) => {
      const el = $("#" + id);
      if (el) el.addEventListener("click", () => el.classList.toggle("on"));
    });
    $("#cf-cancel").addEventListener("click", closeLayer);
    $("#cf-preview").addEventListener("click", async () => {
      try {
        const r = await api("/api/custom-agents/preview", { method: "POST", body: JSON.stringify(customCollect()) });
        paintPreview(r.preview);
      } catch (e) { toast(e.message, "err"); }
    });
    $("#cf-save").addEventListener("click", (e) => withBusy(e.currentTarget,
      "agent:save:" + (isNew ? "new" : a.id), "保存中…", async () => {
      const data = customCollect();
      if (data.enabled && !data.acknowledged) { toast("先勾选信任确认才能启用", "err"); return; }
      try {
        const url = isNew ? "/api/custom-agents" : "/api/custom-agents/" + encodeURIComponent(a.id);
        const r = await api(url, { method: isNew ? "POST" : "PATCH", body: JSON.stringify(data) });
        await loadAgents();
        closeLayer();
        toast("已保存：" + r.agent.name);
        if (S.view === "agents") renderAgentsView();
      } catch (e) { toast(e.message, "err"); }
    }));
  }

  function openCustomPreview(a) {
    api("/api/custom-agents/" + encodeURIComponent(a.id) + "/preview", { method: "POST", body: "{}" })
      .then((r) => {
        const pv = r.preview;
        const body = '<div class="pv">' +
          [["命令", "<span class=\"mono-sm\">" + esc(pv.command_line) + "</span>"],
           ["工作目录", "<span class=\"mono-sm\">" + esc(pv.workdir) + "</span>"],
           ["解释器", "<span class=\"mono-sm\">" + esc(pv.python) + "</span>"],
           ["注入凭证", pv.inject.length ? esc(pv.inject.join(", ")) : "无"],
           ["缺凭证", pv.missing_env.length ? esc(pv.missing_env.join(", ")) : "无"],
           ["超时", esc(String(pv.timeout_sec ?? 300)) + " 秒"]]
            .map((r2) => '<div class="pv-k">' + r2[0] + '</div><div class="pv-v">' + r2[1] + "</div>").join("") +
          "</div>" + '<div class="note" style="margin-top:10px">' + esc(pv.notice) + "</div>";
        showDrawer("将执行什么", a.name, body,
          '<button class="btn sm" id="pv-close">关闭</button>', "pv-" + a.id);
        $("#pv-close").addEventListener("click", closeLayer);
      })
      .catch((e) => toast(e.message, "err"));
  }

  function openCustomDelete(a) {
    const body = '<div class="cap"><div class="cap-k">只删除中台这条登记</div>' +
      '<div class="cap-t">本地目录 <span class="mono-sm">' + esc(a.path) + "</span> 不会被删除，" +
      "历史任务、日志与产物也不会被删除。删掉之后重新登记即可恢复。</div></div>";
    showDrawer("删除登记", a.name, body,
      '<button class="btn ghost sm" id="cd-cancel">取消</button>' +
      '<button class="btn danger sm" id="cd-ok">确认删除登记</button>', "cd-" + a.id);
    $("#cd-cancel").addEventListener("click", closeLayer);
    $("#cd-ok").addEventListener("click", async () => {
      try {
        await api("/api/custom-agents/" + encodeURIComponent(a.id), { method: "DELETE" });
        await loadAgents();
        closeLayer();
        toast("已删除登记，目录与历史任务保留");
        if (S.view === "agents") renderAgentsView();
      } catch (e) { toast(e.message, "err"); }
    });
  }

  function paintAgentRuntime(a, d) {
    const box = $("#agent-runtime");
    if (!box || S.drawer !== "agent-" + a.id) return;
    const env = (d && ((d.agent && d.agent.env) || d.env)) || a.env || {};
    const active = env.active_task || null;
    const last = env.last_task || null;
    const t = active || last;
    const mode = env.mode || "unknown";
    const ST = { success: "已就绪", failed: "失败", stopped: "已停止", interrupted: "已中断",
      queued: "排队", preparing_venv: "创建环境", installing: "安装依赖", verifying: "校验依赖" };
    if (!env.has_requirements && !env.has_venv && !t) { box.innerHTML = ""; return; }
    const total = t ? Number(t.progress_total || 0) : 0;
    const cur = t ? Number(t.progress_current || 0) : 0;
    const deps = env.requirements || a.requirements || [];
    box.innerHTML = '<div class="note" style="margin-top:12px">' +
      "<b>运行环境</b>｜" + esc(ENV_MODE_CN[mode] || mode) +
      (env.venv_error ? "<br>原因：" + esc(env.venv_error) : "") +
      (env.venv_python ? '<br><span class="mono-sm">' + esc(env.venv_python) + "</span>" : "") +
      (deps.length ? "<br>依赖（" + deps.length + " 项）：" + esc(deps.slice(0, 12).join("、")) + (deps.length > 12 ? " …" : "") : "<br>无依赖清单") +
      (t ? "<br>最近任务：#" + esc(t.id) + " · " + esc(ST[t.status] || t.status) +
        (total ? " · " + cur + "/" + total : "") +
        (t.error_message ? "<br>错误：" + esc((t.error_type ? t.error_type + "：" : "") + t.error_message) : "") : "") +
      '<div class="row" style="margin-top:9px;gap:8px">' +
      '<button class="btn sm" id="d-env"' + (active ? " disabled" : "") + ">" +
      (active ? "安装中…" : (mode === "venv" ? "重建独立环境" : (last && last.status === "failed" ? "重试建环境" : "建独立环境并装依赖"))) +
      "</button>" +
      (t ? '<button class="btn ghost sm" id="d-envlog">查看环境日志</button>' : "") +
      "</div></div>";
    const btn = $("#d-env");
    if (btn) btn.addEventListener("click", (e) => withBusy(btn, "agent:env:" + a.id, "提交中…", async () => {
      try {
        const r = await api("/api/agents/" + encodeURIComponent(a.id) + "/env", { method: "POST", body: "{}" });
        toast(r.task && r.task.reused ? "已有环境任务在运行，已复用" : "已创建环境任务 #" + String((r.task || {}).id || "").slice(0, 8));
        pollAgentEnv(a, 0);
      } catch (err) { toast(err.message, "err"); }
    }));
    const lb = $("#d-envlog");
    if (lb && t) lb.addEventListener("click", () => openEnvLog(t.id));
    if (active) pollAgentEnv(a, 0);
  }

  function pollAgentEnv(a, n) {
    const kid = "agent:envpoll:" + a.id;
    if (inFlight.has(kid)) return;
    inFlight.add(kid);
    setTimeout(async () => {
      inFlight.delete(kid);
      if (S.drawer !== "agent-" + a.id) return;
      try {
        const r = await api("/api/agents/" + encodeURIComponent(a.id) + "/env");
        paintAgentRuntime(a, { env: r.env });
        if (r.env && r.env.active_task && n < 600) pollAgentEnv(a, n + 1);
        else if (!r.env || !r.env.active_task) { await loadAgents(); }
      } catch (e) { /* 弹层关闭或网络抖动，忽略 */ }
    }, 2000);
  }

  // ------------------------------------------------------------------ 调度台
  function addStep(agentId, prompt) {
    const a = S.agents.find((x) => x.id === agentId);
    if (!a || !a.modes.length) { toast("该代理不可执行", "err"); return; }
    S.draft.steps.push({ agent_id: a.id, name: a.name, mode: a.modes[0], modes: a.modes, prompt: prompt || "" });
  }

  function renderDispatch() {
    const ready = S.agents.filter((a) => a.modes.length);
    const groups = {};
    ready.forEach((a) => { (groups[a.category] = groups[a.category] || []).push(a); });
    const options = Object.keys(groups).map((c) =>
      '<optgroup label="' + esc(c) + '">' + groups[c].map((a) =>
        '<option value="' + esc(a.id) + '">' + esc(a.name) + "</option>").join("") + "</optgroup>").join("");

    // 行式步骤列表：面板里不再套卡片
    const steps = S.draft.steps.map((st, i) =>
      '<div class="plan-step">' +
      '<span class="ps-idx">' + (i + 1) + "</span>" +
      '<div class="ps-main"><span class="ws-agent">' + esc(st.name) + "</span>" +
      (st.modes.length > 1
        ? '<select class="select" style="width:96px;height:26px" data-step-mode="' + i + '">' +
          st.modes.map((m) => '<option value="' + m + '"' + (m === st.mode ? " selected" : "") + ">" + m + "</option>").join("") + "</select>"
        : '<span class="mono-sm" style="color:var(--muted)">' + esc(st.mode) + "</span>") +
      '<span class="spacer"></span>' +
      '<button class="icon-btn" data-step-del="' + i + '" title="移除">' + ICON.x + "</button></div></div>").join("");

    const allKeys = Array.from(new Set(S.agents.flatMap((a) => a.env_required || [])));
    const provided = S.settings.api_keys || {};
    const missing = allKeys.filter((k) => !provided[k]);

    const templates = (S.templates || []).map((t) =>
      '<span class="chip" data-tpl="' + esc(t.title) + '">' + esc(t.title) + "</span>").join("");

    return '<div class="grid-main">' +
      '<div class="panel">' +
      '<div class="phead"><span class="pt">任务</span><span class="psub">单代理或多代理接力</span></div>' +
      '<div class="field" style="margin-bottom:12px"><label>任务名（可选）</label>' +
      '<input class="input" id="d-name" placeholder="留空自动命名：代理名 · 时间" value="' + esc(S.draft.name) + '">' +
      '<div class="note" style="background:none;padding:6px 0 0;color:var(--muted)">可留空，建完也能在任务页或左侧右键改名。</div></div>' +
      '<div class="field" style="margin-bottom:12px"><label>执行步骤</label>' +
      '<div class="steps" id="d-steps">' + (steps || '<div class="ps-empty">还没有步骤，从下方选择代理加入。</div>') + "</div>" +
      '<div class="row" style="margin-top:9px">' +
      '<select class="select" id="d-pick" style="flex:1;min-width:180px">' + options + "</select>" +
      '<button class="btn sm" id="d-add">' + ICON.plus + "加入一步</button></div>" +
      '<div class="note" id="d-pick-hint" style="margin-top:8px"></div></div>' +
      '<div class="field"><label>提示词</label>' +
      '<textarea class="textarea" id="d-prompt" placeholder="写清目标、约束、输出格式。链式任务里可用 {{prev}} 引用上一步输出。">' + esc(S.draft.prompt) + "</textarea>" +
      '<div class="row" style="margin-top:8px;gap:6px">' + templates + "</div></div>" +
      "</div>" +
      '<div>' +
      '<div class="panel"><div class="phead"><span class="pt">参数</span></div>' +
      '<div class="grid-2">' +
      '<div class="field"><label>超时（秒）</label><input class="input num" id="d-timeout" type="number" min="30" value="' + S.draft.timeout + '"></div>' +
      '<div class="field" style="margin-bottom:12px"><label>优先级</label><select class="select" id="d-priority">' +
      [[1, "1 最高"], [3, "3 较高"], [5, "5 普通"], [7, "7 较低"], [9, "9 最低"]].map(([p, n]) =>
        '<option value="' + p + '"' + (p === S.draft.priority ? " selected" : "") + ">" + n + "</option>").join("") +
      "</select></div></div>" +
      '<div class="note" style="margin-top:12px">服务型代理（streamlit / 前端工程）启动后常驻，任务保持运行中，可在任务详情里打开地址或停止。</div>' +
      '<button class="btn primary" id="d-submit" style="width:100%;margin-top:12px;padding:10px">' + ICON.play + "下发任务</button>" +
      "</div>" +
      '<div class="panel" style="margin-top:12px"><div class="phead"><span class="pt">工作流模板</span>' +
      '<span class="psub">从场景模板开始，选好后生成计划或任务</span></div>' +
      '<div class="row"><button class="btn sm" id="d-wf">' + ICON.compose + "从模板新建</button>" +
      '<span class="note" style="background:none;padding:0;color:var(--muted)">共 ' + (S.workflows || []).length + " 个模板</span></div></div>" +
      '<div class="panel" style="margin-top:12px"><div class="phead"><span class="pt">环境预检</span>' +
      '<span class="psub">下发前先看依赖是否就绪</span></div>' +
      envPrecheckHtml(S.draft.steps.map((x) => x.agent_id)) + "</div>" +
      '<div class="panel" style="margin-top:12px"><div class="sum">' +
      "<span>凭证 <b>" + (allKeys.length - missing.length) + "</b>/" + allKeys.length + " 已配置</span>" +
      '<span class="sep"></span>' +
      "<span>streamlit <b>" + ((S.overview && S.overview.env && S.overview.env.streamlit) ? "就绪" : "缺失") + "</b></span>" +
      '<span class="spacer"></span>' +
      (missing.length ? '<button class="link-btn" data-go="credentials">去配置</button>' : "") +
      ((S.overview && S.overview.env && !S.overview.env.streamlit)
        ? '<button class="link-btn" data-install="streamlit">一键安装</button>' : "") +
      "</div></div>" +
      "</div></div>";
  }

  function bindDispatch() {
    const d = S.draft;
    const paintHint = () => {
      const pick = $("#d-pick"), hint = $("#d-pick-hint");
      if (!pick || !hint) return;
      const a = S.agents.find((x) => x.id === pick.value);
      hint.textContent = a ? (a.zh || "") : "";
    };
    if ($("#d-pick")) { paintHint(); $("#d-pick").addEventListener("change", paintHint); }
    $("#d-name").addEventListener("input", (e) => { d.name = e.target.value; });
    $("#d-prompt").addEventListener("input", (e) => { d.prompt = e.target.value; });
    $("#d-timeout").addEventListener("input", (e) => { d.timeout = parseInt(e.target.value || "900", 10); });
    $("#d-priority").addEventListener("change", (e) => { d.priority = parseInt(e.target.value, 10); });
    $("#d-add").addEventListener("click", () => {
      const id = $("#d-pick").value;
      if (d.steps.length >= 6) { toast("一条链最多 6 步", "err"); return; }
      addStep(id);
      rerenderDispatch();
    });
    $$("#view [data-step-del]").forEach((el) => el.addEventListener("click", () => {
      d.steps.splice(parseInt(el.dataset.stepDel, 10), 1);
      rerenderDispatch();
    }));
    $$("#view [data-step-mode]").forEach((el) => el.addEventListener("change", () => {
      d.steps[parseInt(el.dataset.stepMode, 10)].mode = el.value;
      rerenderDispatch();
    }));
    $$("#view [data-tpl]").forEach((el) => el.addEventListener("click", () => {
      const t = (S.templates || []).find((x) => x.title === el.dataset.tpl);
      if (!t) return;
      const ta = $("#d-prompt");
      ta.value = (ta.value ? ta.value + "\n\n" : "") + t.body;
      d.prompt = ta.value;
      toast("已插入模板");
    }));
    $$("#view [data-go]").forEach((el) => el.addEventListener("click", () => go(el.dataset.go)));
    $$("#view [data-install]").forEach((el) => el.addEventListener("click", () => installEnv(el.dataset.install)));
    $("#d-submit").addEventListener("click", (e) => withBusy(e.currentTarget, "dispatch:create", "下发中…", submitDraft));
    const wfBtn = $("#d-wf");
    if (wfBtn) wfBtn.addEventListener("click", () => openWorkflowDrawer());
  }

  function rerenderDispatch() {
    const el = $("#view");
    const top = el.scrollTop;
    el.innerHTML = renderDispatch();
    bindDispatch();
    el.scrollTop = top;
  }

  async function submitDraft() {
    const d = S.draft;
    if (!d.steps.length) { toast("先加至少一个执行步骤", "err"); return; }
    try {
      const job = await api("/api/jobs", {
        method: "POST",
        body: JSON.stringify(Object.assign(
          d.name.trim() ? { name: d.name.trim() } : {},
          {
            prompt: d.prompt, timeout: d.timeout, priority: d.priority,
            steps: d.steps.map((s) => ({ agent_id: s.agent_id, mode: s.mode, prompt: "" }))
          }))
      });
      toast(job.job.status === "preparing" ? "已下发，正在准备环境：" + job.job.name : "已下发：" + job.job.name);
      S.draft = { name: "", prompt: "", timeout: d.timeout, priority: d.priority, steps: [] };
      await loadSideTasks();
      go("tasks/" + job.job.id);
    } catch (e) {
      toast(e.message, "err");
    }
  }

  // ------------------------------------------------------------------ 任务
  // 验收噪音：优先 is_test 标记；名称兜底只覆盖未标记的历史测试任务，真实 [模板] 任务不误伤
  const NOISE_RE = /^P71自动准备|^P7-3 未定义变量|^运行链路自检$|^链路自检$|^改版后链路自检$|^P6-8 链路自检$|^P6-2 冒烟任务|^P6-3 冒烟|^P6-4 截图|^P6 重命名任务|cron验收|^\[视图\]|压测/;
  const isNoiseJob = (job) => {
    const j = (job && typeof job === "object") ? job : { name: job };
    if (Number(j.is_test) === 1 || j.is_test === true) return true;
    const name = String(j.name || "");
    if (/^\[模板\]/.test(name)) return false;
    return NOISE_RE.test(name);
  };

  function switchHtml(id, on, label, title) {
    return '<label class="switch-row" title="' + esc(title || "关闭=隐藏 / 开启=显示") + '">' +
      '<span class="switch sw' + (on ? " on" : "") + '" id="' + esc(id) + '" role="switch" aria-checked="' + (on ? "true" : "false") + '"></span>' +
      '<span class="switch-text">' + esc(label) + '</span></label>';
  }

  async function renderJobsView() {
    const el = $("#view");
    const ovEnvT = (S.overview && S.overview.env_tasks) || {};
    el.innerHTML = '<div class="toolbar jobs-toolbar"><div class="seg" id="jfilter" role="group" aria-label="任务状态筛选">' +
      [["", "全部"], ["running", "运行中"], ["queued", "排队"], ["waiting_approval", "待审批"], ["success", "成功"], ["failed", "失败"]].map(([k, n]) =>
        '<button type="button" class="seg-btn' + (S.jobsFilter === k ? " on" : "") + '" data-jf="' + k + '" aria-pressed="' + (S.jobsFilter === k ? "true" : "false") + '">' + n + "</button>").join("") +
      '</div><span class="spacer"></span>' +
      switchHtml("j-noise", !S.hideNoise, "显示测试/验收", "关闭时隐藏验收类测试任务（is_test=1 与历史噪音）；开启=显示") +
      '<span class="switch-hint" id="j-noise-state">' + (S.hideNoise ? "关闭：已隐藏" : "开启：显示中") + "</span>" +
      switchHtml("j-arch", S.jobsShowArchived, "显示归档", "关闭=隐藏归档任务；开启=显示归档") +
      '<span class="switch-hint" id="j-arch-state">' + (S.jobsShowArchived ? "开启：显示中" : "关闭：已隐藏") + "</span>" +
      '<button class="btn sm" id="j-env">环境任务' +
      (ovEnvT.active ? "（" + ovEnvT.active + "）" : "") + "</button>" +
      '<button class="btn sm" id="j-report">' + ICON.doc + "汇总与导出</button>" +
      '<button class="btn sm" id="j-art">产物中心</button>' +
      '<button class="btn sm" data-go="dispatch">' + ICON.plus + "新建任务</button></div>" +
      '<div id="jtable"><div class="empty">加载中…</div></div>';
    $$("#view [data-jf]").forEach((c) => c.addEventListener("click", () => {
      S.jobsFilter = c.dataset.jf;
      syncJobsToolbar();
      loadJobs(true);
    }));
    $$("#view [data-go]").forEach((c) => c.addEventListener("click", () => go(c.dataset.go)));
    $("#j-noise").addEventListener("click", () => {
      S.hideNoise = !S.hideNoise;
      localStorage.setItem("hub.hideNoise", S.hideNoise ? "1" : "0");
      syncJobsToolbar();
      loadJobs(true);
    });
    $("#j-arch").addEventListener("click", () => {
      S.jobsShowArchived = !S.jobsShowArchived;
      syncJobsToolbar();
      loadJobs(true);
    });
    const repBtn = $("#j-report");
    if (repBtn) repBtn.addEventListener("click", () => openReports());
    const artBtn = $("#j-art");
    if (artBtn) artBtn.addEventListener("click", () => openArtifacts());
    const envBtn = $("#j-env");
    if (envBtn) envBtn.addEventListener("click", () => openEnvTasks());
    await loadJobs(true);
    startPoll(async () => {
      if (S.view !== "jobs") return;
      await loadJobs(false);
    }, 5000);
  }

  function syncJobsToolbar() {
    $$("#view [data-jf]").forEach((c) => {
      const on = c.dataset.jf === S.jobsFilter;
      c.classList.toggle("on", on);
      c.setAttribute("aria-pressed", on ? "true" : "false");
    });
    const n = $("#j-noise");
    if (n) { n.classList.toggle("on", !S.hideNoise); n.setAttribute("aria-checked", !S.hideNoise ? "true" : "false"); }
    const ns = $("#j-noise-state");
    if (ns) ns.textContent = S.hideNoise ? "关闭：已隐藏" : "开启：显示中";
    const a = $("#j-arch");
    if (a) { a.classList.toggle("on", S.jobsShowArchived); a.setAttribute("aria-checked", S.jobsShowArchived ? "true" : "false"); }
    const as = $("#j-arch-state");
    if (as) as.textContent = S.jobsShowArchived ? "开启：显示中" : "关闭：已隐藏";
  }

  async function loadJobs(showLoading) {
    const q = ["limit=80"];
    if (S.jobsFilter) q.push("status=" + S.jobsFilter);
    q.push("archived=" + (S.jobsShowArchived ? "include" : "exclude"));
    if (S.hideNoise) q.push("exclude_test=1");
    const seq = ++S.jobsReqSeq;
    const box0 = $("#jtable");
    if (!box0) return;
    const keepTop = box0.scrollTop;
    const keepWin = window.scrollY;
    if (showLoading) box0.classList.add("is-loading");
    try {
      const data = await api("/api/jobs?" + q.join("&"));
      if (seq !== S.jobsReqSeq) return;
      S.jobs = data.jobs || [];
      const box = $("#jtable");
      if (!box) return;
      const rows = S.hideNoise ? S.jobs.filter((r) => !isNoiseJob(r)) : S.jobs;
      if (!rows.length) {
        box.innerHTML = '<div class="empty">' + ICON.empty + "<span>没有任务记录" +
          (S.hideNoise ? "（已隐藏测试/验收任务）" : "") + "</span></div>";
      } else {
        box.innerHTML = (S.hideNoise ? '<div class="sum" style="margin-bottom:8px"><span>已隐藏测试/验收任务 <b>is_test=1</b> 与历史噪音（当前显示 ' + rows.length + ' 条，打开「显示测试/验收」可查看）</span>' +
          '<button class="link-btn" id="j-show-noise" style="margin-left:8px">显示测试/验收</button></div>' : "") +
          '<div class="table-wrap"><table class="data"><thead><tr><th>任务</th><th>代理链</th><th>状态</th><th>创建</th><th>耗时</th><th></th></tr></thead><tbody>' +
          rows.map((r) => "<tr data-job=\"" + esc(r.id) + "\"><td>" + esc(r.name) +
            (r.pinned ? ' <span class="tag ghost">保留</span>' : "") +
            (r.archived_at ? ' <span class="tag ghost">归档</span>' : "") +
            "</td><td class=\"num\">" + esc(r.agents || "—") +
            "</td><td>" + statusBadge(r.status) + "</td><td class=\"num\">" + fmtTime(r.created_at) +
            "</td><td class=\"num\">" + fmtDur((r.ended_at || Date.now() / 1000) - (r.created_at || 0)) +
            '</td><td style="white-space:nowrap"><button class="icon-btn" data-jmenu="' + esc(r.id) + '" title="任务操作">…</button></td></tr>').join("") +
          "</tbody></table></div>";
      }
      $$("#jtable [data-job]").forEach((el) => el.addEventListener("click", (e) => {
        if (e.target.dataset.jmenu) return;
        openJob(el.dataset.job);
      }));
      $$("#jtable [data-jmenu]").forEach((el) => el.addEventListener("click", (e) => {
        e.stopPropagation();
        openJobMenu(el.dataset.jmenu);
      }));
      const sn = $("#j-show-noise");
      if (sn) sn.addEventListener("click", () => {
        S.hideNoise = false;
        localStorage.setItem("hub.hideNoise", "0");
        syncJobsToolbar();
        loadJobs(true);
      });
      box.scrollTop = keepTop;
      window.scrollTo(window.scrollX, keepWin);
    } catch (e) {
      if (seq === S.jobsReqSeq) toast("任务列表刷新失败：" + e.message, "err");
    } finally {
      if (seq === S.jobsReqSeq) box0.classList.remove("is-loading");
    }
  }

  async function openReports() {
    let s, md, tasks;
    try {
      s = (await api("/api/reports/summary")).summary;
      md = (await api("/api/reports/tasks/export?format=md&limit=200")).markdown;
      tasks = (await api("/api/reports/tasks?limit=200")).tasks || [];
    } catch (e) { toast(e.message, "err"); return; }
    const bar = (label, n, total, cls) =>
      '<div class="row" style="gap:8px;align-items:center;margin-bottom:6px">' +
      '<span class="mono-sm" style="width:110px;flex:none">' + esc(label) + "</span>" +
      '<span style="flex:1;height:6px;border-radius:3px;background:var(--surface2);overflow:hidden">' +
      '<span style="display:block;height:100%;width:' + Math.min(100, total ? (n / total) * 100 : 0) + '%;background:' + (cls || "var(--accent)") + '"></span></span>' +
      '<span class="num mono-sm" style="width:52px;text-align:right">' + n + "</span></div>";
    const types = (s.by_error_type || []).slice(0, 5);
    const ags = (s.by_agent || []).slice(0, 5);
    const withArt = tasks.filter((t) => (t.artifacts || []).length).length;
    const body =
      '<div class="kpi" style="grid-template-columns:repeat(4,1fr);margin-bottom:12px">' +
      '<div><div class="k-label">任务总数</div><div class="k-value">' + s.total + "</div></div>" +
      '<div><div class="k-label">成功</div><div class="k-value">' + s.success + "</div><div class=\"k-sub\">成功率 " + s.success_rate + "%</div></div>" +
      '<div><div class="k-label">失败</div><div class="k-value">' + s.failed + "</div><div class=\"k-sub\">超时 " + s.timeout + "</div></div>" +
      '<div><div class="k-label">有产物</div><div class="k-value">' + withArt + '</div><div class="k-sub">可点开查看</div></div>' +
      "</div>" +
      '<div class="grid-2">' +
      '<div class="panel" style="padding:12px"><div class="phead"><span class="pt">失败原因分布</span></div>' +
      (types.length ? types.map((t) => '<div class="row" style="justify-content:space-between;padding:5px 0;border-bottom:.5px solid var(--line)">' +
        '<span class="mono-sm">' + esc(t.error_type) + '</span><span class="num">' + t.c + "</span></div>").join("")
        : '<div class="note">没有失败记录</div>') + "</div>" +
      '<div class="panel" style="padding:12px"><div class="phead"><span class="pt">按代理</span></div>' +
      (ags.length ? ags.map((a) => '<div class="row" style="justify-content:space-between;padding:5px 0;border-bottom:.5px solid var(--line)">' +
        '<span style="font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">' + esc(a.agent_name || a.agent_id) + "</span>" +
        '<span class="num mono-sm">' + a.ok + "/" + a.c + "</span></div>").join("")
        : '<div class="note">还没有执行记录</div>') + "</div>" +
      "</div>" +
      '<div class="ghead" style="margin-top:14px"><span class="gt">报告预览</span><span class="gn">Markdown · 前 1600 字</span></div>' +
      '<pre class="log" style="max-height:260px;overflow:auto;white-space:pre-wrap">' + esc(md.slice(0, 1600)) + "</pre>";
    const foot = '<button class="btn ghost sm" id="r-copy">' + ICON.copy + "复制 Markdown</button>" +
      '<button class="btn primary sm" id="r-dl">' + ICON.doc + "下载报告</button>";
    showDrawer("任务汇总", "全量 " + s.total + " 条 · 成功率 " + s.success_rate + "%", body, foot, "reports");
    $("#r-copy").addEventListener("click", () => {
      navigator.clipboard.writeText(md).then(() => toast("已复制")).catch(() => toast("复制失败", "err"));
    });
    $("#r-dl").addEventListener("click", () => {
      window.open("/api/reports/tasks/export?format=md&limit=200&download=1", "_blank");
    });
  }

  async function openJob(id) {
    let data;
    try { data = await api("/api/jobs/" + id); } catch (e) { toast(e.message, "err"); return; }
    const job = data.job;
    const body =
      '<div class="row" style="margin-bottom:10px">' + statusBadge(job.status) +
      '<span class="mono-sm">' + esc(job.id) + "</span>" +
      '<span class="spacer"></span><span class="mono-sm">耗时 ' + fmtDur((job.ended_at || Date.now() / 1000) - (job.started_at || job.created_at)) + "</span></div>" +
      (job.error ? '<div class="note err" style="margin-bottom:10px">' + esc(job.error) + "</div>" : "") +
      (job.prompt ? '<div class="note" style="margin-bottom:10px"><span style="color:var(--muted)">提示词</span>' +
        '<div class="md" style="margin-top:4px;max-height:84px;overflow:auto">' + esc(job.prompt) + "</div></div>" : "") +
      '<div class="log-tabs" id="log-tabs">' + job.steps.map((s, i) =>
        '<span class="chip' + (i === 0 ? " on" : "") + '" data-step="' + i + '">' + (i + 1) + ". " + esc(s.agent_name) + "</span>").join("") +
      "</div>" +
      '<div id="step-meta" class="kv" style="margin-bottom:10px"></div>' +
      '<div class="log logbox" id="logbox">加载日志…</div>';
    const canStop = job.status === "running" || job.status === "queued";
    const foot = '<button class="btn sm" id="j-open-ws">打开工作区</button>' +
      '<button class="btn ghost sm" id="j-task-md">查看任务文件</button>' +
      '<button class="btn sm" id="j-retry">' + ICON.refresh + "重跑</button>" +
      (canStop ? '<button class="btn danger sm" id="j-cancel">停止</button>' : "");
    showDrawer(job.name, fmtTime(job.created_at) + " 创建", body, foot, "job-" + id);
    $("#j-open-ws").addEventListener("click", () => { closeLayer(); go("tasks/" + id); });

    let current = 0, offset = 0, follow = true;
    // 每步交接的上一步产物路径（来自 step.handoff 事件）
    const handoff = {};
    (job.events || []).forEach((e) => {
      if (e.kind !== "step.handoff") return;
      const m = /step-(\d+)\.md/.exec(e.message || "");
      const p = (e.message || "").split("：").pop();
      if (m) handoff[String(parseInt(m[1], 10) - 1)] = p;
    });
    const stepBox = () => job.steps[current] || {};
    function paintMeta() {
      const s = stepBox();
      const meta = $("#step-meta");
      if (!meta) return;
      meta.innerHTML =
        "<div class=\"k\">状态</div><div class=\"v\">" + esc(STATUS_CN[s.status] || s.status || "—") + "</div>" +
        "<div class=\"k\">模式</div><div class=\"v\">" + esc(s.mode || "—") + (s.mode === "serve" && s.port ? " / 端口 " + s.port : "") + "</div>" +
        (s.url ? "<div class=\"k\">地址</div><div class=\"v\"><a href=\"" + esc(s.url) + "\" target=\"_blank\">" + esc(s.url) + "</a></div>" : "") +
        (s.exit_code != null ? "<div class=\"k\">退出码</div><div class=\"v\">" + s.exit_code + "</div>" : "") +
        (s.role_id ? "<div class=\"k\">角色</div><div class=\"v\">" + esc(s.role_id) + "</div>" : "") +
        (job.plan_id ? "<div class=\"k\">来源计划</div><div class=\"v mono-sm\">" + esc(job.plan_id) + "</div>" : "") +
        (s.artifact_path
          ? "<div class=\"k\">最终产物</div><div class=\"v\"><a href=\"#\" data-art=\"" + esc(s.artifact_path) + "\">打开产物文件</a></div>"
          : "") +
        (handoff[String(current)] ? "<div class=\"k\">上一步产物</div><div class=\"v\"><a href=\"#\" data-art=\"" +
          esc(handoff[String(current)]) + "\">" + esc(handoff[String(current)].split("\\").pop()) + "</a></div>" : "");
      $$("#step-meta [data-art]").forEach((el) => el.addEventListener("click", (ev) => {
        ev.preventDefault();
        api("/api/open", { method: "POST", body: JSON.stringify({ path: el.dataset.art }) })
          .catch((e) => toast(e.message, "err"));
      }));
    }
    paintMeta();

    async function pull() {
      if (S.drawer !== "job-" + id) return;
      try {
        const r = await api("/api/jobs/" + id + "/log?step=" + current + "&offset=" + offset);
        const box = $("#logbox");
        if (box && r.text) {
          const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
          box.insertAdjacentHTML("beforeend", colorLog(r.text));
          if (atBottom || follow) box.scrollTop = box.scrollHeight;
          offset = r.offset;
        }
        if (r.step && r.step.status !== stepBox().status) {
          job.steps[current].status = r.step.status;
          paintMeta();
          paintTabs();
        }
        if (r.live) {
          S.logTimer = setTimeout(pull, 1200);
        }
      } catch (e) {
        S.logTimer = setTimeout(pull, 3000);
      }
    }

    function paintTabs() {
      $$("#log-tabs [data-step]").forEach((el) => {
        const i = parseInt(el.dataset.step, 10);
        el.classList.toggle("on", i === current);
      });
    }

    function switchStep(i) {
      current = i; offset = 0;
      const box = $("#logbox");
      if (box) box.textContent = "加载日志…";
      paintTabs(); paintMeta();
      if (S.logTimer) { clearTimeout(S.logTimer); S.logTimer = null; }
      pull();
    }

    $$("#log-tabs [data-step]").forEach((el) => el.addEventListener("click", () => switchStep(parseInt(el.dataset.step, 10))));
    const box = $("#logbox");
    if (box) box.addEventListener("scroll", () => {
      follow = box.scrollHeight - box.scrollTop - box.clientHeight < 40;
    });
    pull();

    $("#j-retry").addEventListener("click", (e) => withBusy(e.currentTarget, "job:retry:" + id, "重跑中…", async () => {
      try { const r = await api("/api/jobs/" + id + "/retry", { method: "POST" }); toast("已重跑：" + r.job.id.slice(0, 6)); closeLayer(); go("jobs"); }
      catch (e) { toast(e.message, "err"); }
    }));
    const cancelBtn = $("#j-cancel");
    if (cancelBtn) cancelBtn.addEventListener("click", (e) => withBusy(e.currentTarget, "job:cancel:" + id, "停止中…", async () => {
      try { await api("/api/jobs/" + id + "/cancel", { method: "POST" }); toast("已发送停止指令"); }
      catch (e) { toast(e.message, "err"); }
    }));
    $("#j-task-md").addEventListener("click", () => {
      api("/api/open", { method: "POST", body: JSON.stringify({ path: "data\\runs\\" + job.id }) }).catch((e) => toast(e.message, "err"));
    });
  }

  // ------------------------------------------------------------------ 任务工作区
  function renderTaskWorkspace(id) {
    const el = $("#view");
    if (!id) {
      S.task = null;
      el.innerHTML = '<div class="empty">' + ICON.empty + "<span>没有指定任务，去任务页挑一条</span></div>" +
        '<div class="row" style="justify-content:center;margin-top:12px"><button class="btn sm" data-go="jobs">返回任务列表</button></div>';
      $$("#view [data-go]").forEach((b) => b.addEventListener("click", () => go(b.dataset.go)));
      return;
    }
    el.innerHTML = '<div class="empty">' + ICON.empty + "<span>读取任务…</span></div>";
    loadTaskWorkspace(id, true);
  }

  async function loadTaskWorkspace(id, first) {
    let ws;
    try {
      ws = (await api("/api/jobs/" + id + "/workspace?events=20")).workspace;
    } catch (e) {
      if (first) {
        $("#view").innerHTML = '<div class="empty">' + ICON.empty + "<span>任务不存在或已不可读：" + esc(id) + "</span></div>" +
          '<div class="row" style="justify-content:center;margin-top:12px"><button class="btn sm" data-go="jobs">返回任务列表</button></div>';
        $$("#view [data-go]").forEach((b) => b.addEventListener("click", () => go(b.dataset.go)));
      }
      return;
    }
    const prev = S.task;
    S.task = ws;
    if (first || !prev || prev.job.id !== ws.job.id) S.taskSel = 0;
    paintTaskWorkspace();
    startPoll(async () => {
      if (S.view !== "tasks") return;
      const again = await api("/api/jobs/" + id + "/workspace?events=20").catch(() => null);
      if (!again) return;
      const sigOld = (S.task.steps || []).map((x) => x.status).join("|") + (S.task.job.status) +
        JSON.stringify(S.task.env_task ? [S.task.env_task.id, S.task.env_task.status, S.task.env_task.progress_current, S.task.env_task.percent, S.task.env_task.progress_detail] : "");
      const sigNew = (again.workspace.steps || []).map((x) => x.status).join("|") + again.workspace.job.status +
        JSON.stringify(again.workspace.env_task ? [again.workspace.env_task.id, again.workspace.env_task.status, again.workspace.env_task.progress_current, again.workspace.env_task.percent, again.workspace.env_task.progress_detail] : "");
      if (sigOld === sigNew) return;
      S.task = again.workspace;
      paintTaskWorkspace();
    }, 5000);
  }

  function dagHtml(ws) {
    const dag = ws && ws.dag;
    if (!dag || !Array.isArray(dag.nodes) || !dag.nodes.length) return "";
    const nodes = dag.nodes.slice().sort((a, b) => (a.idx || 0) - (b.idx || 0));
    const byId = {};
    nodes.forEach((n) => { byId[n.id] = n; });
    const layer = {};
    const calc = (n, seen) => {
      if (layer[n.id] != null) return layer[n.id];
      if (seen[n.id]) return 0;
      seen[n.id] = 1;
      let l = 0;
      (n.depends_on || []).forEach((d) => {
        const pid = "s" + d;
        if (byId[pid]) l = Math.max(l, calc(byId[pid], seen) + 1);
      });
      layer[n.id] = l;
      return l;
    };
    nodes.forEach((n) => calc(n, {}));
    const rowsCount = {};
    const pos = {};
    nodes.forEach((n) => {
      const l = layer[n.id] || 0;
      const r = rowsCount[l] || 0;
      rowsCount[l] = r + 1;
      pos[n.id] = { x: 16 + l * 178, y: 12 + r * 62 };
    });
    const maxL = Math.max.apply(null, Object.keys(rowsCount).map((k) => parseInt(k, 10))) || 0;
    const maxR = Math.max.apply(null, Object.keys(rowsCount).map((k) => rowsCount[k]));
    const W = 16 + (maxL + 1) * 178 + 12;
    const H = 12 + maxR * 62 + 8;
    const edges = (dag.edges || []).filter((e) => pos[e.from] && pos[e.to]).map((e) => {
      const a = pos[e.from], b = pos[e.to];
      const x1 = a.x + 150, y1 = a.y + 22, x2 = b.x, y2 = b.y + 22;
      const mx = (x1 + x2) / 2;
      return '<path class="dag-edge" d="M' + x1 + " " + y1 + " C" + mx + " " + y1 + "," + mx + " " + y2 + "," + x2 + " " + y2 + '" fill="none"/>';
    }).join("");
    const boxes = nodes.map((n) => {
      const p = pos[n.id];
      const st = n.status || "queued";
      const label = String(n.label || ("步骤 " + ((n.idx || 0) + 1))).slice(0, 12);
      return '<button class="dag-node st-' + esc(st) + '" data-dagstep="' + (n.idx || 0) + '" ' +
        'style="left:' + p.x + "px;top:" + p.y + 'px" title="' + esc(label + " · " + st) + '">' +
        '<span class="dag-idx">' + ((n.idx || 0) + 1) + "</span>" +
        '<span class="dag-lbl">' + esc(label) + "</span></button>";
    }).join("");
    return '<div class="dag-wrap" style="height:' + H + 'px;min-width:' + W + 'px">' +
      '<svg class="dag-svg" width="' + W + '" height="' + H + '" viewBox="0 0 ' + W + " " + H + '" aria-hidden="true">' +
      edges + "</svg>" + boxes + "</div>";
  }

  function wsResultPanelHtml(ws) {
    const j = ws.job || {};
    const inputs = (j.inputs && typeof j.inputs === "object") ? j.inputs : {};
    const inputKeys = Object.keys(inputs);
    const arts = ws.artifacts || [];
    const outs = (ws.steps || []).filter((s) => s && s.output);
    if (!inputKeys.length && !arts.length && !outs.length && !j.template_id && !j.plan_id) return "";
    const inputHtml = inputKeys.length
      ? '<div class="ws-res-block"><div class="mono-sm" style="color:var(--muted)">输入变量</div>' +
        inputKeys.map((k) => '<div class="ev-row"><span class="mono-sm">' + esc(k) + "</span><span>" +
          esc(String(inputs[k] == null ? "" : inputs[k]).slice(0, 300)) + "</span></div>").join("") + "</div>" : "";
    const artHtml = arts.length
      ? '<div class="ws-res-block"><div class="mono-sm" style="color:var(--muted)">产物文件（' + arts.length + "）</div>" +
        arts.map((a) => {
          const fn = a.filename || a.name || String(a.path || "").split("\\").pop();
          const kb = Math.round(((a.bytes || a.size || 0) / 1024) * 10) / 10;
          const jid = j.id || "";
          return '<div class="ev-row" style="align-items:center"><span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis"><b>' +
            esc(fn) + '</b> <span class="mono-sm" style="color:var(--muted)">' + kb + " KB</span></span>" +
            '<button class="link-btn" data-ws-artview="' + esc(jid + "/" + fn) + '">预览</button>' +
            '<a class="link-btn" href="/api/artifacts/' + encodeURIComponent(jid) + "/" + encodeURIComponent(fn) +
            '?download=1" target="_blank">下载</a></div>';
        }).join("") + "</div>" : "";
    const outHtml = outs.length
      ? '<div class="ws-res-block"><div class="mono-sm" style="color:var(--muted)">步骤输出摘要</div>' +
        outs.map((s) => {
          const full = String(s.output || "");
          const outId = "ws-out-" + s.idx;
          return '<details class="fold" style="margin-top:4px"><summary>第 ' + (s.idx + 1) + " 步 · " +
            esc(s.agent_name || s.agent_id || "内置动作") + " · " + full.length + ' 字</summary>' +
            '<div class="fold-body"><pre class="log" id="' + esc(outId) + '" style="white-space:pre-wrap;max-height:180px;overflow:auto">' +
            esc(full.length > 1200 ? full.slice(0, 1200) + "\n…（已截断，完整内容见步骤详情/产物文件）" : full) + "</pre>" +
            '<button class="link-btn" data-ws-copy="' + esc(outId) + '">复制已显示内容</button></div></details>';
        }).join("") + "</div>" : "";
    return '<div class="card ws-result-panel"><div class="ghead"><span class="gt">结果与产物</span>' +
      '<span class="gn">输入变量 · 产物文件 · 步骤输出</span><span class="spacer"></span>' +
      '<button class="link-btn" data-ws-artbtn>打开产物中心</button></div>' +
      inputHtml + artHtml + outHtml +
      (!inputKeys.length && !arts.length && !outs.length ? '<div class="note">该任务暂无输入变量/产物/输出摘要</div>' : "") +
      "</div>";
  }

  function paintTaskWorkspace() {
    const ws = S.task;
    if (!ws) return;
    const j = ws.job;
    const canStop = j.status === "running" || j.status === "queued" || j.status === "preparing" || j.status === "waiting_approval";
    const waiting = j.status === "waiting_approval";
    const envTask = ws.env_task || null;
    const envFailed = !!(envTask && ["failed", "stopped", "interrupted"].includes(envTask.status));
    const hasMissing = (j.error_type === "missing_package") ||
      (ws.steps || []).some((x) => x.error_type === "missing_package");
    const canFixEnv = (j.status === "failed" || j.status === "timeout" || j.status === "stopped") && !j.retry_env_task &&
      (hasMissing || ["missing_package", "env_install_failed", "missing_credential"].includes(j.error_type) || envFailed ||
        (ws.steps || []).some((x) => x.error_type === "missing_package"));
    const failStep = (ws.steps || []).find((x) => x.status === "failed");
    const preparing = j.status === "preparing";
    const prepHtml = preparing
      ? '<div class="card prep-card" style="margin-top:8px"><div class="ghead"><span class="gt">准备环境：等待依赖就绪</span>' +
        '<span class="gn">任务自动开始，无需手动刷新</span><span class="spacer"></span>' +
        '<button class="btn sm" id="ws-env-retry">立即重试环境</button>' +
        (envTask && envTask.status === "success" ? '<button class="btn primary sm" id="ws-env-continue">立即继续</button>' : "") +
        "</div>" +
        (envTask ? '<div class="row" style="gap:8px;align-items:center"><b>' + esc(envTask.agent_name || envTask.agent_id || "") +
          "</b>" + statusBadge(envTask.status) + '<span class="mono-sm" style="color:var(--muted)">' +
          esc(envTask.stage_cn || ENV_STAGE_CN[envTask.stage] || envTask.stage || "") + "</span>" +
          '<span class="spacer"></span><button class="link-btn" id="ws-envlog2" data-envlog="' + esc(envTask.id) + '">查看日志</button></div>' +
          envProgressHtml(envTask) + envStagesHtml(envTask) +
          (envTask.progress_detail ? '<div class="note" style="margin-top:6px">' + esc(envTask.progress_detail) + "</div>" : "") +
          (envTask.error_message ? '<div class="note err" style="margin-top:6px">' + esc(envTask.error_type || "") + "：" + esc(envTask.error_message) + "</div>" : "")
          : '<div class="note">环境任务已丢失，点击「立即重试环境」重建。</div>') +
        "</div>"
      : "";
    const failRaw = j.error || (failStep && failStep.error) || "任务失败";
    const failParts = String(failRaw).split("｜建议：");
    const failCause = failParts[0];
    const failAdvice = failParts.slice(1).join("｜建议：") || (ws.prereq_note || "");
    const serviceFail = j.error_type === "missing_service" ||
      (ws.steps || []).some((x) => x.error_type === "missing_service");
    const failHtml = (j.status === "failed")
      ? '<div class="card ws-fail-card" style="margin-top:8px;border-left:3px solid var(--danger,#d04a4a)"><div class="ghead"><span class="gt">失败环节与恢复</span>' +
        '<span class="gn">' + (envFailed || j.error_type === "env_install_failed" ? "环境准备阶段" : ("步骤 " + (failStep ? failStep.idx + 1 : "?"))) + "</span>" +
        '<span class="spacer"></span><button class="link-btn" id="ws-fail-log">查看完整日志</button>' +
        '<button class="link-btn" id="ws-fail-artview">查看产物/结果</button></div>' +
        '<div class="note err"><b>' + esc(j.error_type || (failStep && failStep.error_type) || "failed") + "</b>：" +
        esc(failCause) + "</div>" +
        (serviceFail ? '<div class="note warn ws-fail-service" style="margin-top:6px"><b>明确原因：</b>本地依赖服务未启动（Qdrant 6333 / Ollama 11434 / AgentOS 7777）；中台不会自动启动服务，请手工启动并拉取所需模型后重跑。</div>' : "") +
        (failAdvice ? '<div class="note ws-fail-advice" style="margin-top:6px"><b>建议：</b>' + esc(failAdvice) + "</div>" : "") +
        (ws.prereq_note ? '<div class="note ws-fail-prereq" style="margin-top:6px"><b>前置条件：</b>' + esc(ws.prereq_note) + "</div>" : "") +
        '<div class="row" style="margin-top:8px;gap:6px">' +
        (envFailed && envTask ? '<button class="btn sm" id="ws-envlog-fail" data-envlog="' + esc(envTask.id) + '">查看环境日志</button>' : "") +
        (canFixEnv ? '<button class="btn primary sm" id="ws-fixenv">补建环境并重跑</button>' : "") +
        '<button class="btn sm" id="ws-retry-fail">重跑任务</button>' +
        "</div></div>"
      : "";
    const el = $("#view");
    el.innerHTML =
      '<div class="ws-head">' +
      '<div class="ws-title"><input class="ws-name" id="ws-name" value="' + esc(j.name) + '" maxlength="120" ' +
      'title="点一下就能改名，回车保存">' +
      statusBadge(j.status) +
      (j.pinned ? '<span class="tag ghost">已保留</span>' : "") +
      (j.archived_at ? '<span class="tag ghost">已归档</span>' : "") +
      "</div>" +
      '<div class="ws-meta mono-sm">' + fmtTime(j.created_at) + " 创建 · 耗时 " + fmtDur(j.duration) +
      " · " + esc(j.agents || "—") + " · #" + esc(j.id.slice(0, 6)) +
      (j.template_id ? " · 模板 " + esc(j.template_id) : "") + "</div>" +
      ((ws.env_task || j.env_task_id) && !preparing ? '<div class="note' + (envFailed ? " err" : "") +
        '" style="margin-top:8px"><b>准备环境</b>｜' +
        (ws.env_task ? envTaskInfoHtml(ws.env_task) : ("#" + esc(j.env_task_id))) + "</div>" : "") +
      prepHtml +
      '<div class="row ws-actions">' +
      '<button class="btn sm" data-go="jobs">返回任务</button>' +
      '<button class="btn sm" id="ws-retry">' + ICON.refresh + "重跑</button>" +
      (j.retry_env_task ? '<button class="btn sm" id="ws-fixenv" title="复用进行中的环境任务">正在等待环境任务 #' + esc(String(j.retry_env_task).slice(0, 8)) + " 完成后重跑（点击查看）</button>" : "") +
      (canStop && !preparing ? '<button class="btn danger sm" id="ws-stop">停止</button>' : "") +
      '<button class="btn sm" id="ws-pin">' + (j.pinned ? "取消保留" : "保留") + "</button>" +
      '<button class="btn sm" id="ws-arch">' + (j.archived_at ? "取消归档" : "归档") + "</button>" +
      '<button class="btn sm" id="ws-art">产物中心</button>' +
      '<button class="btn sm" id="ws-exportdir">导出产物到目录</button>' +
      '<button class="btn sm" id="ws-export">' + ICON.doc + "导出</button>" +
      "</div></div>" +
      (waiting ? '<div class="note warn" style="margin-top:8px"><b>等待人工审批</b>｜下一步需要你确认后才会继续执行。' +
        '<div class="row" style="margin-top:8px;gap:6px"><input class="input" id="ws-approval-note" placeholder="审批备注（可选）" style="flex:1;min-width:160px">' +
        '<button class="btn primary sm" id="ws-approve">通过并继续</button>' +
        '<button class="btn danger sm" id="ws-reject">拒绝</button></div></div>' : "") +
      (j.error ? '<div class="note err">' + esc(j.error) + "</div>" : "") +
      failHtml +
      (ws.dag && ws.dag.nodes && ws.dag.nodes.length
        ? '<div class="card dag-card"><div class="ghead"><span class="gt">步骤 DAG / 时间线</span>' +
          '<span class="gn">' + ws.dag.nodes.length + " 节点 · " + (ws.dag.edges || []).length + " 连边</span></div>" +
          '<div class="dag-scroll">' + dagHtml(ws) + "</div></div>" : "") +
      wsResultPanelHtml(ws) +
      '<div class="ws-grid">' +
      '<div class="ws-steps">' +
      '<div class="ghead"><span class="gt">步骤</span><span class="gn">' + ws.steps.length + " 步 · 点一步看详情</span></div>" +
      (ws.steps.length ? ws.steps.map((s, i) => {
        const on = i === S.taskSel;
        return '<div class="ws-step' + (on ? " on" : "") + '" data-wstep="' + i + '">' +
          '<span class="ps-idx">' + (s.idx + 1) + "</span>" +
          '<div class="ps-main"><span class="ws-agent">' + esc(s.agent_name || s.agent_id) + "</span>" +
          (s.role_id ? '<span class="mono-sm" style="color:var(--muted)">' + esc(s.role_id) + "</span>" : "") +
          statusBadge(s.status) +
          '<span class="ws-dur mono-sm">' + (s.duration ? fmtDur(s.duration) : "—") + "</span></div></div>";
      }).join("") : '<div class="note">没有步骤记录</div>') +
      "</div>" +
      '<div class="ws-detail" id="ws-detail"></div>' +
      "</div>";
    paintTaskDetail();
    $("#ws-name").addEventListener("keydown", async (e) => {
      if (e.key === "Enter") { e.preventDefault(); e.target.blur(); }
    });
    $("#ws-name").addEventListener("change", async (e) => {
      if (e.target.value.trim() === j.name) return;
      await patchJob(j.id, { name: e.target.value });
    });
    $$("#view [data-go]").forEach((b) => b.addEventListener("click", () => go(b.dataset.go)));
    $$("#view [data-wstep]").forEach((row) => row.addEventListener("click", () => {
      S.taskSel = parseInt(row.dataset.wstep, 10);
      paintTaskWorkspace();
    }));
    $$("#view [data-dagstep]").forEach((node) => node.addEventListener("click", () => {
      S.taskSel = parseInt(node.dataset.dagstep, 10);
      paintTaskWorkspace();
    }));
    $("#ws-pin").addEventListener("click", () => patchJob(j.id, { pinned: !j.pinned }));
    $("#ws-arch").addEventListener("click", () => patchJob(j.id, { archived: !j.archived_at }));
    $("#ws-export").addEventListener("click", () => window.open("/api/jobs/" + j.id + "/result?download=1", "_blank"));
    const artBtn = $("#ws-art");
    if (artBtn) artBtn.addEventListener("click", () => openArtifacts(j.id));
    $$("#view [data-ws-artbtn]").forEach((b) => b.addEventListener("click", () => openArtifacts(j.id)));
    $$("#view [data-ws-artview]").forEach((b) => b.addEventListener("click", () => {
      const [jid, ...rest] = b.dataset.wsArtview.split("/");
      openArtifactPreview(jid, rest.join("/"));
    }));
    $$("#view [data-ws-copy]").forEach((b) => b.addEventListener("click", () => {
      const el = document.getElementById(b.dataset.wsCopy);
      const txt = el ? (el.textContent || "") : "";
      navigator.clipboard.writeText(txt).then(() => toast("已复制输出")).catch(() => toast("复制失败", "err"));
    }));
    $("#ws-retry").addEventListener("click", (e) => withBusy(e.currentTarget, "ws:retry:" + j.id, "重跑中…", async () => {
      try { const r = await api("/api/jobs/" + j.id + "/retry", { method: "POST" }); toast("已重跑"); go("tasks/" + r.job.id); }
      catch (e) { toast(e.message, "err"); }
    }));
    const stop = $("#ws-stop");
    if (stop) stop.addEventListener("click", (e) => withBusy(e.currentTarget, "ws:stop:" + j.id, "停止中…", async () => {
      try { await api("/api/jobs/" + j.id + "/cancel", { method: "POST" }); toast("已发送停止指令"); }
      catch (e) { toast(e.message, "err"); }
    }));
    $$("#view [data-envlog]").forEach((btn) => btn.addEventListener("click", () => openEnvLog(btn.dataset.envlog)));
    const envRetryBtn = $("#ws-env-retry");
    if (envRetryBtn) envRetryBtn.addEventListener("click", (e) => withBusy(e.currentTarget, "ws:envretry:" + j.id, "提交中…", async () => {
      try {
        const r = await api("/api/jobs/" + j.id + "/retry-env", { method: "POST", body: "{}" });
        toast(r.reused ? "已复用进行中的环境任务" : "已重新发起环境准备");
        loadTaskWorkspace(j.id, false);
      } catch (err) { toast(err.message, "err"); }
    }));
    const envContBtn = $("#ws-env-continue");
    if (envContBtn) envContBtn.addEventListener("click", (e) => withBusy(e.currentTarget, "ws:envcontinue:" + j.id, "继续中…", async () => {
      try {
        await api("/api/jobs/" + j.id + "/continue", { method: "POST", body: "{}" });
        toast("环境已就绪，任务继续");
        loadTaskWorkspace(j.id, false);
      } catch (err) { toast(err.message, "err"); }
    }));
    const exportDirBtn = $("#ws-exportdir");
    if (exportDirBtn) exportDirBtn.addEventListener("click", (e) => withBusy(e.currentTarget, "ws:exportdir:" + j.id, "导出中…", async () => {
      try {
        const r = await api("/api/artifacts/export-dir", { method: "POST", body: JSON.stringify({ job_id: j.id }) });
        toast("已导出 " + (r.count || 0) + " 个产物到 " + (r.export_dir || ""), "ok");
      } catch (err) { toast(err.message, "err"); }
    }));
    const failLogBtn = $("#ws-fail-log");
    if (failLogBtn) failLogBtn.addEventListener("click", () => openJob(j.id));
    const failArtBtn = $("#ws-fail-artview");
    if (failArtBtn) failArtBtn.addEventListener("click", () => openArtifacts(j.id));
    const failRetryBtn = $("#ws-retry-fail");
    if (failRetryBtn) failRetryBtn.addEventListener("click", (e) => withBusy(e.currentTarget, "ws:retryfail:" + j.id, "重跑中…", async () => {
      try { const r = await api("/api/jobs/" + j.id + "/retry", { method: "POST" }); toast("已重跑"); go("tasks/" + r.job.id); }
      catch (err) { toast(err.message, "err"); }
    }));
    const fixBtn = $("#ws-fixenv");
    if (fixBtn) fixBtn.addEventListener("click", (e) => withBusy(fixBtn, "ws:fixenv:" + j.id, "提交中…", async () => {
      try {
        const r = await api("/api/jobs/" + j.id + "/fix-env", { method: "POST", body: "{}" });
        toast("环境任务 #" + String((r.task || {}).id || "").slice(0, 8) + " 完成后自动重跑");
        loadTaskWorkspace(j.id, false);
      } catch (err) { toast(err.message, "err"); }
    }));
    const approveBtn = $("#ws-approve");
    if (approveBtn) approveBtn.addEventListener("click", (e) => withBusy(approveBtn, "job:approve:" + j.id, "提交审批…", async () => {
      try {
        await api("/api/jobs/" + j.id + "/approve", { method: "POST", body: JSON.stringify({ note: ($("#ws-approval-note") || {}).value || "" }) });
        toast("已通过，继续执行"); loadTaskWorkspace(j.id, false);
      } catch (err) { toast(err.message, "err"); }
    }));
    const rejectBtn = $("#ws-reject");
    if (rejectBtn) rejectBtn.addEventListener("click", (e) => withBusy(rejectBtn, "job:reject:" + j.id, "提交审批…", async () => {
      try {
        await api("/api/jobs/" + j.id + "/reject", { method: "POST", body: JSON.stringify({ note: ($("#ws-approval-note") || {}).value || "" }) });
        toast("已拒绝该任务"); loadTaskWorkspace(j.id, false);
      } catch (err) { toast(err.message, "err"); }
    }));
  }

  function paintTaskDetail() {
    const ws = S.task;
    const box = $("#ws-detail");
    if (!ws || !box) return;
    const s = ws.steps[S.taskSel];
    if (!s) { box.innerHTML = '<div class="note">没有可显示的步骤</div>'; return; }
    const meta = '<div class="sum">' +
      "<span>模式 <b>" + esc(s.mode || "—") + "</b></span><span class=\"sep\"></span>" +
      "<span>退出码 <b>" + (s.exit_code == null ? "—" : s.exit_code) + "</b></span>" +
      (s.port ? '<span class="sep"></span><span>端口 <b>' + s.port + "</b></span>" : "") +
      '<span class="spacer"></span><span class="mono-sm">' + fmtDur(s.duration) + "</span></div>";
    box.innerHTML =
      '<div class="phead"><span class="pt">' + esc(s.agent_name || s.agent_id) + "</span>" +
      '<span class="psub">第 ' + (s.idx + 1) + " 步</span>" + statusBadge(s.status) + "</div>" +
      meta +
      (s.error_type ? '<div class="note warn" style="margin-top:12px">错误类型：' + esc(s.error_type) +
        (s.error ? " · " + esc(s.error) : "") + "</div>" : "") +
      (s.pause_for_approval ? '<div class="note" style="margin-top:10px"><b>人工审批关卡</b>｜' +
        (s.approved_at ? ("已通过（" + fmtTime(s.approved_at) + "）" + (s.approval_note ? " · " + esc(s.approval_note) : "")) : "尚未审批") + "</div>" : "") +
      (s.url ? '<div class="sum" style="margin-top:12px"><span>服务地址</span><span class="spacer"></span>' +
        '<a href="' + esc(s.url) + '" target="_blank" class="link-btn">打开</a></div>' : "") +
      (s.artifact_path ? '<div class="sum" style="margin-top:8px"><span>产物</span>' +
        '<span class="mono-sm" style="color:var(--muted)">' +
        esc(s.artifact_path.split("\\").pop()) + "</span><span class=\"spacer\"></span>" +
        '<button class="link-btn" data-art="' + esc(s.artifact_path) + '">打开文件</button></div>' : "") +
      (s.output ? '<details class="fold" style="margin-top:12px" open><summary>步骤输出 <span class="gcn">' +
        String(s.output).length + ' 字</span></summary><div class="fold-body">' +
        '<pre class="log" id="ws-step-output" style="white-space:pre-wrap;max-height:260px;overflow:auto">' +
        esc(String(s.output).length > 4000 ? String(s.output).slice(0, 4000) + "\n…（已截断）" : String(s.output)) +
        '</pre><button class="link-btn" id="ws-step-copy">复制输出</button></div></details>'
        : '<div class="note" style="margin-top:12px">该步骤暂无文本输出</div>') +
      '<div class="log-tabs" style="margin-top:12px"><span class="mono-sm">日志</span>' +
      '<span class="spacer"></span><span class="mono-sm" id="ws-log-size">' +
      (s.log.bytes ? Math.round(s.log.bytes / 1024) + " KB" : "暂无") + "</span>" +
      '<button class="link-btn" id="ws-log-reload">重新载入</button></div>' +
      '<div class="log logbox" id="ws-log" style="max-height:320px">加载日志…</div>' +
      '<details class="fold" id="ws-events-fold" style="margin-top:12px"><summary>事件 <span class="gcn">' +
      ws.events_tail.length + " 条</span></summary><div class=\"fold-body\">" +
      (ws.events_tail.length ? ws.events_tail.slice().reverse().map((e) =>
        '<div class="ev-row"><span class="mono-sm">' + esc(e.kind) + "</span>" +
        '<span class="mono-sm" style="color:var(--muted)">' + fmtTime(e.at) + "</span></div>").join("")
        : '<div class="note">没有事件</div>') + "</div></details>" +
      (ws.plan ? '<details class="fold" style="margin-top:8px"><summary>来源计划 <span class="gcn">' +
        esc(ws.plan.source || "") + " · 置信度 " + esc(ws.plan.confidence == null ? "—" : ws.plan.confidence) +
        "</span></summary><div class=\"fold-body\">" +
        '<div class="sum"><span>计划 <b class="mono-sm">' + esc(String(ws.plan.id).slice(0, 8)) + "</b></span>" +
        '<span class="sep"></span><span>角色 <b>' + (ws.plan.roles || []).length + "</b></span>" +
        '<span class="sep"></span><span>风险 <b>' + (ws.plan.risk_count || 0) + "</b></span></div>" +
        (ws.plan.summary ? '<div class="note" style="margin-top:8px">' + esc(ws.plan.summary) + "</div>" : "") +
        ((ws.plan.roles || []).length ? (ws.plan.roles || []).map((r) =>
          '<div class="ev-row"><span>' + esc(r.name || r.role_id || "") + "</span>" +
          '<span class="mono-sm" style="color:var(--muted)">' + esc(r.goal || "") + "</span></div>").join("") : "") +
        "</div></details>" : "");
    $$("#ws-detail [data-art]").forEach((b) => b.addEventListener("click", () => {
      api("/api/open", { method: "POST", body: JSON.stringify({ path: b.dataset.art }) }).catch((e) => toast(e.message, "err"));
    }));
    $("#ws-log-reload").addEventListener("click", () => { S.taskLogOff = 0; pullTaskLog(true); });
    const stepCopy = $("#ws-step-copy");
    if (stepCopy) stepCopy.addEventListener("click", () => {
      const pre = $("#ws-step-output");
      navigator.clipboard.writeText(pre ? pre.textContent : (s.output || ""))
        .then(() => toast("已复制输出")).catch(() => toast("复制失败", "err"));
    });
    S.taskLogOff = 0;
    pullTaskLog(true);
  }

  async function pullTaskLog(reset) {
    const ws = S.task;
    if (!ws) return;
    const s = ws.steps[S.taskSel];
    if (!s) return;
    const box = $("#ws-log");
    if (!box) return;
    const stepIdx = s.idx;
    if (reset) { box.textContent = ""; S.taskLogOff = 0; }
    try {
      const r = await api("/api/jobs/" + ws.job.id + "/log?step=" + stepIdx + "&offset=" + S.taskLogOff);
      const target = $("#ws-log");
      if (!target) return;
      if (r.text) {
        const atBottom = target.scrollHeight - target.scrollTop - target.clientHeight < 40;
        target.insertAdjacentHTML("beforeend", colorLog(r.text));
        if (atBottom) target.scrollTop = target.scrollHeight;
        S.taskLogOff = r.offset;
      }
      if (!r.text && reset) target.textContent = "这一步还没有日志输出";
      if (r.step && r.step.status !== s.status) {
        s.status = r.step.status;
        const again = await api("/api/jobs/" + ws.job.id + "/workspace?events=20").catch(() => null);
        if (again) { S.task = again.workspace; paintTaskWorkspace(); }
        return;
      }
      if (r.live) S.logTimer = setTimeout(() => pullTaskLog(false), 1500);
    } catch (e) {
      box.textContent = "日志读取失败：" + e.message;
    }
  }

  // ------------------------------------------------------------------ 日志着色
  function colorLog(text) {
    return esc(text).split("\n").map((line) => {
      if (/error|traceback|exception|failed/i.test(line)) return '<span class="ln-err">' + line + "</span>";
      if (/success|listening|running on|started/i.test(line)) return '<span class="ln-ok">' + line + "</span>";
      return line;
    }).join("\n");
  }

  // ------------------------------------------------------------------ 定时
  async function renderSchedulesView() {
    const el = $("#view");
    const ready = S.agents.filter((a) => a.modes.length);
    const opts = ready.map((a) => '<option value="' + esc(a.id) + '">' + esc(a.name) + "</option>").join("");
    el.innerHTML = '<div class="grid-main"><div class="panel">' +
      '<div class="phead"><span class="pt">已配置（' + S.schedules.length + '）</span></div>' +
      '<div id="sc-table"><div class="empty">加载中…</div></div></div>' +
      '<div class="panel"><div class="phead"><span class="pt">新建定时任务</span></div>' +
      '<div class="field" style="margin-bottom:10px"><label>名称</label><input class="input" id="sc-name" placeholder="每早行业简报"></div>' +
      '<div class="field" style="margin-bottom:10px"><label>cron</label><input class="input mono" id="sc-cron" value="0 9 * * 1-5" placeholder="分 时 日 月 周"></div>' +
      '<div class="note" style="margin-bottom:10px">常用：<span class="mono-sm">0 9 * * 1-5</span> 工作日九点、<span class="mono-sm">*/30 * * * *</span> 每半小时、<span class="mono-sm">0 20 * * *</span> 每天晚八点。</div>' +
      '<div class="field" style="margin-bottom:10px"><label>代理</label><select class="select" id="sc-agent">' + opts + "</select></div>" +
      '<div class="field" style="margin-bottom:10px"><label>提示词</label><textarea class="textarea" id="sc-prompt" placeholder="每次触发时下发的任务说明"></textarea></div>' +
      '<div class="grid-2" style="margin-bottom:10px">' +
      '<div class="field"><label>失败重试次数</label><input class="input num" id="sc-retry" type="number" min="0" max="5" value="0"></div>' +
      '<div class="field"><label>重试间隔（秒）</label><input class="input num" id="sc-delay" type="number" min="5" value="60"></div></div>' +
      '<button class="btn primary" id="sc-add" style="width:100%">' + ICON.plus + "创建</button>" +
      "</div></div>";
    await loadSchedules();
  }

  async function loadSchedules() {
    const d = await api("/api/schedules");
    S.schedules = d.schedules || [];
    const head = $(".grid-main .phead .pt");
    if (head && /^已配置/.test(head.textContent)) head.textContent = "已配置（" + S.schedules.length + "）";
    const box = $("#sc-table");
    if (!box) return;
    const alerts = S.schedules.filter((s) => Number(s.alerted) === 1);
    if (alerts.length) {
      const strip = document.createElement("div");
      strip.className = "note err";
      strip.style.marginBottom = "10px";
      strip.innerHTML = "定时告警：" + alerts.map((s) => esc(s.name) + "（连续失败 " +
        esc(String(s.consecutive_failures || 0)) + " 次）").join("；") +
        ' <button class="btn ghost sm" data-alert-reset="' + esc(alerts[0].id) + '">重置计数器</button>';
      const host = box.parentElement;
      if (host && !host.querySelector("[data-alert-strip]")) {
        strip.dataset.alertStrip = "1";
        host.insertBefore(strip, box);
      }
      $$("#view [data-alert-reset]").forEach((el) => el.addEventListener("click", async () => {
        try {
          await api("/api/schedules/" + el.dataset.alertReset + "/reset-failures", { method: "POST", body: "{}" });
          toast("已重置告警");
          await loadSchedules();
        } catch (e) { toast(e.message, "err"); }
      }));
    } else {
      const old = box.parentElement && box.parentElement.querySelector("[data-alert-strip]");
      if (old) old.remove();
    }
    if (!S.schedules.length) {
      box.innerHTML = '<div class="empty">' + ICON.empty + "<span>还没有定时任务</span></div>";
    } else {
      box.innerHTML = '<div class="table-wrap"><table class="data"><thead><tr><th>名称</th><th>cron</th><th>下次运行</th><th>上次结果</th><th>触发</th><th>启用</th><th></th></tr></thead><tbody>' +
        S.schedules.map((s) => "<tr><td>" + esc(s.name) +
          (Number(s.alerted) === 1 ? ' <span class="tag warn">告警</span>' : "") +
          "</td><td class=\"num\">" + esc(s.cron) + "</td><td class=\"num\">" + fmtTime(s.next_run_at || s.next_run) +
          "</td><td>" + tagRow([
            (s.last_status ? '<span class="status ' + esc(s.last_status) + '"><i></i>' + esc(STATUS_CN[s.last_status] || s.last_status) + "</span>" : '<span class="mono-sm">—</span>'),
            (s.missed ? '<span class="mini">补跑 ' + esc(String(s.missed)) + "</span>" : ""),
            (s.retry_at > 0 ? '<span class="mini">待重试</span>' : "")
          ]) + "</td><td class=\"num\">" + (s.run_count || 0) + "</td>" +
          "<td><span class=\"switch" + (s.enabled ? " on" : "") + "\" data-sc-toggle=\"" + esc(s.id) + "\"></span></td>" +
          '<td style="white-space:nowrap"><div class="row" style="gap:4px;flex-wrap:nowrap">' +
          '<button class="btn ghost sm" style="white-space:nowrap;flex:none" data-sc-run="' + esc(s.id) + '">' + ICON.play + "立即运行</button>" +
          '<button class="link-btn" data-sc-detail="' + esc(s.id) + '">详情</button>' +
          '<button class="icon-btn" data-sc-del="' + esc(s.id) + '">' + ICON.trash + "</button></div></td></tr>").join("") +
        "</tbody></table></div>";
      $$("#sc-table [data-sc-detail]").forEach((el) => el.addEventListener("click", () => {
        const s = S.schedules.find((x) => x.id === el.dataset.scDetail);
        if (!s) return;
        const body = '<div class="kv">' +
          "<div class=\"k\">连续失败</div><div class=\"v\">" + esc(String(s.consecutive_failures || 0)) + " 次</div>" +
          "<div class=\"k\">重试配置</div><div class=\"v\">已用 " + esc(String(s.retry_count || 0)) + " / 上限 " + esc(String(s.retry_max || 0)) + "</div>" +
          "<div class=\"k\">重试间隔</div><div class=\"v\">" + esc(String(s.retry_delay_sec || s.retry_delay || "—")) + " 秒</div>" +
          "<div class=\"k\">下次重试</div><div class=\"v\">" + (s.retry_at > 0 ? fmtTime(s.retry_at) : "—") + "</div>" +
          "<div class=\"k\">累计触发</div><div class=\"v\">" + (s.run_count || 0) + " 次</div>" +
          "<div class=\"k\">错过次数</div><div class=\"v\">" + esc(String(s.missed || 0)) + "</div>" +
          "</div>" +
          (s.last_error ? '<div class="note err" style="margin-top:12px">上次错误：' + esc(s.last_error) + "</div>" : "");
        const foot = '<button class="btn ghost sm" id="sc-d-reset">' + ICON.refresh + "清零失败计数</button>";
        showDrawer(s.name, "定时任务详情", body, foot, "sc-" + s.id);
        const rb = $("#sc-d-reset");
        if (rb) rb.addEventListener("click", async () => {
          try {
            await api("/api/schedules/" + s.id + "/reset-failures", { method: "POST", body: "{}" });
            toast("失败计数已清零");
            closeLayer();
            await loadSchedules();
          } catch (e) { toast(e.message, "err"); }
        });
      }));
      $$("#sc-table [data-sc-reset]").forEach((el) => el.addEventListener("click", async () => {
        try {
          await api("/api/schedules/" + el.dataset.scReset + "/reset-failures", { method: "POST", body: "{}" });
          toast("失败计数已清零");
          await loadSchedules();
        } catch (e) { toast(e.message, "err"); }
      }));
      $$("#sc-table [data-sc-run]").forEach((el) => el.addEventListener("click", async () => {
        el.disabled = true;
        try {
          const r = await api("/api/schedules/" + el.dataset.scRun + "/run-now", { method: "POST", body: "{}" });
          toast("已创建任务 " + ((r.job && r.job.id) || ""), "ok");
          await loadSchedules();
          if (r.job) openJob(r.job.id);
        } catch (e) { toast(e.message, "err"); } finally { el.disabled = false; }
      }));
      $$("#sc-table [data-sc-toggle]").forEach((el) => el.addEventListener("click", async () => {
        const on = el.classList.contains("on");
        try { await api("/api/schedules/" + el.dataset.scToggle, { method: "POST", body: JSON.stringify({ enabled: !on }) }); await loadSchedules(); }
        catch (e) { toast(e.message, "err"); }
      }));
      $$("#sc-table [data-sc-del]").forEach((el) => el.addEventListener("click", async () => {
        try { await api("/api/schedules/" + el.dataset.scDel, { method: "DELETE" }); toast("已删除"); await loadSchedules(); }
        catch (e) { toast(e.message, "err"); }
      }));
    }
    const addBtn = $("#sc-add");
    if (addBtn && !addBtn.dataset.bound) {
      addBtn.dataset.bound = "1";
      addBtn.addEventListener("click", async () => {
        const agentId = $("#sc-agent").value;
        try {
          await api("/api/schedules", {
            method: "POST",
            body: JSON.stringify({
              name: $("#sc-name").value || "定时任务",
              cron: $("#sc-cron").value,
              retry_max: parseInt($("#sc-retry").value || "0", 10),
              retry_delay_sec: parseInt($("#sc-delay").value || "60", 10),
              spec: { steps: [{ agent_id: agentId }], prompt: $("#sc-prompt").value, timeout: 900 }
            })
          });
          toast("已创建");
          $("#sc-name").value = ""; $("#sc-prompt").value = "";
          await loadSchedules();
        } catch (e) { toast(e.message, "err"); }
      });
    }
  }

  // ------------------------------------------------------------------ 编排（PM 计划）
  // 模板状态与需求输入状态隔离：模板实例化计划不覆盖用户需求输入；切换/返回时清理模板状态。
  function resetComposeState(clearText) {
    S.compose.plan = null;
    S.compose.candidates = [];
    S.compose.check = null;
    S.compose.events = [];
    S.compose.openStep = {};
    S.compose.loaded = "";
    S.compose.reqId = "";
    S.compose.reqText = "";
    S.compose.tpl = null;
    if (clearText) S.compose.text = "";
  }

  async function renderComposeView() {
    const el = $("#view");
    const p = S.compose.plan;
    const st = !p ? 1 : (p.status === "confirmed" ? 3 : 2);
    const step = (n, name) => '<span class="st' + (n === st ? " on" : (n < st ? " done" : "")) +
      '" data-cp-go="' + n + '" role="button" tabindex="0" title="' + (n === 1 ? "返回需求输入" : (n === 2 ? "查看计划" : "确认")) + '"><i>' + n + "</i>" + name + "</span>";
    el.innerHTML =
      '<div class="stepper">' + step(1, "需求") + '<span class="arw">→</span>' + step(2, "计划") +
      '<span class="arw">→</span>' + step(3, "确认") + "</div>" +
      '<div class="compose' + (S.compose.railOpen ? "" : " rail-closed") + '">' +
      "<div>" +
      '<div class="panel" style="margin-bottom:12px"><div class="phead"><span class="pt">工作流模板</span>' +
      '<span class="psub">内置场景开箱即用，可复制为自定义；与需求输入状态隔离</span><span class="spacer"></span>' +
      '<button class="btn sm" id="cp-wf">工作流模板</button></div></div>' +
      '<div class="panel"><div class="phead"><span class="pt">说需求</span>' +
      '<span class="psub">PM 只出计划，确认后才建任务</span></div>' +
      (S.compose.tpl ? '<div class="note" style="margin-bottom:10px">当前为模板实例化计划：<b>' +
        esc(S.compose.tpl.name || S.compose.tpl.id) + '</b>（模板状态与需求输入隔离，不占用下方需求文本）' +
        ' <button class="link-btn" id="cp-clear-tpl">切换为需求规划</button></div>' : "") +
      '<textarea class="textarea" id="cp-req" rows="3" placeholder="例：评估仓库里 RAG 示例的检索质量，给一份改进建议清单">' +
      esc(S.compose.text || "") + "</textarea>" +
      '<div class="row" style="margin-top:12px">' +
      '<button class="btn ' + (p ? "sm" : "primary") + '" id="cp-plan">' + ICON.play + "生成计划</button>" +
      '<button class="btn sm" id="cp-rule">用规则召回</button>' +
      '<span class="note" id="cp-hint" style="background:none;padding:0;color:var(--muted)"></span></div></div>' +
      '<div id="cp-plan-box"></div>' +
      "</div>" +
      '<div class="rail' + (S.compose.railOpen ? "" : " closed") + '" id="cp-rail">' +
      '<div class="rail-head" id="cp-rail-toggle"><span class="rh-ic">' + (S.compose.railOpen ? "›" : "‹") + "</span>" +
      '<span class="rh-tx">决策事件</span><span class="spacer"></span>' +
      '<span id="cp-ev-count" class="mono-sm">0</span></div>' +
      '<div class="rail-body" id="cp-events"><div class="note">还没有事件</div></div>' +
      "</div></div>";
    $("#cp-req").addEventListener("input", (e) => { S.compose.text = e.target.value; });
    $("#cp-plan").addEventListener("click", (e) => withBusy(e.currentTarget, "compose:generate", "正在规划…", () => composeGenerate("auto")));
    const cpWf = $("#cp-wf");
    if (cpWf) cpWf.addEventListener("click", () => openWorkflowDrawer());
    $("#cp-rule").addEventListener("click", (e) => withBusy(e.currentTarget, "compose:generate", "正在召回…", () => composeGenerate("rule")));
    $("#cp-rail-toggle").addEventListener("click", () => {
      S.compose.railOpen = !S.compose.railOpen;
      renderComposeView();
    });
    // 步骤条可回退：第 1 步回需求输入，第 2 步看计划；旧计划保留不丢
    $$("[data-cp-go]").forEach((sp) => {
      const jump = () => {
        const n = sp.dataset.cpGo;
        if (n === "1") { const ta = $("#cp-req"); if (ta) { ta.focus(); ta.scrollIntoView({ block: "center" }); } }
        else if (n === "2") { const box = $("#cp-plan-box"); if (box) box.scrollIntoView({ block: "start" }); }
      };
      sp.addEventListener("click", jump);
      sp.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); jump(); } });
    });
    const clrTpl = $("#cp-clear-tpl");
    if (clrTpl) clrTpl.addEventListener("click", () => {
      const keepText = S.compose.text || "";
      resetComposeState(false);
      S.compose.text = keepText;
      renderComposeView();
      toast("已切回需求规划（旧计划仍保留）");
    });
    paintComposePlan();
    paintComposeEvents();
  }

  async function loadComposePlan(pid) {
    try {
      const r = await api("/api/plans/" + pid);
      const pl = r.plan;
      S.compose.plan = pl;
      S.compose.candidates = pl.candidates || [];
      S.compose.reqId = pl.requirement_id;
      S.compose.loaded = pid;
      S.compose.check = null;
      S.compose.events = [];
      const payload = pl.payload || {};
      const isTpl = pl.source === "template" || !!payload.template_id;
      if (isTpl) {
        // 模板计划只记模板状态，不动需求输入框与需求状态
        S.compose.tpl = { id: payload.template_id || pl.template_id || "", name: payload.template_name || pl.template_name || payload.template_id || "工作流模板", planId: pid };
        S.compose.reqText = "";
      } else {
        S.compose.tpl = null;
        const rt = pl.requirement_text || "";
        S.compose.text = rt;
        S.compose.reqText = rt;
        const box0 = $("#cp-req");
        if (box0) box0.value = rt;
      }
      if (pl.source === "rule") {
        S.compose.riskOpen = true;
        const om = {};
        (payload.steps || []).forEach((_s, i) => { om[i] = true; });
        S.compose.openStep = om;
      }
      renderComposeView();
    } catch (e) {
      toast(e.message, "err");
    }
  }

  async function composeGenerate(mode) {
    const text = ($("#cp-req").value || "").trim();
    if (text.length < 4) { toast("需求至少写 4 个字", "err"); return; }
    S.compose.text = text;
    const hint = $("#cp-hint");
    if (hint) hint.textContent = mode === "rule" ? "按规则召回生成…" : "正在规划…";
    try {
      // 只有需求文本未变且仍在需求规划模式下才复用旧 requirement；模板计划/文本变化必须新建需求
      let rid = S.compose.reqId;
      if (!rid || S.compose.tpl || text !== (S.compose.reqText || "")) {
        const r = await api("/api/requirements", { method: "POST", body: JSON.stringify({ text }) });
        rid = r.requirement.id;
        S.compose.reqId = rid;
        S.compose.reqText = text;
        S.compose.tpl = null;
      }
      const r = await api("/api/requirements/" + rid + "/plan",
        { method: "POST", body: JSON.stringify({ mode }) });
      S.compose.plan = r.plan;
      S.compose.loaded = r.plan.id || S.compose.loaded;
      S.compose.check = null;
      S.compose.openStep = {};
      if (r.plan.source === "rule") {
        S.compose.riskOpen = true;
        ((r.plan.payload || {}).steps || []).forEach((_s, i) => { S.compose.openStep[i] = true; });
      } else {
        S.compose.riskOpen = false;
      }
      renderComposeView();
      const h2 = $("#cp-hint");
      if (h2) h2.textContent = r.plan.source === "model" ? "模型生成" : ("规则降级" + (r.plan.note ? "：" + r.plan.note : ""));
    } catch (e) {
      const h3 = $("#cp-hint"); if (h3) h3.textContent = "";
      toast(e.message, "err");
    }
  }

  function paintComposePlan() {
    const box = $("#cp-plan-box");
    if (!box) return;
    const p = S.compose.plan;
    if (!p) { box.innerHTML = ""; return; }
    const plan = p.payload || {};
    const cards = (S.compose.check && S.compose.check.top_candidates) || p.candidates || [];
    const agentOptions = (sel) => cards.map((c) =>
      '<option value="' + esc(c.agent_id) + '"' + (c.agent_id === sel ? " selected" : "") + ">" +
      esc(c.agent_name || c.agent_id) + "</option>").join("");
    const riskList = plan.risks || [];
    const ruleDraft = p.source === "rule";
    const srcLabel = p.source === "template" ? "模板实例化" : (p.source === "model" ? "模型生成" : "规则降级");
    const steps = (plan.steps || []).map((st, i) => {
      const open = ruleDraft || !!S.compose.openStep[i];
      const isBuiltin = (st.step_type || "agent") === "builtin";
      const who = isBuiltin
        ? '<span class="tag ghost">内置动作</span><span class="mono-sm">' + esc(st.action || "") + "</span>" +
          (st.action_args && Object.keys(st.action_args).length ? '<span class="sum" style="color:var(--muted)">' + esc(JSON.stringify(st.action_args)) + "</span>" : "")
        : '<select class="select" data-cp-agent="' + i + '">' + agentOptions(st.agent_id) + "</select>";
      return '<div class="plan-step" data-cp-step="' + i + '">' +
        '<span class="ps-idx">' + (st.step_id || i + 1) + "</span>" +
        '<div class="ps-main">' +
        who +
        '<span class="sum"><b>' + esc(st.timeout_sec ?? defaultStepTimeout()) + "</b>s</span>" +
        '<label class="sum" style="cursor:pointer"><input type="checkbox" data-cp-confirm="' + i + '"' +
        (st.human_confirm ? " checked" : "") + "> 人工确认</label>" +
        '<button class="link-btn" data-cp-toggle="' + i + '">' + (open ? "收起提示词" : "提示词") + "</button>" +
        "</div></div>" +
        '<div class="ps-prompt" data-cp-promptbox="' + i + '"' + (open ? "" : " hidden") + ">" +
        '<textarea class="textarea" data-cp-prompt="' + i + '" rows="2">' + esc(st.prompt || "") + "</textarea></div>";
    }).join("");
    const check = S.compose.check;
    const checkBox = check ? '<div class="note ' + (check.ok ? "" : "err") + '" style="margin:12px 0 0">' +
      (check.ok ? "校验通过" : "校验未通过：" + (check.errors || []).join("；")) +
      ((check.warnings || []).length ? "；提示：" + check.warnings.join("；") : "") + "</div>" : "";
    const roles = (plan.roles || []).length;
    const isConfirmed = p.status === "confirmed";
    const isClosed = isConfirmed || p.status === "rejected" || p.status === "voided";
    const statusLabel = ({ confirmed: "已确认（原任务保留）", rejected: "已拒绝", voided: "已作废（原任务保留）" })[p.status] || (STATUS_PLAN[p.status] || p.status);
    box.innerHTML = '<div class="panel" style="margin-top:12px">' +
      '<div class="phead"><span class="pt">计划</span><span class="psub">' + esc(srcLabel) +
      " · 状态 " + esc(p.status === "confirmed" ? "已确认" : statusLabel) + "</span></div>" +
      (p.status === "confirmed" ? '<div class="note warn" style="margin:0 0 10px 0"><b>原任务已保留</b>：可返回修改（复制为新草稿）、重新生成或作废当前计划；不会删除已创建的原任务。' +
        (p.job_id ? ' <button class="link-btn" id="cp-open-job">打开原任务</button>' : "") + "</div>" : "") +
      '<div class="plan-sum">' +
      "<span>步骤 <b>" + (plan.steps || []).length + "</b></span><span class=\"sep\"></span>" +
      "<span>角色 <b>" + roles + "</b></span><span class=\"sep\"></span>" +
      "<span>置信度 <b>" + esc(plan.confidence == null ? "—" : plan.confidence) + "</b></span><span class=\"sep\"></span>" +
      "<span>风险 <b>" + riskList.length + "</b> 条</span>" +
      (riskList.length ? '<span class="spacer"></span><button class="link-btn" data-cp-risks>' +
        (S.compose.riskOpen ? "收起风险" : "展开风险") + "</button>" : "") +
      "</div>" +
      (ruleDraft ? '<div class="note warn" style="margin:0 0 10px 0"><b>规则草稿</b>｜模型不可用或已降级，当前仅为单步/低置信度草稿，内容较薄；请检查代理、补充提示词后再确认。</div>' : "") +
      ((plan.requirement_summary || (plan.acceptance_criteria || []).length)
        ? '<div class="note" style="margin:0 0 10px 0"><b>需求摘要</b>：' + esc(plan.requirement_summary || "—") +
          ((plan.acceptance_criteria || []).length ? '<div style="margin-top:4px">验收标准：' +
            esc((plan.acceptance_criteria || []).join("；")) + "</div>" : "") + "</div>" : "") +
      (riskList.length && (S.compose.riskOpen || ruleDraft) ? '<ul class="note" style="margin:0 0 12px 0;padding-left:28px">' +
        riskList.map((r) => "<li>" + esc(r.type) + "：" + esc(r.detail) +
          (r.suggestion ? "（" + esc(r.suggestion) + "）" : "") + "</li>").join("") + "</ul>" : "") +
      steps + checkBox +
      '<div style="margin-top:10px">' + envPrecheckHtml((plan.steps || []).map((st) => st.agent_id).filter(Boolean)) + "</div>" +
      '<div class="row" style="margin-top:12px">' +
      '<button class="btn sm" id="cp-check">校验计划</button>' +
      '<button class="btn primary sm" id="cp-confirm"' + (isClosed ? " disabled" : "") + ">" + (isConfirmed ? ICON.check + "已确认" : ICON.check + "确认并建任务") + "</button>" +
      (isConfirmed ? '<span class="sum">原任务保留；如需调整请复制新草稿</span>' : '<button class="btn ghost sm" id="cp-reject"' + (isConfirmed ? " disabled" : "") + ">拒绝</button>") +
      (p.status !== "confirmed" ? '<button class="btn sm" id="cp-edit-req">返回修改需求</button>' : "") +
      '<button class="btn sm" id="cp-clone">返回修改（复制为新草稿）</button>' +
      '<button class="btn sm" id="cp-regen">重新生成</button>' +
      (p.status !== "voided" ? '<button class="btn ghost sm" id="cp-void">作废当前计划</button>' : "") +
      "</div>" +
      '<div class="note" style="margin-top:8px">返回修改/重新生成/作废均保留旧计划与原任务，不会删除历史记录。</div>' +
      "</div>";
    const parseRef = (v) => {
      if (typeof v === "number" && Number.isInteger(v) && v >= 1) return v;
      const m = /^[sS]?(\d+)$/.exec(String(v == null ? "" : v).trim());
      if (!m) return null;
      const n = parseInt(m[1], 10);
      return n >= 1 ? n : null;
    };
    const collect = () => {
      const stepsIn = [];
      const refMap = {};
      (plan.steps || []).forEach((st, i) => {
        const sel = $('[data-cp-agent="' + i + '"]');
        const ta = $('[data-cp-prompt="' + i + '"]');
        const cb = $('[data-cp-confirm="' + i + '"]');
        const sid = parseRef(st.step_id);
        if (sid != null) {
          refMap[String(st.step_id).trim().toLowerCase()] = sid;
          refMap[String(sid)] = sid;
          refMap["s" + sid] = sid;
        }
        stepsIn.push(Object.assign({}, st, {
          step_id: sid != null ? sid : st.step_id,
          agent_id: sel ? sel.value : st.agent_id,
          prompt: ta ? ta.value : st.prompt,
          human_confirm: cb ? cb.checked : st.human_confirm
        }));
      });
      stepsIn.forEach((st, i) => {
        const deps = (plan.steps || [])[i] && (plan.steps || [])[i].depends_on;
        if (!Array.isArray(deps)) return;
        st.depends_on = deps.map((d) => {
          const n = parseRef(d);
          if (n != null) return n;
          const k = String(d == null ? "" : d).trim().toLowerCase();
          return refMap[k] != null ? refMap[k] : d;
        });
      });
      return stepsIn;
    };
    $$("#cp-plan-box [data-cp-toggle]").forEach((b) => b.addEventListener("click", () => {
      const i = parseInt(b.dataset.cpToggle, 10);
      S.compose.openStep[i] = !S.compose.openStep[i];
      const row = $('[data-cp-promptbox="' + i + '"]');
      if (row) row.hidden = !S.compose.openStep[i];
      b.textContent = S.compose.openStep[i] ? "收起提示词" : "提示词";
    }));
    const rk = $("[data-cp-risks]");
    if (rk) rk.addEventListener("click", () => { S.compose.riskOpen = !S.compose.riskOpen; paintComposePlan(); });
    const chk = $("#cp-check");
    if (chk) chk.addEventListener("click", (e) => withBusy(e.currentTarget, "compose:validate:" + p.id, "校验中…", async () => {
      try {
        const r = await api("/api/plans/" + p.id + "/validate", { method: "POST", body: "{}" });
        S.compose.check = r;
        toast(r.ok ? "校验通过" : "校验未通过", r.ok ? "ok" : "err");
        paintComposePlan();
      } catch (e) { toast(e.message, "err"); }
    }));
    const cf = $("#cp-confirm");
    if (cf) cf.addEventListener("click", (e) => withBusy(e.currentTarget, "compose:confirm:" + p.id, "建任务中…", async () => {
      try {
        const r = await api("/api/plans/" + p.id + "/confirm",
          { method: "POST", body: JSON.stringify({ patch: { steps: collect() } }) });
        if (r.ok) {
          toast(r.job && r.job.status === "preparing" ? "已建任务，正在准备环境" : "已建任务，进入结果工作区");
          S.compose.plan = Object.assign({}, p, { status: "confirmed" });
          closeLayer();
          go("tasks/" + r.job.id);
        } else {
          toast((r.errors || ["校验未通过"]).join("；"), "err");
        }
      } catch (e) { toast(e.message, "err"); }
    }));
    const rj = $("#cp-reject");
    if (rj) rj.addEventListener("click", (e) => withBusy(e.currentTarget, "compose:reject:" + p.id, "拒绝中…", async () => {
      try {
        await api("/api/plans/" + p.id + "/reject", { method: "POST", body: JSON.stringify({ reason: "人工拒绝" }) });
        toast("已拒绝");
        S.compose.plan = Object.assign({}, p, { status: "rejected" });
        paintComposePlan();
        paintComposeEvents();
      } catch (e) { toast(e.message, "err"); }
    }));
    const editReq = $("#cp-edit-req");
    if (editReq) editReq.addEventListener("click", () => {
      const ta = $("#cp-req");
      if (ta) { ta.focus(); ta.scrollIntoView({ block: "center" }); const h = $("#cp-hint"); if (h) h.textContent = "修改需求后点生成计划会创建新计划；旧计划保留"; }
    });
    const cloneBtn = $("#cp-clone");
    if (cloneBtn) cloneBtn.addEventListener("click", (e) => withBusy(e.currentTarget, "compose:clone:" + p.id, "正在复制草稿…", async () => {
      try {
        const r = await api("/api/plans/" + p.id + "/clone", { method: "POST", body: JSON.stringify({}) });
        toast("已复制为新草稿；原计划与原任务保留");
        if (r.plan && r.plan.id) {
          S.compose.loaded = "";
          location.hash = "#/compose?p=" + encodeURIComponent(r.plan.id);
        } else { paintComposePlan(); }
      } catch (e) { toast(e.message, "err"); }
    }));
    const regenBtn = $("#cp-regen");
    if (regenBtn) regenBtn.addEventListener("click", (e) => withBusy(e.currentTarget, "compose:regen:" + p.id, "正在重新生成…", async () => {
      try {
        const r = await api("/api/plans/" + p.id + "/regenerate", { method: "POST", body: JSON.stringify({ mode: "auto" }) });
        toast("已重新生成计划；旧计划与原任务保留");
        if (r.plan && r.plan.id) {
          S.compose.loaded = "";
          location.hash = "#/compose?p=" + encodeURIComponent(r.plan.id);
        } else { paintComposePlan(); }
      } catch (e) { toast(e.message, "err"); }
    }));
    const voidBtn = $("#cp-void");
    if (voidBtn) voidBtn.addEventListener("click", (e) => withBusy(e.currentTarget, "compose:void:" + p.id, "正在作废…", async () => {
      try {
        await api("/api/plans/" + p.id + "/void", { method: "POST", body: JSON.stringify({ reason: "人工作废当前计划" }) });
        toast("当前计划已作废；原任务保留不删除");
        S.compose.plan = Object.assign({}, p, { status: "voided" });
        paintComposePlan();
        paintComposeEvents();
      } catch (e) { toast(e.message, "err"); }
    }));
    const openJobBtn = $("#cp-open-job");
    if (openJobBtn) openJobBtn.addEventListener("click", () => { if (p.job_id) go("tasks/" + p.job_id); });
  }

  async function paintComposeEvents() {
    const host = $("#cp-events");
    if (!host) return;
    if (!S.compose.reqId) { host.innerHTML = '<div class="note">还没有事件</div>'; return; }
    try {
      const r = await api("/api/decision-events?requirement_id=" + S.compose.reqId + "&limit=20");
      const all = r.events || [];
      const cnt = $("#cp-ev-count");
      if (cnt) cnt.textContent = String(all.length);
      if (!all.length) { host.innerHTML = '<div class="note">还没有事件</div>'; return; }
      const shown = S.compose.eventsAll ? all : all.slice(0, 3);
      host.innerHTML = shown.slice().reverse().map((e) =>
        '<div class="ev-row"><span class="mono-sm">' + esc(e.kind) + "</span>" +
        '<span class="mono-sm" style="color:var(--muted)">' + fmtTime(e.at) + "</span></div>").join("") +
        (all.length > 3 ? '<button class="link-btn" id="cp-ev-more" style="margin-top:8px">' +
          (S.compose.eventsAll ? "只看最近 3 条" : "展开全部 " + all.length + " 条") + "</button>" : "");
      const more = $("#cp-ev-more");
      if (more) more.addEventListener("click", () => { S.compose.eventsAll = !S.compose.eventsAll; paintComposeEvents(); });
    } catch (e) { host.innerHTML = '<div class="note">事件读取失败</div>'; }
  }

  // ------------------------------------------------------------------ 提示词
  async function renderPromptsView() {
    const el = $("#view");
    const d = await api("/api/prompts");
    S.prompts = d.prompts || [];
    S.library = d.library || [];
    S.templates = d.templates || [];
    const card = (title, body, tags, id, extra) =>
      '<div class="panel" style="margin-bottom:10px"><div class="phead"><span class="pt">' + esc(title) + "</span>" +
      '<span class="psub">' + esc(tags || "") + "</span><span class=\"spacer\"></span>" +
      (id ? '<button class="icon-btn" data-del="' + esc(id) + '" title="删除">' + ICON.trash + "</button>" : "") + "</div>" +
      '<div class="md" style="max-height:120px;overflow:auto">' + esc(body.slice(0, 700)) + "</div>" +
      '<div class="row" style="margin-top:9px"><button class="btn sm" data-use="' + esc(title) + '">放入调度台</button>' +
      '<button class="btn ghost sm" data-copy="' + esc(title) + '">' + ICON.copy + "复制</button>" + (extra || "") + "</div></div>";

    el.innerHTML = '<div class="grid-main"><div>' +
      '<div class="section-title">我的提示词（' + S.prompts.length + "）</div>" +
      (S.prompts.length ? S.prompts.map((p) => card(p.title, p.body, p.tags, p.id)).join("")
        : '<div class="empty">' + ICON.empty + "<span>还没有保存的提示词</span></div>") +
      '<div class="section-title">内置模板</div>' +
      S.templates.map((t) => card(t.title, t.body, "内置", null)).join("") +
      '<div class="section-title">本地提示词资产（' + S.library.length + "）</div>" +
      (S.library.length ? S.library.map((t) => card(t.title, t.body, t.tags, null)).join("")
        : '<div class="empty">提示词目录为空</div>') +
      "</div>" +
      '<div class="panel" style="position:sticky;top:0"><div class="phead"><span class="pt">新建提示词</span></div>' +
      '<div class="field" style="margin-bottom:10px"><label>标题</label><input class="input" id="p-title" placeholder="例如：周报生成"></div>' +
      '<div class="field" style="margin-bottom:10px"><label>标签</label><input class="input" id="p-tags" placeholder="办公 / 代码 / 分析"></div>' +
      '<div class="field" style="margin-bottom:10px"><label>内容</label><textarea class="textarea" id="p-body" style="min-height:180px" placeholder="写清角色、目标、约束、输出格式"></textarea></div>' +
      '<button class="btn primary" id="p-save" style="width:100%">保存</button></div>' +
      "</div>";

    $("#p-save").addEventListener("click", async () => {
      const title = $("#p-title").value.trim();
      const body = $("#p-body").value.trim();
      if (!title || !body) { toast("标题和内容都要填", "err"); return; }
      try {
        await api("/api/prompts", { method: "POST", body: JSON.stringify({ title, body, tags: $("#p-tags").value }) });
        toast("已保存"); renderPromptsView();
      } catch (e) { toast(e.message, "err"); }
    });
    $$("#view [data-use]").forEach((el) => el.addEventListener("click", () => {
      const all = S.prompts.concat(S.templates, S.library);
      const t = all.find((x) => x.title === el.dataset.use);
      if (!t) return;
      const ta = S.draft.prompt ? S.draft.prompt + "\n\n" : "";
      S.draft.prompt = ta + t.body;
      go("dispatch");
      toast("已放入调度台提示词");
    }));
    $$("#view [data-copy]").forEach((el) => el.addEventListener("click", async () => {
      const all = S.prompts.concat(S.templates, S.library);
      const t = all.find((x) => x.title === el.dataset.copy);
      if (!t) return;
      try { await navigator.clipboard.writeText(t.body); toast("已复制"); } catch (e) { toast("复制失败", "err"); }
    }));
    $$("#view [data-del]").forEach((el) => el.addEventListener("click", async () => {
      try { await api("/api/prompts/" + el.dataset.del, { method: "DELETE" }); toast("已删除"); renderPromptsView(); }
      catch (e) { toast(e.message, "err"); }
    }));
  }

  // ------------------------------------------------------------------ 凭证中心
  async function renderCredentialsView() {
    const el = $("#view");
    if (!S.cred) {
      el.innerHTML = '<div class="empty">' + ICON.empty + "<span>读取凭证清单…</span></div>";
      try { S.cred = (await api("/api/credentials")).credentials; }
      catch (e) { el.innerHTML = '<div class="empty">' + ICON.x + "<span>读取失败：" + esc(e.message) + "</span></div>"; return; }
    }
    await loadCredDefs();
    paintCredentials();
  }

  async function loadCredDefs() {
    try {
      const d = await api("/api/credential-defs");
      S.credDefs = d.defs || [];
      S.defAgents = d.agents || [];
    } catch (e) { S.credDefs = []; }
  }

  // 已配置 + 正在输入的值 => 预测哪些代理的凭证齐了
  function satisfiedKeys() {
    const set = new Set(Object.keys(S.settings.api_keys || {}).filter((k) => S.settings.api_keys[k]));
    $$("#view [data-cred]").forEach((i) => { if (i.value.trim()) set.add(i.dataset.cred); });
    return set;
  }

  function credForecast() {
    const sat = satisfiedKeys();
    let full = 0;
    (S.agents || []).forEach((a) => {
      const req = a.env_required || [];
      if (!req.length || req.every((k) => sat.has(k))) full += 1;
    });
    return full;
  }

  function paintCredentials() {
    const c = S.cred || { items: [] };
    const q = S.credQ.toLowerCase().trim();
    const req = (c.items || []).filter((i) => i.level === "required");
    const opt = (c.items || []).filter((i) => i.level !== "required");
    const filter = (list) => list.filter((i) => {
      if (S.credOnlyMissing && i.configured) return false;
      if (q && !(i.key.toLowerCase().includes(q) || (i.agents || []).some((a) => (a.name + a.zh).toLowerCase().includes(q)))) return false;
      return true;
    });
    const rows = (list) => (list.length ? list.map((i) =>
      '<div class="cred-row" data-row="' + esc(i.key) + '">' +
      '<div class="cr-key"><span class="mono">' + esc(i.key) + "</span>" +
      (i.is_custom ? '<span class="mini">自定义</span>' : "") +
      (i.agent_count >= 5 ? '<span class="mini">常用</span>' : "") + (i.from_env ? '<span class="mini">系统环境</span>' : "") +
      (i.fingerprint ? '<span class="mono-sm" style="color:var(--muted)">' + esc(i.fingerprint) + "</span>" : "") + "</div>" +
      '<div class="cr-mid"><span class="cr-n">' + (i.level === "required" ? "影响 " + i.agent_count + " 个代理" : "可选 " + i.agent_count + " 处") + "</span>" +
      (i.agents.length ? '<button class="mini" data-cred-agents="' + esc(i.key) + '">看是哪些</button>' : "") + "</div>" +
      '<input class="input" data-cred="' + esc(i.key) + '" type="password" autocomplete="off" placeholder="' +
        (i.configured ? (i.from_env ? "已在系统环境变量里，可直接用" : "已配置，留空不改") : "粘贴凭证值") + '">' +
      '<div class="cr-state">' + (i.configured ? '<span class="tag ok">已配置</span>' : '<span class="tag warn">待配置</span>') +
      '<button class="mini" data-cred-test="' + esc(i.key) + '" title="只校验格式，不联网">测试</button>' +
      (i.configured && !i.from_env ? '<button class="icon-btn" data-cred-clear="' + esc(i.key) + '" title="清除">' + ICON.x + "</button>" : "") +
      "</div></div>").join("") : '<div class="empty">' + ICON.empty + "<span>没有匹配项</span></div>");

    const forecast = credForecast();
    const totalReq = c.total_required || req.length;
    const doneReq = req.filter((i) => i.configured).length;

    $("#view").innerHTML =
      '<div class="kpi">' +
      '<div><div class="k-label">需配置凭证</div><div class="k-value">' + totalReq + '<span class="unit">项</span></div>' +
      '<div class="k-sub">另有 ' + Math.max(0, (c.items || []).length - totalReq) + " 项可选配置</div></div>" +
      '<div><div class="k-label">已配置</div><div class="k-value">' + doneReq + '<span class="unit">项</span></div>' +
      '<div class="k-sub">还有 ' + Math.max(0, totalReq - doneReq) + " 项待填</div></div>" +
      '<div><div class="k-label">凭证不卡的代理</div><div class="k-value">' + forecast + '<span class="unit">个</span></div>' +
      '<div class="k-sub">其中 ' + (c.agents_ready || 0) + " 个现在就能调度，共 " + (c.agents_total || 0) + " 个</div></div>" +
      '<div><div class="k-label">影响面最大的</div><div class="k-value" style="font-size:15px;line-height:1.5;padding-top:4px">' +
      esc((req[0] && req[0].key) || "—") + '</div><div class="k-sub">' + ((req[0] && req[0].agent_count) || 0) + " 个代理都靠它</div></div>" +
      "</div>" +
      '<div class="toolbar">' +
      '<input class="input" id="cq" placeholder="搜凭证名或代理名" style="max-width:250px" value="' + esc(S.credQ) + '">' +
      '<label class="row" style="gap:7px;font-size:12px;color:var(--muted);cursor:pointer">' +
      '<span class="switch' + (S.credOnlyMissing ? " on" : "") + '" id="conly"></span>只看未配置</label>' +
      '<span class="spacer"></span>' +
      '<button class="btn sm" id="c-import">批量粘贴 .env</button>' +
      '<button class="btn primary sm" id="c-save">' + ICON.check + "保存全部</button>" +
      "</div>" +
      '<div class="panel' + (S.credImport ? "" : " hide") + '" id="c-import-box" style="margin-bottom:12px">' +
      '<div class="phead"><span class="pt">批量导入</span><span class="psub">直接粘 .env 内容，一行一个，识别后先核对再保存</span></div>' +
      '<textarea class="textarea mono" id="c-text" rows="6" placeholder="OPENAI_API_KEY=sk-...&#10;ANTHROPIC_API_KEY=sk-ant-...&#10;GOOGLE_API_KEY=AIza..."></textarea>' +
      '<div class="row" style="margin-top:9px"><button class="btn primary sm" id="c-parse">解析并填入</button>' +
      '<button class="btn ghost sm" id="c-import-close">收起</button>' +
      '<span class="mono-sm" id="c-parse-tip"></span></div></div>' +
      '<div class="panel"><div class="phead"><span class="pt">必需凭证</span>' +
      '<span class="psub">不填就跑不起来，按影响代理数排序</span></div>' +
      rows(filter(req)) + "</div>" +
      '<details class="fold" id="cred-opt"' + (S.credOptOpen ? " open" : "") + '>' +
      '<summary>可选配置 <span class="gcn">' + filter(opt).length + " 项，留空走默认值</span></summary>" +
      '<div class="fold-body">' + rows(filter(opt)) + "</div></details>" +
      '<div class="panel" style="margin-top:12px"><div class="phead"><span class="pt">自定义凭证</span>' +
      '<span class="psub">给自定义代理和模型接口用，值同样加密保存</span></div>' +
      ((S.credDefs || []).length ? S.credDefs.map(defRow).join("")
        : '<div class="empty">' + ICON.empty + "<span>还没有自定义凭证，自定义代理声明的键名也会自动出现在上面的清单里</span></div>") +
      '<div class="row" style="margin-top:10px"><button class="btn sm" id="cdef-add">' + ICON.plus + "添加凭证定义</button>" +
      '<span class="mono-sm" style="color:var(--muted)">删除定义只删登记，不删已保存的值</span></div></div>';

    bindCredentials();
  }

  function defRow(d) {
    const refs = (d.agents || []).length;
    return '<div class="mp-row" data-def="' + esc(d.name) + '">' +
      '<div class="mp-main"><div class="mp-name"><span class="mono">' + esc(d.name) + "</span>" +
      '<span class="mini">' + (d.kind === "required" ? "必需" : "可选") + "</span>" +
      (d.configured ? '<span class="tag ok">已配置</span>' : '<span class="tag warn">待配置</span>') + "</div>" +
      '<div class="mp-sub">影响 ' + refs + " 个代理" + (d.note ? " · " + esc(d.note) : "") +
      (d.fingerprint ? " · " + esc(d.fingerprint) : "") + "</div></div>" +
      '<div class="mp-state"><button class="mini" data-def-edit="' + esc(d.name) + '">编辑</button>' +
      '<button class="icon-btn" data-def-del="' + esc(d.name) + '" title="删除定义">' + ICON.x + "</button></div></div>";
  }

  function openCredDefForm(d) {
    const editing = !!d;
    const v = d || { name: "", kind: "required", agents: [], note: "" };
    const pick = (S.defAgents || []);
    const chosen = new Set(v.agents || []);
    const body =
      '<div class="grid-2" style="margin-bottom:12px">' +
      '<div class="field"><label>凭证键名</label><input class="input mono" id="cdf-name" value="' + esc(v.name) + '"' +
      (editing ? " disabled" : "") + ' placeholder="MY_AGENT_TOKEN"></div>' +
      '<div class="field"><label>类型</label><select class="input" id="cdf-kind">' +
      '<option value="required"' + (v.kind === "required" ? " selected" : "") + ">必需（不配就跑不起来）</option>" +
      '<option value="optional"' + (v.kind === "optional" ? " selected" : "") + ">可选（有默认值）</option></select></div></div>" +
      '<div class="field" style="margin-bottom:12px"><label>关联代理（影响面，可多选）</label>' +
      '<input class="input" id="cdf-q" placeholder="搜代理名，缩小下面的列表" style="margin-bottom:6px">' +
      '<select class="input" id="cdf-agents" multiple size="7">' +
      pick.map((a) => '<option value="' + esc(a.id) + '"' + (chosen.has(a.id) ? " selected" : "") + ">" +
        esc(a.name) + (a.custom ? "（自定义）" : "") + "</option>").join("") + "</select>" +
      '<div class="mono-sm" style="margin-top:6px;color:var(--muted)">按住 Ctrl/Cmd 多选；代理自己声明的键名不用在这里重复关联</div></div>' +
      '<div class="field"><label>备注</label><input class="input" id="cdf-note" maxlength="200" value="' + esc(v.note) + '" placeholder="给谁用、去哪儿申请"></div>' +
      '<div class="mono-sm" style="margin-top:10px;color:var(--muted)">键名规则：大写字母开头，仅 A-Z 0-9 _，2–48 位；这里只登记名字，值在上面清单里填。</div>';
    showDrawer(editing ? "编辑凭证定义" : "添加自定义凭证", "只登记键名与影响面，不存值",
      body, '<button class="btn ghost" id="cdf-cancel">取消</button>' +
      '<button class="btn primary" id="cdf-save">' + (editing ? "保存" : "添加") + "</button>", "cred-def-form");
    $("#cdf-cancel").addEventListener("click", closeLayer);
    const q = $("#cdf-q");
    if (q) q.addEventListener("input", () => {
      const kw = q.value.trim().toLowerCase();
      Array.from($("#cdf-agents").options).forEach((o) => {
        o.hidden = !!kw && o.text.toLowerCase().indexOf(kw) < 0;
      });
    });
    $("#cdf-save").addEventListener("click", async () => {
      const sel = $("#cdf-agents");
      const agents = Array.from(sel.selectedOptions || []).map((o) => o.value);
      const payload = { kind: $("#cdf-kind").value, agents, note: $("#cdf-note").value.trim() };
      if (!editing) payload.name = $("#cdf-name").value.trim();
      const btn = $("#cdf-save");
      btn.disabled = true;
      try {
        if (editing) await api("/api/credential-defs/" + d.name, { method: "PATCH", body: JSON.stringify(payload) });
        else await api("/api/credential-defs", { method: "POST", body: JSON.stringify(payload) });
        closeLayer();
        toast(editing ? "凭证定义已保存" : "已添加凭证定义");
        await refreshCred();
      } catch (e) { toast(e.message, "err"); btn.disabled = false; }
    });
  }

  async function refreshCred() {
    S.cred = (await api("/api/credentials")).credentials;
    await loadCredDefs();
    await loadAgents();
    await loadOverview(true);
    paintCredentials();
  }

  function deleteCredDef(d) {
    showDrawer("删除凭证定义", d.name,
      '<div class="cap"><div class="cap-k">只会删这条定义</div><div class="cap-t">已保存的凭证值、代理、任务都不动；' +
      (d.configured ? "值仍留在 settings.json 里，需要清除请在上面清单点 ×。" : "现在还没有保存过值。") + "</div></div>" +
      ((d.agents || []).length ? '<div class="cap"><div class="cap-k">仍被引用</div><div class="cap-t">' +
        d.agents.length + " 个代理关联着它，删掉后它们的预检会重新报缺凭证。</div></div>" : ""),
      '<button class="btn ghost" id="cdd-cancel">取消</button><button class="btn danger" id="cdd-ok">删除定义</button>',
      "cred-def-del");
    $("#cdd-cancel").addEventListener("click", closeLayer);
    $("#cdd-ok").addEventListener("click", async () => {
      try {
        await api("/api/credential-defs/" + d.name + "?force=1", { method: "DELETE" });
        closeLayer();
        toast("已删除定义" + (d.configured ? "，值保留" : ""));
        await refreshCred();
      } catch (e) { toast(e.message, "err"); }
    });
  }

  function bindCredentials() {
    const fold = $("#cred-opt");
    if (fold) fold.addEventListener("toggle", () => { S.credOptOpen = fold.open; });
    const cdAdd = $("#cdef-add");
    if (cdAdd) cdAdd.addEventListener("click", () => openCredDefForm(null));
    $$("#view [data-def-edit]").forEach((b) => b.addEventListener("click", () => {
      const d = (S.credDefs || []).find((x) => x.name === b.dataset.defEdit);
      if (d) openCredDefForm(d);
    }));
    $$("#view [data-def-del]").forEach((b) => b.addEventListener("click", () => {
      const d = (S.credDefs || []).find((x) => x.name === b.dataset.defDel);
      if (d) deleteCredDef(d);
    }));
    const cq = $("#cq");
    if (cq) cq.addEventListener("input", () => {
      S.credQ = cq.value;
      const pos = cq.selectionStart;
      paintCredentials();
      const nq = $("#cq"); if (nq) { nq.focus(); try { nq.setSelectionRange(pos, pos); } catch (e) {} }
    });
    const only = $("#conly");
    if (only) only.addEventListener("click", () => { S.credOnlyMissing = !S.credOnlyMissing; paintCredentials(); });
    $$("#view [data-cred]").forEach((el) => el.addEventListener("input", () => {
      const k = el.dataset.cred;
      const tag = el.closest(".cred-row").querySelector(".cr-state .tag");
      if (tag) {
        const filled = !!el.value.trim();
        tag.className = "tag " + (filled || tag.dataset.keep === "1" ? "ok" : "warn");
        tag.textContent = filled ? "待保存" : (tag.dataset.keep === "1" ? "已配置" : "待配置");
      }
      const kv = $(".kpi .k-value");
      if (kv) { const all = $$(".kpi .k-value")[2]; if (all) all.firstChild.textContent = credForecast(); }
    }));
    $$("#view [data-cred-agents]").forEach((b) => b.addEventListener("click", () => {
      const item = (S.cred.items || []).find((x) => x.key === b.dataset.credAgents);
      if (!item) return;
      const body = '<div class="cap"><div class="cap-k">这个凭证管什么</div><div class="cap-t">' +
        esc(item.key) + " 是 " + item.agent_count + " 个代理的必需项；填上之后它们才有机会进入可调度。</div></div>" +
        '<div class="steps">' + item.agents.map((a) =>
          '<div class="cr-row" data-go-agent="' + esc(a.id) + '">' +
          '<div class="s-name">' + esc(a.name) + "</div>" +
          '<div class="s-zh">' + esc(a.zh || "") + "</div></div>").join("") + "</div>";
      showDrawer(item.key, item.agent_count + " 个代理需要它", body, "", "cred-" + item.key);
    }));
    $$("#view [data-cred-clear]").forEach((b) => b.addEventListener("click", async () => {
      try {
        const r = await api("/api/credentials", { method: "POST", body: JSON.stringify({ remove: [b.dataset.credClear] }) });
        S.cred = r.credentials; S.settings = r.settings;
        await loadAgents(); await loadOverview(true);
        toast("已清除 " + b.dataset.credClear); paintCredentials();
      } catch (e) { toast(e.message, "err"); }
    }));
    $$("#view [data-cred-test]").forEach((b) => b.addEventListener("click", () => {
      const key = b.dataset.credTest;
      return withBusy(b, "cred:test:" + key, "校验中", async () => {
        const input = $('[data-cred="' + key + '"]');
        const value = input ? input.value.trim() : "";
        try {
          const r = await api("/api/credentials/test", { method: "POST", body: JSON.stringify({ name: key, value, probe: false }) });
          const res = r.result || {};
          const okTypes = { ok: "格式通过", network: "格式通过，本机连不上服务端", unsupported: "暂不支持自动校验" };
          const badTypes = { empty: "没填值", bad_shape: "格式不对", invalid: "校验未通过" };
          if (res.ok || okTypes[res.error_type]) toast(key + "｜" + (okTypes[res.error_type] || "通过") + (value ? "" : "（用的是已保存值）"), "ok");
          else toast(key + "｜" + (badTypes[res.error_type] || res.message || "未通过"), "err");
        } catch (e) { toast(e.message, "err"); }
      });
    }));
    const imp = $("#c-import");
    if (imp) imp.addEventListener("click", () => {
      S.credImport = !S.credImport;
      const box = $("#c-import-box"); if (box) box.classList.toggle("hide", !S.credImport);
      if (S.credImport) { const t = $("#c-text"); if (t) t.focus(); }
    });
    const ic = $("#c-import-close");
    if (ic) ic.addEventListener("click", () => { S.credImport = false; $("#c-import-box").classList.add("hide"); });
    const parse = $("#c-parse");
    if (parse) parse.addEventListener("click", () => {
      const text = ($("#c-text").value || "");
      const found = {};
      text.split(/\r?\n/).forEach((line) => {
        const m = line.match(/^\s*(?:export\s+)?([A-Za-z][A-Za-z0-9_]{2,})=\s*(.*)$/);
        if (!m) return;
        let v = m[2].trim().replace(/^["']|["']$/g, "").replace(/\s+#.*$/, "");
        if (!v) return;
        found[m[1].toUpperCase()] = v;
      });
      let hit = 0, miss = [];
      Object.keys(found).forEach((k) => {
        const el = $('#view [data-cred="' + k + '"]');
        if (el) { el.value = found[k]; el.dispatchEvent(new Event("input")); hit += 1; }
        else miss.push(k);
      });
      const tip = $("#c-parse-tip");
      if (tip) tip.textContent = "识别 " + Object.keys(found).length + " 项，填入 " + hit + " 项" + (miss.length ? "，清单里没有：" + miss.slice(0, 3).join("、") : "");
      toast(hit ? "已填入 " + hit + " 项，核对后点保存" : "没有识别到可用行", hit ? "ok" : "err");
    });
    const save = $("#c-save");
    if (save) save.addEventListener("click", () => withBusy(save, "cred:save", "保存中…", async () => {
      const values = {};
      $$("#view [data-cred]").forEach((el) => { if (el.value.trim()) values[el.dataset.cred] = el.value.trim(); });
      if (!Object.keys(values).length) { toast("还没有填写新的凭证", "err"); return; }
      try {
        const r = await api("/api/credentials", { method: "POST", body: JSON.stringify({ values }) });
        S.cred = r.credentials; S.settings = r.settings;
        await loadAgents(); await loadOverview(true);
        toast("已保存 " + Object.keys(values).length + " 项凭证");
        paintCredentials();
      } catch (e) { toast(e.message, "err"); }
    }));
    $$("#view [data-go-agent]").forEach((el) => el.addEventListener("click", () => {
      closeLayer(); location.hash = "#/agents?a=" + el.dataset.goAgent;
    }));
  }

  // ------------------------------------------------------------------ 设置
  async function renderSettingsView() {
    try {
      const data = await api("/api/planner/config");
      S.plannerCfg = data.planner;
    } catch (e) { S.plannerCfg = null; }
    await loadProfiles();
    const el = $("#view");
    el.innerHTML = renderSettings();
    bindSettings();
  }

  function renderSettings() {
    const s = S.settings;
    const pl = Object.assign({}, s.planner || {}, S.plannerCfg || {});
    const allReq = Array.from(new Set(S.agents.flatMap((a) => a.env_required || []))).sort();
    const onReq = allReq.filter((k) => (s.api_keys || {})[k]);
    return '<div class="grid-main"><div>' +
      '<div class="panel"><div class="phead"><span class="pt">运行环境</span></div>' +
      '<div class="field" style="margin-bottom:12px"><label>Python 解释器</label><input class="input mono" id="s-python" value="' + esc(s.python_exe || "") + '"></div>' +
      '<div class="grid-2" style="margin-bottom:12px">' +
      '<div class="field"><label>并发 worker</label><input class="input num" id="s-conc" type="number" min="1" max="8" value="' + (s.concurrency || 2) + '"></div>' +
      '<div class="field"><label>默认超时（秒）</label><input class="input num" id="s-timeout" type="number" min="30" value="' + (s.default_timeout || 900) + '"></div></div>' +
      '<div class="field" style="margin-bottom:12px"><label>代理仓库目录</label><input class="input mono" id="s-root" value="' + esc(s.registry_root || "") + '"></div>' +
      '<div class="row" style="margin-bottom:10px"><span>自动准备环境</span><span class="spacer"></span>' +
      '<span class="switch' + (s.auto_prepare_env !== false ? " on" : "") + '" id="s-envauto"></span></div>' +
      '<div class="note" style="margin-bottom:12px">开启后，下发任务时若步骤里的代理缺依赖，会先自动创建环境任务（任务状态「准备」），环境就绪后自动开始执行。' +
      "一键安装 streamlit / gradio 使用上面的 python_exe，服务本身运行使用当前解释器。</div>" +
      '<div class="grid-2" style="margin-bottom:12px">' +
      '<div class="field"><label>环境任务并发上限（1–4）</label><input class="input num" id="s-envconc" type="number" min="1" max="4" value="' +
      (s.env_concurrency ?? 2) + '"></div>' +
      '<div class="field"><label>环境任务超时（秒，30–7200）</label><input class="input num" id="s-envtimeout" type="number" min="30" max="7200" value="' +
      (s.env_timeout_sec ?? 1800) + '"></div></div>' +
      '<div class="grid-2" style="margin-bottom:12px">' +
      '<div class="field"><label>preparing 最长等待（秒，60–7200）</label><input class="input num" id="s-preptimeout" type="number" min="60" max="7200" value="' +
      (s.env_prepare_timeout_sec ?? 600) + '"></div>' +
      '<div class="field"><label>产物导出目录（本地路径，可选）</label><input class="input mono" id="s-exportdir" placeholder="例如 ~/agent-dock-exports" value="' +
      esc(s.artifact_export_dir || "") + '"></div></div>' +
      '<div class="note" style="margin-bottom:12px">preparing 任务超时未就绪会自动失败并写明环节；产物中心与任务工作区的「导出产物到目录 / 导出到目录」会把文件按任务号复制到该目录（未配置时提示先设置）。</div>' +
      '<div class="field" style="margin-bottom:12px"><label>pip 镜像源（可选，留空用默认源）</label>' +
      '<input class="input mono" id="s-pipindex" placeholder="https://pypi.tuna.tsinghua.edu.cn/simple" value="' + esc(s.pip_index_url || "") + '"></div>' +
      '<button class="btn primary" id="s-save">保存并生效</button>' +
      "</div>" +
      '<div class="panel" style="margin-top:12px"><div class="phead"><span class="pt">模型接口</span>' +
      '<span class="psub">OpenAI 兼容 / 本地 Ollama，只存凭证键名</span></div>' +
      (S.profiles.length ? S.profiles.map(profileRow).join("")
        : '<div class="empty">' + ICON.empty + "<span>还没有模型接口，先添加一个</span></div>") +
      '<div class="row" style="margin-top:10px"><button class="btn sm" id="mp-add">' + ICON.plus + "添加接口</button>" +
      '<span class="mono-sm" style="color:var(--muted)">测试只回连通性与错误类型，不回显 Key</span></div></div>' +
      '<details class="fold" id="set-adv" style="margin-top:12px"' + (S.settingsAdv ? " open" : "") + ">" +
      '<summary>高级设置 <span class="gcn">提示词目录 · PM 规划模型 · 目录快捷打开</span></summary>' +
      '<div class="fold-body">' +
      '<div class="panel" style="border:none;padding:0"><div class="phead"><span class="pt">提示词资产</span></div>' +
      '<div class="field" style="margin-bottom:12px"><label>提示词资产目录</label><input class="input mono" id="s-plib" value="' + esc(s.prompt_lib_dir || "") + '"></div></div>' +
      '<div class="divider"></div>' +
      '<div class="phead"><span class="pt">PM 规划模型</span>' +
      '<span class="psub">选一个模型接口；关掉也能用规则召回 + 人工选择</span></div>' +
      '<div class="row" style="margin-bottom:12px"><span>启用模型规划</span><span class="spacer"></span>' +
      '<span class="switch' + (pl.enabled ? " on" : "") + '" id="s-pl-on"></span></div>' +
      '<div class="field" style="margin-bottom:12px"><label>用哪个模型接口</label>' +
      '<select class="input" id="s-pl-profile">' +
      '<option value="">不使用接口（只用规则）</option>' +
      S.profiles.map((p) => '<option value="' + esc(p.id) + '"' +
        ((pl.profile_id === p.id || (!pl.profile_id && p.is_default)) ? " selected" : "") + ">" +
        esc(p.name + " · " + p.model) + "</option>").join("") +
      "</select></div>" +
      '<div class="sum"><span>接口 <b>' + esc((pl.profile && pl.profile.name) || "未指定") + "</b></span>" +
      '<span class="sep"></span><span>凭证 <b>' + (pl.key_ready ? "已配置" : "未配置") + "</b></span>" +
      '<span class="sep"></span><span>额度 <b>' +
      (pl.rate_limit ? (pl.rate_used || 0) + "/" + pl.rate_limit + " 本小时" : "不限") + "</b></span>" +
      '<span class="spacer"></span><button class="btn sm" id="s-pl-save">保存规划配置</button></div>' +
      '<details class="fold" id="s-pl-adv" style="margin-top:8px"' + (S.plannerAdv ? " open" : "") + '><summary>高级：旧版字段 <span class="gcn">没有 profile 时才生效</span></summary>' +
      '<div class="fold-body">' +
      '<div class="field" style="margin-bottom:12px"><label>接口地址（Chat Completions 风格）</label>' +
      '<input class="input mono" id="s-pl-endpoint" value="' + esc(pl.endpoint || "") + '"></div>' +
      '<div class="grid-2" style="margin-bottom:12px">' +
      '<div class="field"><label>模型</label><input class="input mono" id="s-pl-model" value="' + esc(pl.model || "") + '"></div>' +
      '<div class="field"><label>取用哪个凭证</label><input class="input mono" id="s-pl-env" value="' + esc(pl.credential_env || "") + '"></div></div>' +
      '<div class="grid-2">' +
      '<div class="field"><label>超时（秒）</label><input class="input num" id="s-pl-timeout" type="number" min="5" value="' + (pl.timeout || 30) + '"></div>' +
      '<div class="field"><label>温度</label><input class="input num" id="s-pl-temp" type="number" step="0.1" min="0" max="2" value="' + (pl.temperature || 0.2) + '"></div></div>' +
      "</div></details>" +
      '<div class="divider"></div>' +
      '<div class="row"><button class="btn sm" data-open-path=".">' + ICON.folder + "打开项目目录</button>" +
      '<button class="btn sm" data-open-path="data">' + ICON.folder + "打开数据目录</button></div>" +
      "</div></details>" +
      '<div class="panel" style="margin-top:12px"><div class="phead"><span class="pt">凭证</span>' +
      '<span class="psub">已挪到独立的凭证中心，支持批量粘贴</span></div>' +
      '<div class="sum"><span>必需凭证 <b>' + onReq.length + "</b>/" + allReq.length + " 已配置</span>" +
      '<span class="spacer"></span><button class="link-btn" id="s-go-cred">打开凭证中心</button></div></div>' +
      "</div>" +
      '<div><div class="panel"><div class="phead"><span class="pt">运行时</span>' +
      '<span class="psub">streamlit 是大部分代理的运行时</span></div>' +
      envRow("streamlit", "streamlit 代理运行时") +
      envRow("gradio", "gradio 界面运行时") +
      '<div class="divider"></div>' +
      '<div class="sum"><span>Python <b>' + (s.python_ok ? "可用" : "无效") + "</b></span><span class=\"sep\"></span>" +
      "<span>npm <b>" + (s.npm_ok ? "可用" : "未装") + "</b></span><span class=\"sep\"></span>" +
      "<span>代理 <b>" + S.agents.length + "</b></span></div>" +
      '<div class="divider"></div>' +
      '<div class="sum"><span>环境任务 活跃 <b>' +
      (((S.overview && S.overview.env_tasks && S.overview.env_tasks.active) || 0)) +
      "</b></span><span class=\"spacer\"></span><button class=\"link-btn\" id=\"s-env-tasks\">查看环境任务</button></div>" +
      '<div class="divider"></div>' +
      '<div class="row"><button class="btn ghost sm" id="s-selfcheck">' + ICON.play + "运行链路自检</button>" +
      '<span class="mono-sm" style="color:var(--muted)">建一条自检任务并打开工作区</span></div>' +
      '<div class="divider"></div>' +
      '<div class="row"><button class="btn ghost sm" id="s-bundle-export">' + ICON.doc + "导出配置包</button>" +
      '<button class="btn ghost sm" id="s-bundle-import">导入配置包</button>' +
      '<input type="file" id="s-bundle-file" accept=".zip,application/zip" style="display:none">' +
      '<span class="mono-sm" style="color:var(--muted)">仅模板/元数据/说明，不含凭证</span></div></div>' +
      '<div class="panel" style="margin-top:12px"><div class="phead"><span class="pt">外观</span></div>' +
      '<div class="row"><span>主题</span><span class="spacer"></span><button class="btn sm" id="s-theme">切换明暗</button></div></div>' +
      "</div></div>";
  }

  function envRow(pkg, label) {
    const env = (S.overview && S.overview.env) || {};
    const installed = !!env[pkg];
    return '<div class="row" style="margin-bottom:8px"><span class="mono-sm" style="width:88px;flex:none;color:var(--text2)">' + pkg + "</span>" +
      '<span style="flex:1;color:var(--muted)">' + esc(label) + "</span>" +
      (installed ? '<span class="tag ok">已安装</span>'
        : '<button class="btn sm" data-install="' + pkg + '">一键安装</button>') + "</div>";
  }

  async function installEnv(pkg) {
    let task;
    try { task = (await api("/api/env/install", { method: "POST", body: JSON.stringify({ pkg }) })).task; }
    catch (e) { toast(e.message, "err"); return; }
    showDrawer("安装 " + pkg, "pip install " + pkg, '<div class="log logbox" id="envlog">等待输出…</div>', "", "env-" + task.id);
    const step = async () => {
      if (S.drawer !== "env-" + task.id) return;
      try {
        const r = await api("/api/env/log?id=" + task.id);
        const box = $("#envlog");
        if (box) { box.textContent = r.text; box.scrollTop = box.scrollHeight; }
        if (r.task.status === "running") {
          S.logTimer = setTimeout(step, 1500);
        } else {
          toast(r.task.status === "success" ? pkg + " 安装完成" : "安装失败：" + (r.task.error || ""),
            r.task.status === "success" ? "ok" : "err");
          await loadAgents();
          await loadOverview(true);
          if (S.view === "settings") { const el = $("#view"); el.innerHTML = renderSettings(); bindSettings(); }
        }
      } catch (e) { S.logTimer = setTimeout(step, 3000); }
    };
    step();
  }

  function profileRow(p) {
    const ready = p.provider === "ollama" ? true : p.credential_configured;
    return '<div class="mp-row" data-mp="' + esc(p.id) + '">' +
      '<div class="mp-main"><div class="mp-name"><span class="mono">' + esc(p.name) + "</span>" +
      (p.is_default ? '<span class="mini">默认</span>' : "") +
      (p.enabled ? "" : '<span class="mini">已禁用</span>') + "</div>" +
      '<div class="mp-sub">' + esc(p.provider_cn) + " · " + esc(p.model) + " · " + esc(p.base_url) +
      (p.rate_limit
        ? " · 限额 " + p.rate_limit + "/时" + (p.rate_used ? "（已用 " + p.rate_used + "）" : "")
        : " · 不限流") + "</div></div>" +
      '<div class="mp-state">' +
      (ready ? '<span class="tag ok">凭证齐</span>' : '<span class="tag warn">缺 ' + esc(p.credential_env || "凭证") + "</span>") +
      '<button class="mini" data-mp-test="' + esc(p.id) + '">测试</button>' +
      '<button class="mini" data-mp-edit="' + esc(p.id) + '">编辑</button>' +
      (p.is_default ? "" : '<button class="mini" data-mp-default="' + esc(p.id) + '">设为默认</button>') +
      '<button class="icon-btn" data-mp-del="' + esc(p.id) + '" title="删除">' + ICON.x + "</button>" +
      "</div></div>";
  }

  const PROBE_CN = { ok: "连通正常", auth: "凭证未配置或被拒", network: "连不上服务端",
    model: "模型名或地址不对", timeout: "超时/被限流", config: "配置不完整", skipped: "只做了配置校验" };

  function openProfileForm(p) {
    const editing = !!p;
    const v = p || { name: "", provider: "openai_compatible", base_url: "", model: "",
      credential_env: "", timeout_sec: 30, temperature: 0.2, max_tokens: 1600,
      rate_limit_per_hour: 30, enabled: true, is_default: !S.profiles.length };
    const body =
      '<div class="grid-2" style="margin-bottom:12px">' +
      '<div class="field"><label>名称</label><input class="input" id="pf-name" value="' + esc(v.name) + '" placeholder="DeepSeek 官方"></div>' +
      '<div class="field"><label>类型</label><select class="input" id="pf-provider">' +
      '<option value="openai_compatible"' + (v.provider === "openai_compatible" ? " selected" : "") + ">OpenAI 兼容</option>" +
      '<option value="ollama"' + (v.provider === "ollama" ? " selected" : "") + ">本地 Ollama</option></select></div></div>" +
      '<div class="field" style="margin-bottom:12px"><label>接口地址</label>' +
      '<input class="input mono" id="pf-url" value="' + esc(v.base_url) + '" placeholder="https://api.deepseek.com/v1"></div>' +
      '<div class="grid-2" style="margin-bottom:12px">' +
      '<div class="field"><label>模型</label><input class="input mono" id="pf-model" value="' + esc(v.model) + '" placeholder="deepseek-chat"></div>' +
      '<div class="field"><label>凭证键名（只填名字）</label><input class="input mono" id="pf-env" value="' + esc(v.credential_env) + '" placeholder="DEEPSEEK_API_KEY"></div></div>' +
      '<div class="grid-2" style="margin-bottom:12px">' +
      '<div class="field"><label>超时（秒）</label><input class="input num" id="pf-timeout" type="number" min="5" max="300" value="' + (v.timeout_sec ?? 30) + '"></div>' +
      '<div class="field"><label>温度</label><input class="input num" id="pf-temp" type="number" step="0.1" min="0" max="2" value="' + (v.temperature != null ? v.temperature : 0.2) + '"></div></div>' +
      '<div class="grid-2" style="margin-bottom:12px">' +
      '<div class="field"><label>最大输出 tokens</label><input class="input num" id="pf-max" type="number" min="0" value="' + (v.max_tokens || 0) + '"></div>' +
      '<div class="field"><label>每小时调用上限</label><input class="input num" id="pf-rate" type="number" min="0" value="' + (v.rate_limit_per_hour || 0) + '"></div></div>' +
      '<div class="trust"><div class="row"><span>启用这个接口</span><span class="spacer"></span>' +
      '<span class="switch' + (v.enabled ? " on" : "") + '" id="pf-enabled"></span></div>' +
      '<div class="row" style="margin-top:8px"><span>设为默认接口</span><span class="spacer"></span>' +
      '<span class="switch' + (v.is_default ? " on" : "") + '" id="pf-default"></span></div>' +
      '<div class="mono-sm" style="margin-top:8px;color:var(--muted)">地址只允许 http(s)，凭证只存键名；模型 Key 不会注入代理子进程。</div></div>';
    showDrawer(editing ? "编辑模型接口" : "添加模型接口", "只登记地址与凭证键名，不存值",
      body, '<button class="btn ghost" id="pf-cancel">取消</button>' +
      '<button class="btn primary" id="pf-save">' + (editing ? "保存" : "添加") + "</button>", "profile-form");
    $("#pf-provider").addEventListener("change", () => {
      const ollama = $("#pf-provider").value === "ollama";
      const env = $("#pf-env");
      env.disabled = ollama;
      if (ollama) env.value = "";
      env.placeholder = ollama ? "本地 Ollama 不需要凭证" : "DEEPSEEK_API_KEY";
    });
    $("#pf-enabled").addEventListener("click", (e) => e.currentTarget.classList.toggle("on"));
    $("#pf-default").addEventListener("click", (e) => e.currentTarget.classList.toggle("on"));
    $("#pf-cancel").addEventListener("click", closeLayer);
    $("#pf-save").addEventListener("click", (e) => withBusy(e.currentTarget,
      "profile:save:" + (editing ? p.id : "new"), "保存中…", async () => {
      const payload = {
        name: $("#pf-name").value.trim(),
        provider: $("#pf-provider").value,
        base_url: $("#pf-url").value.trim(),
        model: $("#pf-model").value.trim(),
        credential_env: $("#pf-env").value.trim(),
        timeout_sec: parseInt($("#pf-timeout").value, 10),
        temperature: parseFloat($("#pf-temp").value),
        max_tokens: parseInt($("#pf-max").value, 10) || 0,
        rate_limit_per_hour: parseInt($("#pf-rate").value, 10) || 0,
        enabled: $("#pf-enabled").classList.contains("on"),
        is_default: $("#pf-default").classList.contains("on")
      };
      try {
        if (editing) await api("/api/model-profiles/" + p.id, { method: "PATCH", body: JSON.stringify(payload) });
        else await api("/api/model-profiles", { method: "POST", body: JSON.stringify(payload) });
        closeLayer();
        toast(editing ? "接口已保存" : "接口已添加");
        S.settings = (await api("/api/settings")).settings;
        await renderSettingsView();
      } catch (e) { toast(e.message, "err"); }
    }));
  }

  function deleteProfile(p) {
    showDrawer("删除模型接口", p.name,
      '<div class="cap"><div class="cap-k">会删什么</div><div class="cap-t">只删这条接口配置；已保存的凭证值、任务与代理都不动。' +
      (p.is_default ? "它是当前默认接口，删完需要重新指定一个。" : "") + "</div></div>",
      '<button class="btn ghost" id="dp-cancel">取消</button><button class="btn danger" id="dp-ok">删除接口</button>',
      "profile-del");
    $("#dp-cancel").addEventListener("click", closeLayer);
    $("#dp-ok").addEventListener("click", async () => {
      try {
        const r = await api("/api/model-profiles/" + p.id, { method: "DELETE" });
        closeLayer();
        toast(r.deleted && r.deleted.hint ? r.deleted.hint : "已删除接口");
        S.settings = (await api("/api/settings")).settings;
        await renderSettingsView();
      } catch (e) { toast(e.message, "err"); }
    });
  }

  function bindSettings() {
    const mpAdd = $("#mp-add");
    if (mpAdd) mpAdd.addEventListener("click", () => openProfileForm(null));
    $$("#view [data-mp-edit]").forEach((b) => b.addEventListener("click", () => {
      const p = (S.profiles || []).find((x) => x.id === b.dataset.mpEdit);
      if (p) openProfileForm(p);
    }));
    $$("#view [data-mp-del]").forEach((b) => b.addEventListener("click", () => {
      const p = (S.profiles || []).find((x) => x.id === b.dataset.mpDel);
      if (p) deleteProfile(p);
    }));
    $$("#view [data-mp-default]").forEach((b) => b.addEventListener("click", () => withBusy(b,
      "profile:default:" + b.dataset.mpDefault, "设置中…", async () => {
      try {
        await api("/api/model-profiles/" + b.dataset.mpDefault + "/default", { method: "POST", body: "{}" });
        toast("已设为默认接口");
        S.settings = (await api("/api/settings")).settings;
        await renderSettingsView();
      } catch (e) { toast(e.message, "err"); }
    })));
    $$("#view [data-mp-test]").forEach((b) => b.addEventListener("click", () => withBusy(b,
      "profile:test:" + b.dataset.mpTest, "测试中", async () => {
      try {
        const r = await api("/api/model-profiles/" + b.dataset.mpTest + "/test",
          { method: "POST", body: JSON.stringify({ probe: true }) });
        const head = r.reachable ? "可连通" : "未连通";
        const detail = (PROBE_CN[r.error_type] || r.error_type || "") +
          (r.latency_ms != null ? " · " + r.latency_ms + "ms" : "");
        toast(head + "：" + detail, r.reachable ? "ok" : "err");
      } catch (e) { toast(e.message, "err"); }
    })));
    const bundleExport = $("#s-bundle-export");
    if (bundleExport) bundleExport.addEventListener("click", () => window.open("/api/export/bundle", "_blank"));
    const bundleImport = $("#s-bundle-import");
    const bundleFile = $("#s-bundle-file");
    if (bundleImport && bundleFile) {
      bundleImport.addEventListener("click", () => bundleFile.click());
      bundleFile.addEventListener("change", () => {
        const f = bundleFile.files && bundleFile.files[0];
        if (!f) return;
        withBusy(bundleImport, "settings:bundle-import", "导入中…", async () => {
          try {
            const b64 = await new Promise((resolve, reject) => {
              const rd = new FileReader();
              rd.onload = () => resolve(String(rd.result || "").split(",").pop());
              rd.onerror = () => reject(new Error("读取文件失败"));
              rd.readAsDataURL(f);
            });
            const r = await api("/api/import/bundle", {
              method: "POST",
              body: JSON.stringify({ bundle_base64: b64, force: false })
            });
            const conflicts = (r.conflicts && ((r.conflicts.overrides || []).length + (r.conflicts.descriptions_zh || []).length + (r.conflicts.workflow_templates || []).length)) || 0;
            toast("已导入：模板 " + ((r.workflow_templates || {}).imported || []).length + "，说明 " + ((r.descriptions_zh || {}).imported || []).length +
              (conflicts ? "，跳过冲突 " + conflicts : ""));
          } catch (e) { toast(e.message, "err"); }
          finally { bundleFile.value = ""; }
        });
      });
    }
    $("#s-save").addEventListener("click", (e) => withBusy(e.currentTarget, "settings:save", "保存中…", async () => {
      try {
        const r = await api("/api/settings", {
          method: "POST",
          body: JSON.stringify({
            python_exe: $("#s-python").value,
            concurrency: parseInt($("#s-conc").value, 10),
            default_timeout: parseInt($("#s-timeout").value, 10),
            registry_root: $("#s-root").value,
            prompt_lib_dir: $("#s-plib").value,
            auto_prepare_env: $("#s-envauto").classList.contains("on"),
            env_concurrency: parseInt($("#s-envconc").value, 10),
            env_timeout_sec: parseInt($("#s-envtimeout").value, 10),
            env_prepare_timeout_sec: parseInt($("#s-preptimeout").value, 10),
            artifact_export_dir: $("#s-exportdir").value.trim(),
            pip_index_url: $("#s-pipindex").value.trim()
          })
        });
        S.settings = r.settings;
        toast("已保存");
      } catch (e) { toast(e.message, "err"); }
    }));
    const envAuto = $("#s-envauto");
    if (envAuto) envAuto.addEventListener("click", () => envAuto.classList.toggle("on"));
    const envTasksBtn = $("#s-env-tasks");
    if (envTasksBtn) envTasksBtn.addEventListener("click", () => openEnvTasks());
    $("#s-go-cred").addEventListener("click", () => go("credentials"));
    const self = $("#s-selfcheck");
    if (self) self.addEventListener("click", (e) => withBusy(e.currentTarget, "settings:selfcheck", "自检启动中…", async () => {
      try {
        const r = await api("/api/jobs", {
          method: "POST",
          body: JSON.stringify({ name: "运行链路自检", prompt: "中台自检：确认排队、执行、日志、链式接力是否通畅",
            steps: [{ agent_id: "hub-selfcheck" }] })
        });
        toast("已建自检任务");
        await loadSideTasks();
        go("tasks/" + r.job.id);
      } catch (e) {
        toast(e.message, "err");
      }
    }));
    const adv = $("#set-adv");
    if (adv) adv.addEventListener("toggle", () => { S.settingsAdv = adv.open; });
    const plOn = $("#s-pl-on");
    if (plOn) plOn.addEventListener("click", () => plOn.classList.toggle("on"));
    const plSave = $("#s-pl-save");
    if (plSave) plSave.addEventListener("click", (e) => withBusy(e.currentTarget, "settings:planner", "保存中…", async () => {
      const payload = {
        enabled: $("#s-pl-on").classList.contains("on"),
        profile_id: ($("#s-pl-profile") || {}).value || ""
      };
      const advOpen = $("#s-pl-adv") && $("#s-pl-adv").open;
      if (advOpen) {
        payload.endpoint = $("#s-pl-endpoint").value.trim();
        payload.model = $("#s-pl-model").value.trim();
        payload.credential_env = $("#s-pl-env").value.trim();
        payload.timeout = parseInt($("#s-pl-timeout").value, 10);
        payload.temperature = parseFloat($("#s-pl-temp").value);
      }
      try {
        const r = await api("/api/planner/config", { method: "PUT", body: JSON.stringify(payload) });
        S.plannerCfg = r.planner;
        S.settings = Object.assign({}, S.settings, { planner: r.planner });
        toast("规划配置已保存");
        await renderSettingsView();
      } catch (e) { toast(e.message, "err"); }
    }));
    const plAdv = $("#s-pl-adv");
    if (plAdv) plAdv.addEventListener("toggle", () => { S.plannerAdv = plAdv.open; });
    $$("#view [data-open-path]").forEach((el) => el.addEventListener("click", () => {
      api("/api/open", { method: "POST", body: JSON.stringify({ path: el.dataset.openPath }) }).catch((e) => toast(e.message, "err"));
    }));
    $$("#view [data-install]").forEach((el) => el.addEventListener("click", () => installEnv(el.dataset.install)));
    $("#s-theme").addEventListener("click", toggleTheme);
  }

  // ------------------------------------------------------------------ 环境任务
  function envStagesHtml(t) {
    const stages = Array.isArray(t.stages) ? t.stages : [];
    if (!stages.length) return "";
    return '<div class="env-stages">' + stages.map((st) =>
      '<span class="env-stage ' + esc(st.state || "") + '">' + esc(st.label || st.key || "") + "</span>").join("") + "</div>";
  }

  function envProgressHtml(t) {
    const pct = Number(t.percent != null ? t.percent : ((Number(t.progress_total || 0) ? Math.round(Number(t.progress_current || 0) / Number(t.progress_total || 1) * 100) : (t.status === "success" ? 100 : 0))));
    return '<div class="env-progress"><div class="env-bar"><span style="width:' + Math.max(0, Math.min(100, pct)) + '%"></span></div>' +
      '<span class="mono-sm">' + Math.max(0, Math.min(100, pct)) + "%" +
      (t.elapsed_sec != null ? " · 已用 " + fmtDur(t.elapsed_sec) : "") + "</span></div>";
  }

  function envTaskInfoHtml(t) {
    const total = Number(t.progress_total || 0), cur = Number(t.progress_current || 0);
    return esc(t.agent_name || t.agent_id || "") + " · " + esc(ENV_STATUS_CN[t.status] || t.status) +
      (t.stage || t.stage_cn ? " · " + esc(t.stage_cn || ENV_STAGE_CN[t.stage] || t.stage) : "") +
      (total ? " · 进度 " + cur + "/" + total : "") +
      (t.percent != null ? "（" + t.percent + "%）" : "") +
      (t.progress_detail ? " · " + esc(t.progress_detail) : "") +
      (t.error_message ? " · " + esc((t.error_type ? t.error_type + "：" : "") + t.error_message) : "") +
      " · #" + esc(String(t.id).slice(0, 8)) +
      ' <button class="link-btn" id="ws-envlog" data-envlog="' + esc(t.id) + '">查看日志</button>';
  }

  function envTaskRowsHtml(tasks) {
    if (!tasks.length) return '<div class="empty">' + ICON.empty + "<span>还没有环境任务</span></div>";
    return tasks.map((t) => {
      const total = Number(t.progress_total || 0), cur = Number(t.progress_current || 0);
      const pct = Number(t.percent != null ? t.percent : (total ? Math.min(100, Math.round((cur / total) * 100)) : (t.status === "success" ? 100 : 0)));
      return '<div class="env-row" data-envrow="' + esc(t.id) + '">' +
        '<div class="row" style="gap:8px;align-items:center">' +
        '<span class="ws-agent">' + esc(t.agent_name || t.agent_id) + "</span>" + statusBadge(t.status) +
        (Number(t.is_test) === 1 ? '<span class="tag ghost">测试</span>' : "") +
        '<span class="mono-sm" style="color:var(--muted)">' + esc(t.stage_cn || ENV_STAGE_CN[t.stage] || t.stage || "") + "</span>" +
        (total ? '<span class="mono-sm" style="color:var(--muted)">' + cur + "/" + total + "</span>" : "") +
        '<span class="spacer"></span>' +
        '<button class="btn xs" data-envdetail="' + esc(t.id) + '">详情</button>' +
        '<button class="link-btn" data-envlog="' + esc(t.id) + '">日志</button>' +
        (t.live ? '<button class="link-btn" data-envcancel="' + esc(t.id) + '">取消</button>'
          : '<button class="link-btn" data-envretry="' + esc(t.id) + '">重试</button>') +
        "</div>" +
        '<div class="env-bar"><span style="width:' + Math.max(0, Math.min(100, pct)) + '%;background:' +
        (t.status === "failed" || t.status === "interrupted" ? "var(--danger,#d04a4a)" : "var(--accent)") + '"></span></div>' +
        envStagesHtml(t) +
        '<div class="mono-sm" style="color:var(--muted)">' + pct + "%" +
        (t.elapsed_sec != null ? " · 已用 " + fmtDur(t.elapsed_sec) : "") +
        (t.progress_detail ? " · " + esc(t.progress_detail) : "") + "</div>" +
        '<div class="mono-sm" style="color:var(--muted);margin-top:2px">#' + esc(t.id) + " · " + esc(t.created_by || "手动") +
        " · " + fmtTime(t.created_at) + (t.batch_id ? " · 批次 " + esc(t.batch_id) : "") + "</div>" +
        (t.error_message ? '<div class="note ' + (t.status === "failed" || t.status === "interrupted" ? "err" : "warn") +
          '" style="margin-top:6px">' + esc(t.error_type || "") + "：" + esc(t.error_message) + "</div>" : "") +
        "</div>";
    }).join("");
  }

  function envSummaryHtml(sum, withRetry) {
    const s = sum || {};
    return '<div class="sum"><span>排队 <b>' + (s.queued || 0) + '</b></span><span class="sep"></span>' +
      "<span>运行 <b>" + (s.running || 0) + '</b></span><span class="sep"></span>' +
      "<span>已就绪 <b>" + (s.success || 0) + '</b></span><span class="sep"></span>' +
      "<span>失败 <b>" + (s.failed || 0) + '</b></span><span class="sep"></span>' +
      "<span>中断 <b>" + (s.interrupted || 0) + "</b></span>" +
      (withRetry && (s.interrupted || 0) ? '<span class="spacer"></span><button class="link-btn" id="env-retry-interrupted">重试全部中断</button>' : "") +
      "</div>" +
      '<div class="note" style="margin:8px 0">并发上限 ' + esc(String((S.settings || {}).env_concurrency ?? 2)) +
      " · 超时 " + esc(String((S.settings || {}).env_timeout_sec ?? 1800)) +
      " 秒 · preparing 超时 " + esc(String((S.settings || {}).env_prepare_timeout_sec ?? 600)) +
      " 秒 · 每个代理一个独立环境，同一代理同时只跑一个环境任务。</div>";
  }

  function envTasksHtml(tasks, sum) {
    return envSummaryHtml(sum, true) + '<div style="margin-top:10px">' + envTaskRowsHtml(tasks) + "</div>";
  }

  function bindEnvTaskRows(root) {
    $$("[data-envdetail]", root).forEach((b) => b.addEventListener("click", (e) => {
      e.stopPropagation();
      openEnvDetail(b.dataset.envdetail);
    }));
    $$("[data-envrow]", root).forEach((row) => row.addEventListener("click", (e) => {
      if (e.target.closest("button,a,input")) return;
      openEnvDetail(row.dataset.envrow);
    }));
    $$("[data-envlog]", root).forEach((b) => b.addEventListener("click", (e) => {
      e.stopPropagation();
      openEnvLog(b.dataset.envlog);
    }));
    $$("[data-envretry]", root).forEach((b) => b.addEventListener("click", () => withBusy(b,
      "env:retry:" + b.dataset.envretry, "排队中…", async () => {
      try {
        await api("/api/env/tasks/" + b.dataset.envretry + "/retry", { method: "POST", body: "{}" });
        toast("已重试");
        await refreshEnvTasksBody();
      } catch (e) { toast(e.message, "err"); }
    })));
    $$("[data-envcancel]", root).forEach((b) => b.addEventListener("click", () => withBusy(b,
      "env:cancel:" + b.dataset.envcancel, "取消中…", async () => {
      try {
        await api("/api/env/tasks/" + b.dataset.envcancel + "/cancel", { method: "POST", body: "{}" });
        toast("已取消");
        await refreshEnvTasksBody();
      } catch (e) { toast(e.message, "err"); }
    })));
    const ri = $("#env-retry-interrupted", root);
    if (ri) ri.addEventListener("click", () => withBusy(ri, "env:retry-interrupted", "提交中…", async () => {
      try {
        const r = await api("/api/env/tasks/retry-interrupted", { method: "POST", body: "{}" });
        toast("已重试 " + (r.count || 0) + " 个中断任务");
        await refreshEnvTasksBody();
      } catch (e) { toast(e.message, "err"); }
    }));
    const rf = $("#env-retry-failed", root);
    if (rf) rf.addEventListener("click", () => withBusy(rf, "env:retry-failed", "提交中…", async () => {
      try {
        const r = await api("/api/env/tasks/retry-failed", { method: "POST", body: "{}" });
        toast("已批量重试 " + (r.count || 0) + " 个失败环境任务");
        await refreshEnvTasksBody();
      } catch (e) { toast(e.message, "err"); }
    }));
  }

  async function refreshEnvTasksBody() {
    if (S.drawer === "env-tasks") {
      let r;
      try { r = await api("/api/env/tasks?limit=60&include_test=" + (S.envShowTest ? "1" : "0")); }
      catch (e) {
        const b = $("#env-task-body");
        if (b) b.innerHTML = '<div class="note err">读取失败：' + esc(e.message) + "</div>";
      }
      if (r && S.drawer === "env-tasks") {
        S.envTasks = r.tasks || [];
        S.envSummary = r.summary || {};
        const body = $("#env-task-body");
        if (body) {
          body.innerHTML = envTasksHtml(S.envTasks, S.envSummary);
          bindEnvTaskRows(body);
        }
      }
    }
    if (S.view === "env") await loadEnvPageData(false);
  }

  function openEnvTasks() {
    showDrawer("环境任务", "独立环境与依赖安装", '<div id="env-task-body"><div class="empty">加载中…</div></div>', "", "env-tasks");
    S.envTimer = setInterval(() => { if (S.drawer === "env-tasks") refreshEnvTasksBody(); }, 2500);
    refreshEnvTasksBody();
  }

  function renderEnvView() {
    const el = $("#view");
    const tabs = [["all", "全部"], ["running", "运行中"], ["queued", "排队"], ["success", "成功"], ["failed", "失败"]];
    el.innerHTML =
      '<div class="toolbar env-toolbar"><div class="seg" id="env-page-tabs" role="group" aria-label="环境任务状态筛选">' +
      tabs.map(([k, n]) => '<button type="button" class="seg-btn' + (S.envPageStatus === k ? " on" : "") + '" data-es="' + k + '" aria-pressed="' + (S.envPageStatus === k ? "true" : "false") + '">' + n + "</button>").join("") +
      '</div><span class="spacer"></span>' +
      '<input class="input" id="env-page-q" placeholder="筛选代理名 / 任务号" style="width:170px" value="' + esc(S.envPageQ) + '">' +
      switchHtml("env-show-test", S.envShowTest, "显示测试/验收", "关闭=隐藏测试/验收环境任务；开启=显示") +
      '<span class="switch-hint" id="env-show-test-state">' + (S.envShowTest ? "开启：显示中" : "关闭：已隐藏") + "</span>" +
      '<button class="btn primary sm" id="env-page-new">' + ICON.plus + "新建环境</button>" +
      '<button class="btn sm" id="env-page-retry-failed">批量重试失败</button>' +
      '<button class="btn ghost sm" id="env-page-archive-test">清理测试环境任务</button>' +
      '<button class="btn sm" id="env-page-refresh">刷新</button></div>' +
      '<div id="env-page-summary"></div>' +
      '<div class="card" id="env-page-list"><div class="empty">加载中…</div></div>';
    $$("#env-page-tabs [data-es]").forEach((c) => c.addEventListener("click", () => {
      S.envPageStatus = c.dataset.es;
      $$("#env-page-tabs [data-es]").forEach((x) => {
        const on = x.dataset.es === S.envPageStatus;
        x.classList.toggle("on", on);
        x.setAttribute("aria-pressed", on ? "true" : "false");
      });
      paintEnvPageList();
    }));
    const qi = $("#env-page-q");
    if (qi) qi.addEventListener("input", () => { S.envPageQ = qi.value; paintEnvPageList(); });
    const st = $("#env-show-test");
    if (st) st.addEventListener("click", () => {
      S.envShowTest = !S.envShowTest;
      st.classList.toggle("on", S.envShowTest);
      st.setAttribute("aria-checked", S.envShowTest ? "true" : "false");
      const lab = $("#env-show-test-state");
      if (lab) lab.textContent = S.envShowTest ? "开启：显示中" : "关闭：已隐藏";
      loadEnvPageData(false);
    });
    $("#env-page-new").addEventListener("click", openEnvCreate);
    $("#env-page-retry-failed").addEventListener("click", (e) => withBusy(e.currentTarget, "env:retry-failed:page", "提交中…", async () => {
      try {
        const r = await api("/api/env/tasks/retry-failed", { method: "POST", body: "{}" });
        toast("已批量重试 " + (r.count || 0) + " 个失败环境任务");
        await loadEnvPageData(false);
      } catch (err) { toast(err.message, "err"); }
    }));
    $("#env-page-archive-test").addEventListener("click", (e) => withBusy(e.currentTarget, "env:archive-test", "归档中…", async () => {
      try {
        const r = await api("/api/env/tasks/archive-test", { method: "POST", body: "{}" });
        toast("已软归档 " + (r.archived || 0) + " 个测试环境任务（已备份）");
        await loadEnvPageData(false);
      } catch (err) { toast(err.message, "err"); }
    }));
    $("#env-page-refresh").addEventListener("click", () => loadEnvPageData(true));
    loadEnvPageData(true);
    startPoll(() => { if (S.view === "env") loadEnvPageData(false); }, 2500);
  }

  async function loadEnvPageData(silent) {
    let r;
    try { r = await api("/api/env/tasks?limit=120&include_test=" + (S.envShowTest ? "1" : "0")); }
    catch (e) {
      const box = $("#env-page-list");
      if (box && !silent) box.innerHTML = '<div class="note err">读取失败：' + esc(e.message) + "</div>";
      return;
    }
    if (S.view !== "env") return;
    S.envPageTasks = r.tasks || [];
    S.envPageSummary = r.summary || S.envPageSummary;
    S.envSummary = S.envPageSummary;
    if (S.overview) S.overview.env_tasks = S.envSummary;
    const sumEl = $("#env-page-summary");
    if (sumEl) { sumEl.innerHTML = envSummaryHtml(S.envPageSummary, true); bindEnvTaskRows(sumEl); }
    paintEnvPageList();
  }

  function paintEnvPageList() {
    const box = $("#env-page-list");
    if (!box) return;
    const kw = (S.envPageQ || "").trim().toLowerCase();
    let rows = (S.envPageTasks || []).slice();
    if (S.envPageStatus === "running") rows = rows.filter((t) => ["preparing_venv", "installing", "verifying"].includes(t.status));
    else if (S.envPageStatus === "queued") rows = rows.filter((t) => t.status === "queued");
    else if (S.envPageStatus === "failed") rows = rows.filter((t) => ["failed", "interrupted", "stopped"].includes(t.status));
    else if (S.envPageStatus === "success") rows = rows.filter((t) => t.status === "success");
    if (kw) rows = rows.filter((t) => ((t.agent_name || "") + " " + (t.agent_id || "") + " " + (t.id || "") + " " + (t.progress_detail || "")).toLowerCase().includes(kw));
    box.innerHTML = rows.length ? '<div style="padding:4px 2px">' + envTaskRowsHtml(rows) + "</div>"
      : '<div class="empty">' + ICON.empty + "<span>没有匹配的环境任务" + (S.envShowTest ? "" : "（测试/验收任务默认隐藏）") + "</span></div>";
    bindEnvTaskRows(box);
  }

  function openEnvCreate() {
    const agents = (S.agents || []).filter((a) => (a.env || {}).needs_env);
    const body = '<div class="note">选择缺依赖代理，每个代理创建一个独立 venv。也可以直接到智能体库多选后批量建环境。</div>' +
      '<div style="margin-top:10px;max-height:380px;overflow:auto">' +
      (agents.length ? agents.slice(0, 80).map((a) =>
        '<label class="ev-row" style="cursor:pointer"><input type="checkbox" data-envnew="' + esc(a.id) + '" style="margin-right:8px">' +
        '<span style="flex:1">' + esc(a.zh || a.name) + ' <span class="mono-sm" style="color:var(--muted)">' +
        esc(ENV_MODE_CN[(a.env || {}).mode] || "") + " · " + ((a.env || {}).requirement_count || 0) + " 项依赖</span></span></label>").join("")
        : '<div class="empty">' + ICON.empty + "<span>所有代理都已有依赖或无需依赖</span></div>") + "</div>" +
      '<div class="row" style="margin-top:8px"><button class="link-btn" id="env-new-golib">去智能体库多选 →</button></div>';
    showDrawer("新建环境", "选择缺依赖代理", body,
      '<button class="btn ghost sm" id="env-new-cancel">取消</button>' +
      '<button class="btn primary sm" id="env-new-ok">开始建环境</button>', "env-create");
    $("#env-new-cancel").addEventListener("click", closeLayer);
    $("#env-new-golib").addEventListener("click", () => { closeLayer(); go("agents"); });
    $("#env-new-ok").addEventListener("click", (e) => withBusy(e.currentTarget, "env:new", "提交中…", async () => {
      const ids = $$("#layer [data-envnew]").filter((x) => x.checked).map((x) => x.dataset.envnew);
      if (!ids.length) { toast("请先选择至少一个缺依赖代理", "err"); return; }
      try {
        const r = await api("/api/env/tasks/batch", { method: "POST", body: JSON.stringify({ agent_ids: ids }) });
        S.envBatch = r;
        await loadAgents();
        if (S.view === "env") await loadEnvPageData(false);
        openBatchResult(r);
      } catch (err) { toast(err.message, "err"); }
    }));
  }

  function envDetailStaticHtml(t) {
    const d = t.detail || {};
    const cmds = Array.isArray(d.commands) ? d.commands : [];
    const kv = [
      ["venv 路径", d.venv_path || "（尚未创建）"],
      ["环境解释器", d.python_path || "—"],
      ["基础解释器", d.base_python || "—"],
      ["依赖清单", (d.required_packages || []).length ? (d.required_packages || []).join("、") : "（无依赖清单）"],
      ["日志文件", d.log_path || "—"],
    ];
    return '<div class="card" style="margin-top:10px"><div class="ghead"><span class="gt">环境与解释器</span>' +
      '<span class="gn">由中台独立 venv 提供，不改系统 Python</span></div><div class="kv">' +
      kv.map(([k, v]) => '<div class="k">' + esc(k) + '</div><div class="v mono-sm" style="word-break:break-all">' + esc(v) + "</div>").join("") +
      "</div></div>" +
      '<div class="card" style="margin-top:10px"><div class="ghead"><span class="gt">安装 / 校验命令</span>' +
      '<span class="gn">实际执行命令（已脱敏，不含凭证；可复制）</span></div>' +
      (cmds.length ? cmds.map((c) => '<div class="env-cmd"><div class="row" style="gap:6px;align-items:center">' +
        '<b class="mono-sm">' + esc(c.label || c.stage || "命令") + "</b><span class=\"spacer\"></span>" +
        '<button class="link-btn" data-envcopy="' + esc(c.cmd || "") + '">复制</button></div>' +
        '<pre class="env-cmd-pre">' + esc(c.cmd || "") + "</pre></div>").join("")
        : '<div class="note">暂无可展示命令</div>') + "</div>";
  }

  function envDetailSummaryHtml(t) {
    const d = t.detail || {};
    const total = Number(t.progress_total || 0), cur = Number(t.progress_current || 0);
    const pct = Number(t.percent != null ? t.percent : (total ? Math.min(100, Math.round(cur / total * 100)) : (t.status === "success" ? 100 : 0)));
    return '<div class="card"><div class="ghead"><span class="gt">' + esc(t.agent_name || t.agent_id || "") + "</span>" +
      statusBadge(t.status) + (Number(t.is_test) === 1 ? '<span class="tag ghost">测试</span>' : "") +
      '<span class="spacer"></span><span class="mono-sm">#' + esc(t.id) + "</span></div>" +
      '<div class="mono-sm" style="color:var(--muted);margin-bottom:6px">阶段：' + esc(t.stage_cn || ENV_STAGE_CN[t.stage] || t.stage || "—") +
      " · 进度 " + cur + "/" + total + "（" + pct + "%）" +
      (t.elapsed_sec != null ? " · 已用 " + fmtDur(t.elapsed_sec) : "") +
      (d.can_cancel ? " · 运行中" : " · 已结束") + "</div>" +
      '<div class="env-bar"><span style="width:' + Math.max(0, Math.min(100, pct)) + '%;background:' +
      (t.status === "failed" || t.status === "interrupted" ? "var(--danger,#d04a4a)" : "var(--accent)") + '"></span></div>' +
      envStagesHtml(t) +
      (t.progress_detail ? '<div class="note" style="margin-top:6px">当前：' + esc(t.progress_detail) + "</div>" : "") +
      (t.error_message ? '<div class="note err" style="margin-top:6px"><b>' + esc(t.error_type || "") + "</b>：" + esc(t.error_message) + "</div>" : "") +
      "</div>";
  }

  async function openEnvDetail(id) {
    let r;
    try { r = await api("/api/env/tasks/" + id); } catch (e) { toast(e.message, "err"); return; }
    let cur = r.task || {};
    const body = '<div class="env-detail" data-envdetail-id="' + esc(id) + '">' +
      '<div id="envd-summary">' + envDetailSummaryHtml(cur) + "</div>" +
      '<div id="envd-static" style="margin-top:10px">' + envDetailStaticHtml(cur) + "</div>" +
      '<div class="ghead" style="margin-top:12px"><span class="gt">终端日志</span><span class="gn">脱敏 · 增量刷新 · 可滚动</span></div>' +
      '<div class="log logbox" id="envd-log" style="max-height:300px">加载日志…</div></div>';
    const foot = '<button class="btn sm" id="envd-open">打开环境目录</button>' +
      '<button class="btn sm" id="envd-retry">重试</button>' +
      '<button class="btn danger sm" id="envd-cancel">取消</button>';
    showDrawer("环境任务详情", (cur.agent_name || cur.agent_id || "") + " · #" + id, body, foot, "envdetail-" + id);
    const paint = (t) => {
      cur = t || cur;
      const sum = $("#envd-summary");
      if (sum) sum.innerHTML = envDetailSummaryHtml(cur);
      const retryBtn = $("#envd-retry");
      const cancelBtn = $("#envd-cancel");
      const d = cur.detail || {};
      if (retryBtn) retryBtn.disabled = !d.can_retry;
      if (cancelBtn) cancelBtn.disabled = !d.can_cancel;
    };
    paint(cur);
    $$("#layer [data-envcopy]").forEach((b) => b.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(b.dataset.envcopy || ""); toast("已复制命令"); }
      catch (e) { toast("复制失败，请手动选择文本", "err"); }
    }));
    const openBtn = $("#envd-open");
    if (openBtn) openBtn.addEventListener("click", () => {
      const path = (cur.detail || {}).open_path || "";
      if (!path) { toast("环境路径尚未生成", "err"); return; }
      api("/api/open", { method: "POST", body: JSON.stringify({ path }) }).catch((e) => toast(e.message, "err"));
    });
    const retryBtn = $("#envd-retry");
    if (retryBtn) retryBtn.addEventListener("click", (e) => withBusy(e.currentTarget, "env:detail-retry:" + id, "重试中…", async () => {
      try {
        const rr = await api("/api/env/tasks/" + id + "/retry", { method: "POST", body: "{}" });
        toast("已重试");
        await refreshEnvTasksBody();
        if (rr.task && rr.task.id) openEnvDetail(rr.task.id);
      } catch (err) { toast(err.message, "err"); }
    }));
    const cancelBtn = $("#envd-cancel");
    if (cancelBtn) cancelBtn.addEventListener("click", (e) => withBusy(e.currentTarget, "env:detail-cancel:" + id, "取消中…", async () => {
      try {
        await api("/api/env/tasks/" + id + "/cancel", { method: "POST", body: "{}" });
        toast("已取消");
        await refreshEnvTasksBody();
        await pull(true);
      } catch (err) { toast(err.message, "err"); }
    }));
    let off = 0, busy = false;
    const box = () => $("#envd-log");
    const pullLog = async () => {
      try {
        const rr = await api("/api/env/tasks/" + id + "/log?offset=" + off);
        const b = box();
        if (b && rr.text) {
          if (off === 0) b.textContent = "";
          b.insertAdjacentHTML("beforeend", colorLog(rr.text));
          b.scrollTop = b.scrollHeight;
        }
        off = rr.offset != null ? rr.offset : off;
      } catch (e) {}
    };
    const pull = async (force) => {
      if (S.drawer !== "envdetail-" + id || busy) return;
      if (!force && S.drawer !== "envdetail-" + id) return;
      busy = true;
      try {
        await pullLog();
        let r2 = null;
        try { r2 = await api("/api/env/tasks/" + id); } catch (e) {}
        const t = r2 && r2.task ? r2.task : cur;
        if (S.drawer !== "envdetail-" + id) return;
        paint(t);
        if (t.live || ["queued", "preparing_venv", "installing", "verifying"].includes(t.status)) {
          S.envDetailTimer = setTimeout(() => { busy = false; pull(false); }, 1200);
        } else {
          await pullLog();
        }
      } finally { busy = false; }
    };
    await pullLog();
    await pull(true);
  }

  async function openEnvLog(id) {
    let r;
    try { r = await api("/api/env/tasks/" + id + "/log?offset=0"); }
    catch (e) { toast(e.message, "err"); return; }
    const t = r.task || {};
    showDrawer("环境日志", (t.agent_name || t.agent_id || "") + " · #" + id,
      '<div class="log logbox" id="envlogbox" style="max-height:520px"></div>', "", "envlog-" + id);
    const box0 = $("#envlogbox");
    if (box0) box0.textContent = r.text || "还没有输出";
    let off = r.offset || 0;
    const step = async () => {
      if (S.drawer !== "envlog-" + id) return;
      try {
        const rr = await api("/api/env/tasks/" + id + "/log?offset=" + off);
        const box = $("#envlogbox");
        if (box && rr.text) {
          box.insertAdjacentHTML("beforeend", colorLog(rr.text));
          box.scrollTop = box.scrollHeight;
        }
        off = rr.offset || off;
        if (rr.live) S.envLogTimer = setTimeout(step, 1200);
        else if (rr.task) {
          const box2 = $("#envlogbox");
          if (box2) box2.insertAdjacentHTML("beforeend", "\n\n# 任务结束：" +
            esc(ENV_STATUS_CN[rr.task.status] || rr.task.status) +
            (rr.task.error_message ? " · " + esc(rr.task.error_type || "") + "：" + esc(rr.task.error_message) : ""));
        }
      } catch (e) { S.envLogTimer = setTimeout(step, 3000); }
    };
    if (r.live) S.envLogTimer = setTimeout(step, 1000);
  }

  function envPrecheckHtml(agentIds) {
    const ids = (agentIds || []).filter(Boolean);
    if (!ids.length) return '<div class="note">环境预检：加入步骤后显示</div>';
    const need = [];
    ids.forEach((id, i) => {
      if (ids.indexOf(id) !== i) return;
      const a = S.agents.find((x) => x.id === id);
      if (!a) return;
      const e = a.env || {};
      if (e.needs_env) need.push(a.zh || a.name);
    });
    if (!need.length) return '<div class="note">环境预检：全部就绪</div>';
    const auto = !(S.settings && S.settings.auto_prepare_env === false);
    return '<div class="note' + (auto ? "" : " warn") + '">环境预检：' + esc(need.join("、")) +
      " 共 " + need.length + " 个代理缺依赖；" +
      (auto ? "下发后自动排队准备环境（并发上限 " + esc(String((S.settings || {}).env_concurrency ?? 2)) +
        "），就绪后自动开始执行。"
        : "自动准备环境已关闭，请到设置页开启，或下发后在任务详情里补建环境。") + "</div>";
  }

  function openBatchConfirm(ids) {
    const list = (ids || []).map((id) => S.agents.find((x) => x.id === id)).filter(Boolean);
    const need = list.filter((a) => (a.env || {}).needs_env);
    const skip = list.filter((a) => !(a.env || {}).needs_env);
    const body = '<div class="note">将为 ' + need.length + " 个缺依赖代理创建独立环境任务；已就绪的代理会跳过。每个代理一个独立 venv，完成后后续任务自动可用。</div>" +
      '<div class="ghead" style="margin-top:12px"><span class="gt">将建环境（' + need.length + "）</span></div>" +
      (need.length ? need.map((a) => '<div class="ev-row"><span>' + esc(a.zh || a.name) + "</span>" +
        '<span class="mono-sm" style="color:var(--muted)">' + ((a.env || {}).requirement_count || 0) + " 项依赖 · " +
        esc(ENV_MODE_CN[(a.env || {}).mode] || "") + "</span></div>").join("")
        : '<div class="note">没有需要新建环境的代理</div>') +
      (skip.length ? '<div class="ghead" style="margin-top:12px"><span class="gt">将跳过（' + skip.length + "）</span></div>" +
        skip.map((a) => '<div class="ev-row"><span>' + esc(a.zh || a.name) + "</span>" +
          '<span class="mono-sm" style="color:var(--muted)">' + esc(ENV_MODE_CN[(a.env || {}).mode] || "已就绪") + "</span></div>").join("") : "");
    showDrawer("批量建环境", "已选 " + list.length + " 个代理", body,
      '<button class="btn ghost sm" id="eb-cancel">取消</button>' +
      '<button class="btn primary sm" id="eb-ok"' + (need.length ? "" : " disabled") + ">" + ICON.play + "开始批量建环境</button>", "env-batch");
    $("#eb-cancel").addEventListener("click", closeLayer);
    const ok = $("#eb-ok");
    if (ok) ok.addEventListener("click", (e) => withBusy(e.currentTarget, "env:batch", "提交中…", async () => {
      try {
        const r = await api("/api/env/tasks/batch", { method: "POST", body: JSON.stringify({ agent_ids: ids }) });
        S.envBatch = r;
        S.agentSelected = new Set();
        await loadAgents();
        if (S.view === "agents") paintAgents();
        openBatchResult(r);
      } catch (err) { toast(err.message, "err"); }
    }));
  }

  function openBatchResult(r) {
    const items = r.items || [];
    const body = '<div class="sum"><span>批次 <b class="mono-sm">' + esc(r.batch_id || "") + "</b></span>" +
      '<span class="sep"></span><span>已创建 <b>' + (r.created || 0) + "</b></span>" +
      '<span class="sep"></span><span>复用 <b>' + (r.reused || 0) + "</b></span>" +
      '<span class="sep"></span><span>跳过 <b>' + (r.skipped || 0) + "</b></span>" +
      '<span class="sep"></span><span>失败 <b>' + (r.errors || 0) + "</b></span></div>" +
      '<div style="margin-top:10px">' + items.map((it) =>
        '<div class="ev-row" style="align-items:flex-start"><span>' + esc(it.agent_name || it.agent_id) +
        '<br><span class="mono-sm" style="color:var(--muted)">' +
        esc(it.reason || (it.task ? "#" + it.task.id + " · " + (ENV_STATUS_CN[it.task.status] || it.task.status) : "")) +
        "</span></span>" +
        '<span class="tag ' + (it.action === "error" ? "warn" : (it.action === "skipped" ? "ghost" : "ok")) + '">' +
        esc(ENV_BATCH_ACTION[it.action] || it.action) + "</span></div>").join("") + "</div>";
    showDrawer("批量建环境结果", "批次 " + (r.batch_id || ""), body,
      '<button class="btn ghost sm" id="ebr-close">关闭</button>' +
      '<button class="btn primary sm" id="ebr-tasks">查看环境任务</button>', "env-batch-result");
    $("#ebr-close").addEventListener("click", closeLayer);
    $("#ebr-tasks").addEventListener("click", () => openEnvTasks());
  }

  // ------------------------------------------------------------------ 工作流模板（v1.7.0）
  function wfCard(t) {
    const creds = (t.required_credentials || []).length ? '<span class="tag warn">需凭证 ' + esc(t.required_credentials.join("、")) + "</span>" : '<span class="tag ok">零凭证</span>';
    return '<div class="plan-step" style="align-items:flex-start;flex-direction:column;gap:8px">' +
      '<div class="row" style="width:100%"><b>' + esc(t.name) + "</b>" +
      '<span class="tag ghost">' + esc(t.category || "通用") + "</span>" +
      (t.builtin ? '<span class="tag ghost">内置</span>' : '<span class="tag ghost">自定义</span>') +
      '<span class="spacer"></span><span class="mono-sm">' + t.step_count + " 步</span></div>" +
      '<div class="note" style="background:none;padding:0;margin:0">' + esc(t.description || "") + "</div>" +
      '<div class="row" style="gap:4px;flex-wrap:wrap">' + creds +
      (t.env_hint ? '<span class="mini">' + esc(t.env_hint) + "</span>" : "") +
      (t.risk_notes || []).slice(0, 3).map((r) => '<span class="mini">风险：' + esc(r) + "</span>").join("") + "</div>" +
      '<div class="row" style="gap:6px;margin-top:2px">' +
      '<button class="btn primary sm" data-wf-use="' + esc(t.id) + '">使用模板</button>' +
      '<button class="btn ghost sm" data-wf-copy="' + esc(t.id) + '">复制为自定义</button>' +
      (t.builtin ? "" : '<button class="btn ghost sm" data-wf-edit="' + esc(t.id) + '">编辑</button>' +
        '<button class="btn ghost sm" data-wf-del="' + esc(t.id) + '">删除</button>') +
      "</div></div>";
  }

  function bindWorkflowActions(root, onRefresh) {
    if (!root) return;
    root.querySelectorAll("[data-wf-use]").forEach((el) => el.addEventListener("click", () => openWorkflowForm(el.dataset.wfUse)));
    root.querySelectorAll("[data-wf-copy]").forEach((el) => el.addEventListener("click", (e) => withBusy(e.currentTarget, "wf:copy:" + el.dataset.wfCopy, "复制中…", async () => {
      try { const r = await api("/api/workflows/" + el.dataset.wfCopy + "/copy", { method: "POST", body: "{}" }); toast("已复制为：" + r.workflow.name); if (onRefresh) await onRefresh(); }
      catch (err) { toast(err.message, "err"); }
    })));
    root.querySelectorAll("[data-wf-edit]").forEach((el) => el.addEventListener("click", () => openWorkflowJson(el.dataset.wfEdit)));
    root.querySelectorAll("[data-wf-del]").forEach((el) => el.addEventListener("click", (e) => withBusy(e.currentTarget, "wf:del:" + el.dataset.wfDel, "删除中…", async () => {
      try { await api("/api/workflows/" + el.dataset.wfDel, { method: "DELETE" }); toast("已删除"); if (onRefresh) await onRefresh(); }
      catch (err) { toast(err.message, "err"); }
    })));
  }

  async function renderWorkflowsPage() {
    const el = $("#view");
    el.innerHTML = '<div class="empty">' + ICON.empty + "<span>读取工作流模板…</span></div>";
    await loadWorkflows();
    const total = (S.workflows || []).length;
    let runJobs = [];
    if (S.wfTab === "runs") {
      try {
        const jd = await api("/api/jobs?limit=80&archived=exclude");
        runJobs = (jd.jobs || []).filter((x) => x.template_id);
      } catch (e) { runJobs = []; }
    }
    const tabs = [["templates", "模板"], ["mine", "我的模板"], ["runs", "运行记录"]];
    el.innerHTML =
      '<div class="panel" style="margin-bottom:12px"><div class="phead"><span class="pt">工作流模板</span>' +
      '<span class="psub">内置 6 个场景开箱即用；选择模板后生成计划、直接建任务或设为定时</span>' +
      '<span class="spacer"></span><button class="btn primary sm" id="wf-new-page">' + ICON.plus + "新建自定义模板</button></div>" +
      '<div class="row" style="gap:6px;flex-wrap:wrap;margin-top:10px">' +
      tabs.map(([id, name]) => '<span class="chip' + (S.wfTab === id ? " on" : "") + '" data-wf-tab="' + id + '">' + name + "</span>").join("") +
      "</div>" +
      '<div class="row" style="gap:6px;flex-wrap:wrap;margin-top:10px"' + (S.wfTab === "runs" ? " hidden" : "") + '>' +
      '<input class="input" id="wf-q" style="flex:1;min-width:200px;max-width:420px" placeholder="搜索模板名称 / 描述 / 标签" value="' + esc(S.wfQ || "") + '">' +
      '<span class="spacer"></span><span class="note" id="wf-count" style="background:none;padding:0;color:var(--muted)"></span></div>' +
      '<div class="row" style="gap:6px;flex-wrap:wrap;margin-top:10px" id="wf-cats"' + (S.wfTab === "runs" ? " hidden" : "") + "></div></div>" +
      '<div id="wf-page-list"></div>';
    $$("#view [data-wf-tab]").forEach((el) => el.addEventListener("click", () => {
      S.wfTab = el.dataset.wfTab; renderWorkflowsPage();
    }));
    const bindCats = () => {
      const cats = Array.from(new Set((S.workflows || []).map((x) => x.category || "通用")));
      $("#wf-cats").innerHTML = '<span class="chip' + (!S.wfCat ? " on" : "") + '" data-wfcat="">全部</span>' +
        cats.map((c) => '<span class="chip' + (S.wfCat === c ? " on" : "") + '" data-wfcat="' + esc(c) + '">' + esc(c) + "</span>").join("");
      $$("#wf-cats [data-wfcat]").forEach((el) => el.addEventListener("click", () => {
        S.wfCat = el.dataset.wfcat; bindCats(); paintWfPageList(); paintWfCount();
      }));
    };
    const tabList = () => (S.workflows || []).filter((x) => S.wfTab === "mine" ? !x.builtin : !!x.builtin);
    const paintWfCount = () => {
      const kw = (S.wfQ || "").trim().toLowerCase();
      const base = tabList();
      const list = base.filter((x) =>
        (!S.wfCat || (x.category || "通用") === S.wfCat) &&
        (!kw || [x.name, x.description, x.category, (x.tags || []).join(" "), ...(x.outputs || [])].join(" ").toLowerCase().includes(kw)));
      const c = $("#wf-count");
      if (c) c.textContent = "显示 " + list.length + " / " + (S.wfTab === "mine" ? base.length : total) + " 个模板";
      return list;
    };
    const paintWfPageList = () => {
      const box = $("#wf-page-list");
      if (!box) return;
      if (S.wfTab === "runs") {
        box.innerHTML = runJobs.length
          ? '<div class="card"><div class="ghead"><span class="gt">模板运行记录</span><span class="gn">最近 ' + runJobs.length + ' 条</span></div>' +
            runJobs.map((r) => '<div class="ev-row" style="align-items:center"><span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis">' +
              '<b>' + esc(r.name) + '</b> <span class="mono-sm" style="color:var(--muted)">' + esc(r.template_id || "") + " · " +
              esc(r.agents || "—") + "</span></span>" + statusBadge(r.status) +
              '<button class="link-btn" data-wf-run-job="' + esc(r.id) + '">打开工作区</button>' +
              '<button class="link-btn" data-wf-run-art="' + esc(r.id) + '">产物</button></div>').join("") + "</div>"
          : '<div class="empty">' + ICON.empty + "<span>暂无模板运行记录</span></div>";
        $$("#wf-page-list [data-wf-run-job]").forEach((b) => b.addEventListener("click", () => go("tasks/" + b.dataset.wfRunJob)));
        $$("#wf-page-list [data-wf-run-art]").forEach((b) => b.addEventListener("click", () => openArtifacts(b.dataset.wfRunArt)));
        return;
      }
      const list = paintWfCount();
      box.innerHTML = list.length
        ? '<div class="wf-page-list">' + list.map((t) => '<div class="card wf-page-card">' + wfCard(t) + "</div>").join("") + "</div>"
        : '<div class="empty">' + ICON.empty + "<span>" + (S.wfTab === "mine" && !(S.workflows || []).some((x) => !x.builtin) ? "还没有自定义模板，点右上角新建" : "没有匹配的模板") + "</span></div>";
      bindWorkflowActions(box, renderWorkflowsPage);
    };
    const qInput = $("#wf-q");
    if (qInput) qInput.addEventListener("input", (e) => { S.wfQ = e.target.value; paintWfPageList(); });
    $("#wf-new-page").addEventListener("click", () => openWorkflowJson(""));
    bindCats();
    paintWfPageList();
  }

  async function openWorkflowDrawer() {
    await loadWorkflows();
    const cats = Array.from(new Set((S.workflows || []).map((x) => x.category || "通用")));
    const list = (S.workflows || []).filter((x) => !S.wfCat || (x.category || "通用") === S.wfCat);
    const body = '<div class="row" style="gap:6px;flex-wrap:wrap;margin-bottom:12px">' +
      '<span class="chip' + (!S.wfCat ? " on" : "") + '" data-wfcat="">全部</span>' +
      cats.map((c) => '<span class="chip' + (S.wfCat === c ? " on" : "") + '" data-wfcat="' + esc(c) + '">' + esc(c) + "</span>").join("") +
      '<span class="spacer"></span><button class="btn ghost sm" id="wf-new">新建自定义模板</button></div>' +
      (list.length ? list.map(wfCard).join("") : '<div class="note">没有匹配的模板</div>');
    showDrawer("工作流模板", "内置 6 个场景 + 自定义模板；实例化前可预览步骤与风险", body, "", "workflows");
    $$("#layer [data-wfcat]").forEach((el) => el.addEventListener("click", () => { S.wfCat = el.dataset.wfcat; openWorkflowDrawer(); }));
    bindWorkflowActions($("#layer"), openWorkflowDrawer);
    const newBtn = $("#wf-new");
    if (newBtn) newBtn.addEventListener("click", () => openWorkflowJson(""));
  }

  async function openWorkflowJson(wid) {
    let tpl = { name: "", category: "通用", description: "", tags: [], inputs: [], steps: [], required_credentials: [], env_hint: "", risk_notes: [], outputs: [], schedule_hint: "" };
    if (wid) {
      try { tpl = (await api("/api/workflows/" + wid)).workflow; } catch (e) { toast(e.message, "err"); return; }
    }
    const body = '<div class="field"><label>模板 JSON（只允许白名单内置动作与已有代理；不含凭证值）</label>' +
      '<textarea class="textarea" id="wf-json" rows="18" style="font-family:monospace">' + esc(JSON.stringify(tpl, null, 2)) + "</textarea></div>" +
      '<div class="note">内置模板只读；保存后成为自定义模板，可按需编辑或删除。</div>';
    const foot = '<button class="btn primary sm" id="wf-json-save">保存模板</button>';
    showDrawer(wid ? "编辑自定义模板" : "新建自定义模板", "JSON 模板", body, foot, "wf-json");
    $("#wf-json-save").addEventListener("click", (e) => withBusy(e.currentTarget, "wf:save", "保存中…", async () => {
      try {
        const payload = JSON.parse($("#wf-json").value || "{}");
        if (wid) {
          delete payload.id; delete payload.builtin;
          await api("/api/workflows/" + wid, { method: "PATCH", body: JSON.stringify(payload) });
        } else {
          delete payload.builtin;
          await api("/api/workflows", { method: "POST", body: JSON.stringify(payload) });
        }
        toast("模板已保存"); await openWorkflowDrawer();
      } catch (err) { toast("保存失败：" + err.message, "err"); }
    }));
  }

  async function openWorkflowForm(wid) {
    let tpl;
    try { tpl = (await api("/api/workflows/" + wid)).workflow; } catch (e) { toast(e.message, "err"); return; }
    const inputs = (tpl.inputs || []).map((it) =>
      '<div class="field"><label>' + esc(it.label || it.name) + (it.required ? ' <span class="tag warn">必填</span>' : "") +
      ' <span class="mono-sm" style="color:var(--muted)">' + esc(it.name || "") + "</span></label>" +
      (it.type === "textarea"
        ? '<textarea class="textarea" rows="2" data-wf-input="' + esc(it.name) + '" data-wf-required="' + (it.required ? "1" : "0") + '" placeholder="' + esc(it.placeholder || "") + '">' + esc(it.default ?? "") + "</textarea>"
        : '<input class="input" type="' + (it.type === "number" ? "number" : "text") + '" data-wf-input="' + esc(it.name) + '" data-wf-required="' + (it.required ? "1" : "0") + '" value="' + esc(it.default ?? "") + '" placeholder="' + esc(it.placeholder || "") + '">') +
      "</div>").join("");
    const steps = (tpl.steps || []).map((st, i) =>
      '<div class="ev-row"><span class="mono-sm">' + (i + 1) + "</span><span>" +
      (st.step_type === "builtin" ? "内置动作：" + esc(st.action || "") : "代理：" + esc(st.agent_id || "")) +
      "</span>" + (st.pause_for_approval ? '<span class="tag warn">人工审批</span>' : "") + "</div>").join("");
    const credHtml = (tpl.required_credentials || []).length
      ? '<div class="note warn" style="margin-bottom:10px">需要凭证键名：' + esc(tpl.required_credentials.join("、")) + "（不含值）</div>"
      : '<div class="note" style="margin-bottom:10px">无需凭证</div>';
    const envHtml = tpl.env_hint ? '<div class="note" style="margin-bottom:10px">环境提示：' + esc(tpl.env_hint) + "</div>" : "";
    const metaHtml =
      '<div class="note" style="margin-bottom:10px"><b>' + esc(tpl.name || "") + '</b>' +
      ' <span class="tag ghost">' + esc(tpl.category || "通用") + "</span>" +
      (tpl.builtin ? '<span class="tag ghost">内置</span>' : '<span class="tag ghost">自定义</span>') +
      '<div style="margin-top:6px">' + esc(tpl.description || "") + "</div></div>" +
      '<div class="row" style="gap:4px;flex-wrap:wrap;margin-bottom:10px">' +
      ((tpl.tags || []).map((x) => '<span class="mini">' + esc(x) + "</span>").join("")) + "</div>" +
      credHtml + envHtml;
    const body = metaHtml +
      '<div class="field"><label>输入变量</label>' +
      (inputs || '<div class="note" style="margin-bottom:10px">该模板没有输入变量</div>') + "</div>" +
      '<div class="field"><label>批量输入（可选）</label>' +
      '<textarea class="textarea" id="wf-batch" rows="2" placeholder="每行一条（最多 20 条），将填入首个未填的必填变量"></textarea></div>' +
      '<div class="grid-2"><div class="field"><label>执行方式</label><select class="select" id="wf-mode">' +
      '<option value="plan">生成计划（推荐，先确认）</option><option value="job">直接建任务（需勾选人工确认）</option>' +
      '<option value="schedule">设为定时</option></select></div>' +
      '<div class="field"><label>定时 cron（设为定时时必填）</label><input class="input" id="wf-cron" placeholder="0 9 * * *"></div></div>' +
      '<div class="field"><label>定时名称（可选）</label><input class="input" id="wf-sched-name" placeholder="留空用模板名"></div>' +
      '<label class="row" style="gap:7px;cursor:pointer;margin:10px 0"><input type="checkbox" id="wf-confirm"> 我已人工确认要创建任务（直接建任务时必选）</label>' +
      '<div class="field"><label>步骤预览（' + (tpl.steps || []).length + " 步）</label>" + (steps || '<div class="note">无步骤</div>') + "</div>" +
      '<div class="field"><label>风险与输出</label><div class="note">风险：' + esc((tpl.risk_notes || []).join("；") || "无") +
      "<br>输出：" + esc((tpl.outputs || []).join("；") || "—") + "</div></div>" +
      '<div id="wf-result"></div>';
    const foot = '<button class="btn ghost sm" id="wf-back">返回列表</button>' +
      '<button class="btn primary sm" id="wf-run">生成计划</button>';
    showDrawer(tpl.name, "工作流模板实例化", body, foot, "wf-form-" + wid);
    const modeEl = $("#wf-mode"), confirmEl = $("#wf-confirm"), batchEl = $("#wf-batch");
    const cronEl = $("#wf-cron"), runEl = $("#wf-run");
    const updateRun = () => {
      const mode = modeEl.value;
      const label = mode === "job" ? "实例化任务" : (mode === "schedule" ? "创建定时" : "生成计划");
      runEl.textContent = label;
      let block = "";
      if (mode === "job" && !confirmEl.checked) block = "直接建任务需先勾选人工确认";
      else if (mode === "schedule" && !(cronEl.value || "").trim()) block = "设为定时需填写 cron 表达式";
      else {
        const missingReq = $$("#layer [data-wf-input][data-wf-required='1']").some((el) => !String(el.value || "").trim());
        const batchFilled = !!String(batchEl.value || "").trim();
        if (missingReq && !batchFilled) block = "请填写必填输入变量（或使用批量输入）";
      }
      runEl.disabled = !!block;
      runEl.title = block || "";
    };
    modeEl.addEventListener("change", updateRun);
    confirmEl.addEventListener("change", updateRun);
    batchEl.addEventListener("input", updateRun);
    cronEl.addEventListener("input", updateRun);
    $$("#layer [data-wf-input]").forEach((el) => el.addEventListener("input", updateRun));
    updateRun();
    $("#wf-back").addEventListener("click", () => openWorkflowDrawer());
    runEl.addEventListener("click", (e) => withBusy(e.currentTarget, "wf:run:" + wid, "执行中…", async () => {
      const inp = {};
      $$("#layer [data-wf-input]").forEach((el) => { inp[el.dataset.wfInput] = el.value; });
      const mode = $("#wf-mode").value;
      const payload = { inputs: inp, mode, confirm: $("#wf-confirm").checked,
        schedule: { cron: ($("#wf-cron").value || "").trim(), name: ($("#wf-sched-name").value || "").trim() } };
      const batch = ($("#wf-batch").value || "").trim();
      if (batch) payload.batch_text = batch;
      try {
        const r = await api("/api/workflows/" + wid + "/instantiate", { method: "POST", body: JSON.stringify(payload) });
        if (r.batch_id) {
          const rs = r.results || [];
          const firstJob = rs.find((x) => x && x.ok && x.job && x.job.id);
          $("#wf-result").innerHTML = '<div class="note">批次 <b>' + esc(r.batch_id) + "</b>：" +
            r.succeeded + " 成功 / " + r.failed + " 失败</div>" +
            (firstJob ? '<div class="row" style="margin:8px 0"><button class="btn primary sm" id="wf-open-first" data-first-job="' +
              esc(firstJob.job.id) + '">打开首个任务工作区</button></div>' : "") +
            rs.map((x) => '<div class="ev-row"><span class="mono-sm">#' + (x.index + 1) + "</span><span>" +
              (x.ok
                ? (x.job
                  ? ("已创建任务 " + esc(x.job.name || x.job.id) + ' <button class="link-btn" data-wf-job="' + esc(x.job.id) + '">打开工作区</button>')
                  : (x.plan
                    ? ("已生成计划 " + esc(x.plan.id) + ' <button class="link-btn" data-wf-plan="' + esc(x.plan.id) + '">去确认计划</button>')
                    : ("已创建 " + esc((x.job && x.job.id) || (x.plan && x.plan.id) || "ok"))))
                : ("失败：" + esc(x.error || ""))) + "</span></div>").join("");
          $$("#wf-result [data-wf-job], #wf-result #wf-open-first").forEach((b) => b.addEventListener("click", () => {
            const id = b.dataset.wfJob || b.dataset.firstJob;
            if (id) { closeLayer(); go("tasks/" + id); }
          }));
          $$("#wf-result [data-wf-plan]").forEach((b) => b.addEventListener("click", () => {
            closeLayer(); go("compose?p=" + b.dataset.wfPlan);
          }));
          toast("批量完成：" + r.succeeded + "/" + r.count);
          return;
        }
        if (r.plan) {
          toast("计划已生成，请到编排页确认");
          closeLayer();
          // 模板状态与需求输入隔离：进入模板计划前仅清计划/模板状态，不覆盖需求输入
          resetComposeState(false);
          go("compose?p=" + r.plan.id);
          return;
        }
        if (r.job) { toast(r.job.status === "preparing" ? "已建任务并准备环境" : "已创建任务"); closeLayer(); go("tasks/" + r.job.id); return; }
        if (r.schedule) { toast("定时任务已创建"); closeLayer(); go("schedules"); return; }
      } catch (err) { toast(err.message, "err"); }
    }));
  }

  // ------------------------------------------------------------------ 产物中心（v1.8.0）
  async function openArtifacts(jobId, templateId) {
    const qs = [];
    if (jobId) qs.push("job_id=" + encodeURIComponent(jobId));
    if (templateId) qs.push("template_id=" + encodeURIComponent(templateId));
    qs.push("limit=100");
    let r = { artifacts: [] };
    try { r = await api("/api/artifacts?" + qs.join("&")); } catch (e) { toast(e.message, "err"); return; }
    const items = r.artifacts || [];
    const zipQuery = [jobId ? "job_id=" + encodeURIComponent(jobId) : "", templateId ? "template_id=" + encodeURIComponent(templateId) : ""].filter(Boolean).join("&");
    const body =
      '<div class="row" style="margin-bottom:10px;gap:6px"><input class="input" id="art-q" placeholder="按文件名/任务名筛选" style="flex:1;min-width:160px">' +
      '<button class="btn sm" id="art-search">筛选</button>' +
      '<a class="btn sm" href="/api/artifacts/export.zip' + (zipQuery ? "?" + zipQuery : "") + '" target="_blank">导出 ZIP</a>' +
      '<button class="btn sm" id="art-export-dir" title="按任务分目录复制到设置中的本地导出目录">导出到目录</button></div>' +
      '<div class="note" style="margin-bottom:8px">共 ' + items.length + " 个产物（仅 .md/.json/.csv/.txt，预览上限 200KB；空包也会生成合法 zip）</div>" +
      (items.length ? items.map((it) =>
        '<div class="ev-row" style="align-items:center"><div style="flex:1;min-width:0">' +
        '<div style="overflow:hidden;text-overflow:ellipsis"><b>' + esc(it.filename) + '</b> <span class="mono-sm" style="color:var(--muted)">' + esc(it.job_id.slice(0, 8)) + "</span></div>" +
        '<div class="mono-sm" style="color:var(--muted);overflow:hidden;text-overflow:ellipsis">' + esc(it.job_name || "—") + " · " + Math.round((it.size || 0) / 1024 * 10) / 10 + " KB · " + fmtTime(it.mtime) +
        (it.template_id ? " · " + esc(it.template_id) : "") + "</div></div>" +
        '<button class="link-btn" data-art-view="' + esc(it.job_id) + "/" + esc(it.filename) + '">预览</button>' +
        '<a class="link-btn" href="/api/artifacts/' + encodeURIComponent(it.job_id) + "/" + encodeURIComponent(it.filename) + '?download=1" target="_blank">下载</a></div>').join("")
        : '<div class="note">暂无产物</div>');
    showDrawer("产物中心", jobId ? "任务 " + jobId : "全部任务产物", body, "", "artifacts");
    const search = async () => {
      const kw = ($("#art-q") || {}).value || "";
      const q2 = qs.filter((x) => !x.startsWith("q="));
      if (kw.trim()) q2.push("q=" + encodeURIComponent(kw.trim()));
      try {
        const rr = await api("/api/artifacts?" + q2.join("&"));
        const box = $("#art-list");
        if (box) box.innerHTML = "";
        openArtifactsWith(rr.artifacts || [], jobId, templateId, kw.trim());
      } catch (e) { toast(e.message, "err"); }
    };
    const qBtn = $("#art-search");
    if (qBtn) qBtn.addEventListener("click", search);
    const exBtn = $("#art-export-dir");
    if (exBtn) exBtn.addEventListener("click", (e) => withBusy(e.currentTarget, "art:exportdir", "导出中…", async () => {
      try {
        const kw = (($("#art-q") || {}).value || "").trim();
        const rr = await api("/api/artifacts/export-dir", { method: "POST", body: JSON.stringify({ job_id: jobId || "", template_id: templateId || "", kw }) });
        toast("已导出 " + (rr.count || 0) + " 个产物到 " + (rr.export_dir || "") + ((rr.skipped || []).length ? "（跳过 " + rr.skipped.length + " 个）" : ""), "ok");
      } catch (err) { toast(err.message, "err"); }
    }));
    $$("#layer [data-art-view]").forEach((el) => el.addEventListener("click", () => {
      const [jid, ...rest] = el.dataset.artView.split("/");
      openArtifactPreview(jid, rest.join("/"));
    }));
  }

  async function openArtifactsWith(items, jobId, templateId, kw) {
    const qs = [];
    if (jobId) qs.push("job_id=" + encodeURIComponent(jobId));
    if (templateId) qs.push("template_id=" + encodeURIComponent(templateId));
    if (kw) qs.push("q=" + encodeURIComponent(kw));
    qs.push("limit=100");
    const r = await api("/api/artifacts?" + qs.join("&"));
    const list = r.artifacts || [];
    showDrawer("产物中心", "筛选结果 " + list.length + " 个", '<div class="row" style="margin-bottom:10px;gap:6px"><input class="input" id="art-q" value="' + esc(kw || "") + '" placeholder="按文件名/任务名筛选" style="flex:1"><button class="btn sm" id="art-search">筛选</button><button class="btn sm" id="art-export-dir">导出到目录</button></div>' +
      (list.length ? list.map((it) =>
        '<div class="ev-row"><div style="flex:1;min-width:0"><b>' + esc(it.filename) + '</b><div class="mono-sm" style="color:var(--muted)">' + esc(it.job_id.slice(0, 8)) + " · " + esc(it.job_name || "—") + " · " + Math.round((it.size || 0) / 1024 * 10) / 10 + " KB</div></div>" +
        '<button class="link-btn" data-art-view="' + esc(it.job_id) + "/" + esc(it.filename) + '">预览</button>' +
        '<a class="link-btn" href="/api/artifacts/' + encodeURIComponent(it.job_id) + "/" + encodeURIComponent(it.filename) + '?download=1" target="_blank">下载</a></div>').join("")
        : '<div class="note">没有匹配产物</div>'), "", "artifacts");
    const search = () => { const nv = ($("#art-q") || {}).value || ""; openArtifactsWith([], jobId, templateId, nv.trim()); };
    const b = $("#art-search"); if (b) b.addEventListener("click", search);
    const exb = $("#art-export-dir");
    if (exb) exb.addEventListener("click", (e) => withBusy(e.currentTarget, "art:exportdir", "导出中…", async () => {
      try {
        const rr = await api("/api/artifacts/export-dir", { method: "POST", body: JSON.stringify({ job_id: jobId || "", template_id: templateId || "", kw: kw || "" }) });
        toast("已导出 " + (rr.count || 0) + " 个产物到 " + (rr.export_dir || ""), "ok");
      } catch (err) { toast(err.message, "err"); }
    }));
    $$("#layer [data-art-view]").forEach((el) => el.addEventListener("click", () => { const [jid, ...rest] = el.dataset.artView.split("/"); openArtifactPreview(jid, rest.join("/")); }));
  }

  async function openArtifactPreview(jobId, filename) {
    let r;
    try { r = await api("/api/artifacts/" + encodeURIComponent(jobId) + "/" + encodeURIComponent(filename)); }
    catch (e) { toast(e.message, "err"); return; }
    const body = '<div class="row" style="margin-bottom:8px"><span class="mono-sm">' + esc(jobId) + " / " + esc(r.filename) + " · " + r.size + " B" +
      (r.truncated ? " · 预览已截断（下载查看全文）" : "") + '</span><span class="spacer"></span>' +
      '<button class="btn ghost sm" id="art-back">返回列表</button>' +
      '<a class="btn sm" href="/api/artifacts/' + encodeURIComponent(jobId) + "/" + encodeURIComponent(filename) + '?download=1" target="_blank">下载</a></div>' +
      '<pre class="log" id="art-preview" style="white-space:pre-wrap;max-height:62vh;overflow:auto"></pre>';
    showDrawer("产物预览", r.filename, body, "", "artifact-preview");
    const pre = $("#art-preview");
    if (pre) pre.textContent = r.text || "";
    const back = $("#art-back"); if (back) back.addEventListener("click", () => openArtifacts(jobId));
  }

  // ------------------------------------------------------------------ 浮层
  function showDrawer(title, sub, body, foot, key) {
    closeLayer(true);
    S.drawer = key || "drawer";
    const layer = $("#layer");
    layer.innerHTML = '<div class="mask" id="mask"></div><aside class="drawer">' +
      '<div class="d-head"><div style="flex:1;min-width:0"><div class="d-title">' + esc(title) + '</div>' +
      '<div class="d-sub">' + esc(sub || "") + "</div></div>" +
      '<button class="icon-btn" id="d-close">' + ICON.x + "</button></div>" +
      '<div class="d-body">' + body + "</div>" +
      (foot ? '<div class="d-foot">' + foot + "</div>" : "") + "</aside>";
    $("#mask").addEventListener("click", () => closeLayer());
    $("#d-close").addEventListener("click", () => closeLayer());
  }

  function closeLayer(silent) {
    if (S.logTimer) { clearTimeout(S.logTimer); S.logTimer = null; }
    if (S.envTimer) { clearInterval(S.envTimer); S.envTimer = null; }
    if (S.envDetailTimer) { clearTimeout(S.envDetailTimer); S.envDetailTimer = null; }
    if (S.envLogTimer) { clearTimeout(S.envLogTimer); S.envLogTimer = null; }
    $("#layer").innerHTML = "";
    S.drawer = null;
    if (!silent) { /* 保持当前视图 */ }
  }

  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeLayer(); });

  // ------------------------------------------------------------------ 主题
  function toggleTheme() {
    const html = document.documentElement;
    const next = html.dataset.theme === "dark" ? "light" : "dark";
    html.dataset.theme = next;
    try { localStorage.setItem("hub-theme", next); } catch (e) {}
  }

  // ------------------------------------------------------------------ 启动
  window.addEventListener("hashchange", route);
  $("#btn-theme").addEventListener("click", toggleTheme);
  $("#btn-refresh").addEventListener("click", async () => {
    await loadOverview();
    if (S.view === "agents") { await loadAgents(); paintAgents(); }
    if (S.view === "jobs") await loadJobs();
    toast("已刷新");
  });
  try {
    const forced = new URLSearchParams(location.search).get("theme");
    const saved = forced || localStorage.getItem("hub-theme");
    if (saved === "light" || saved === "dark") document.documentElement.dataset.theme = saved;
  } catch (e) {}

  boot().catch((e) => {
    $("#view").innerHTML = '<div class="empty">' + ICON.x + "<span>连接服务失败：" + esc(e.message) + "</span></div>";
  });
})();
