(() => {
  const $ = (id) => document.getElementById(id);
  const state = { items: [], sites: [], page: "config", key: "", loaded: false, busy: false,
    editors: new Map(), filters: new Map(), reuseEdits: new Map(), reuseNames: new Map(), reuseSource: null,
    crossReuseTarget: "", routeToken: 0, templateToken: 0 };
  const pages = {
    config: ["活动配置", ""],
    stats: ["线上统计", "查看各活动的参与、奖品发放和剩余库存。"],
    audit: ["上线核对", "查找活动，核对每次上线和下线前后的数据。"],
  };
  const standalonePages = { reuse: ["活动复用", "reuseView"], help: ["帮助与支持", "helpView"] };
  const statuses = { live: ["进行中", "success"], scheduled: ["待开始", "info"],
    draft: ["草稿", "neutral"], offline: ["已下线", "warning"], ended: ["已结束", "neutral"] };
  const games = { wheel: "转盘", mystery_box: "盲盒", quiz: "风格测试", checkin: "签到", other: "其他玩法",
    group_buy: "拼团", assist: "好友助力", scratch: "刮刮卡", calendar: "倒数日历" };
  const themeChannels = [["primary", "主色"], ["secondary", "辅色"], ["background", "背景"], ["text", "文字"]];
  const hexColor = /^#(?:[0-9a-f]{3}|[0-9a-f]{6})$/i;
  const explicitColor = /#[0-9a-f]{3,8}(?![0-9a-f])|\b(?:rgb|hsl)a?\(|(?:红|橙|黄|绿|青|蓝|紫|粉|白|黑|灰|金|银|棕|米)色|[红橙黄绿青蓝紫粉白黑灰金银棕]{2,3}(?:配色|色调|搭配)|(?:主色(?:调)?|辅色|背景(?:色)?|文字(?:色)?|配色)\s*(?:用|为|是|选|偏|采用)\s*[红橙黄绿青蓝紫粉白黑灰金银棕]/i;
  const paletteAlternatives = {
    standard: [
      { style: "深海蓝", primary: "#234B88", secondary: "#6DB9D5", background: "#F1F6FC", text: "#172C49" },
      { style: "青柠绿", primary: "#236451", secondary: "#C6D877", background: "#F2F8EE", text: "#203A2D" },
      { style: "暖珊瑚", primary: "#A84032", secondary: "#F6B56A", background: "#FFF4EA", text: "#3E2823" },
    ],
    warm: [
      { style: "暖珊瑚", primary: "#A84032", secondary: "#F6B56A", background: "#FFF4EA", text: "#3E2823" },
      { style: "日落橙", primary: "#9D401C", secondary: "#F4BD51", background: "#FFF7E5", text: "#412C18" },
    ],
    fresh: [
      { style: "海盐蓝", primary: "#236680", secondary: "#A4D5E6", background: "#EDF8FA", text: "#1A3440" },
      { style: "青柠绿", primary: "#236451", secondary: "#C6D877", background: "#F2F8EE", text: "#203A2D" },
    ],
  };
  const samples = {
    "英国站盲盒": "给英国站新年倒计时做一个风格测试盲盒，头奖 50 英镑券共 50 张，二等奖 15 英镑券共 300 张，三等奖免邮 1000 张，每人整场 3 次机会，最多中 1 次，英语。",
    "巴西站周年庆": "给巴西站做个周年庆三人拼团，主色调热烈一点",
    "修改参与次数": "把当前活动每人参与次数改为 2 次，其他不变。",
    "追加头奖库存": "头奖库存追加 30 份",
    "填写结束时间": "结束时间改为当地时间 YYYY 年 MM 月 DD 日 HH:mm",
    "复制到其他站点": "把当前活动复制一份给日本站，时间和次数保持不变。",
    "概率超过 100%": "德国站做转盘，头奖中奖率 60%、二等奖 30%、三等奖 20%，每人 3 次机会。",
    "多站点需澄清": "加拿大和法国站都做一个黑五转盘，每人 3 次机会，法语英语都要支持。",
    "库存为负": "给英国站做转盘，头奖库存为 -10 份。",
    "排期倒序": "给英国站做转盘，12 月 10 日开始，12 月 1 日结束。",
    "人群需澄清": "给英国站做会员日转盘，仅高价值会员参加。",
  };
  const memberDayTitles = { en: "Members’ Day", fr: "Journée des membres", de: "Mitgliedertag", ja: "会員デー",
    es: "Día de los socios", pt: "Dia dos Membros", ar: "يوم الأعضاء", hi: "सदस्य दिवस", id: "Hari Anggota",
    it: "Giornata dei membri", ko: "회원의 날", nl: "Ledendag", pl: "Dzień członków", sv: "Medlemsdag", th: "วันสมาชิก" };
  const newYearTitles = { en: "New Year Countdown", fr: "Compte à rebours du Nouvel An", de: "Neujahrs-Countdown",
    ja: "新年カウントダウン", es: "Cuenta atrás de Año Nuevo", pt: "Contagem regressiva para o Ano Novo", ko: "새해 카운트다운" };
  const yearEndTitles = { en: "Year-End Sale", fr: "Offres de fin d’année", de: "Jahresend-Angebote",
    ja: "年末セール", es: "Ofertas de fin de año", pt: "Ofertas de fim de ano", ko: "연말 세일" };
  const eventTitles = { en: "Special Event", fr: "Événement spécial", de: "Sonderaktion", ja: "特別イベント",
    es: "Evento especial", pt: "Evento especial", ar: "فعالية خاصة", hi: "विशेष आयोजन", id: "Acara Spesial",
    it: "Evento speciale", ko: "특별 이벤트", nl: "Speciaal evenement", pl: "Wydarzenie specjalne", sv: "Specialevenemang", th: "กิจกรรมพิเศษ" };
  const format = new Intl.NumberFormat("zh-CN");
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[ch]);
  const num = (v) => format.format(v ?? 0);
  const code = (v) => '<code>' + esc(v) + '</code>';
  const tag = (label, tone = "neutral") => '<span class="badge badge-' + tone + '">' + esc(label) + '</span>';
  const stage = (key) => tag(...statuses[key]);
  const siteLabel = (region) => (state.sites.find((site) => site.region === region)?.name || region) + " · " + region;
  const localInput = (v) => (v || "").slice(0, 19);
  const dateLabel = (v) => v ? v.slice(0, 16).replace("T", " ") : "—";
  const stamp = (v) => new Date(v).toLocaleString("zh-CN", { hour12: false });
  const actionName = (type) => type === "restore" ? "恢复版本" : type === "offline" ? "下线" : "上线";
  const promptButtons = (labels) => labels.map((label) => '<button class="btn btn-small" type="button" data-prompt="' +
    esc(label) + '">' + esc(label) + '</button>').join("");
  const getEditor = () => state.editors.get(state.key);
  const sameSiteReuse = () => $("reuseMode").querySelector(":checked").value === "same";

  function notice(id, text, tone = "info") {
    const node = $(id);
    node.className = "notice notice-" + tone;
    node.textContent = text;
    node.hidden = !text;
  }

  async function requestJson(url, body, headers = {}, method = body === undefined ? "GET" : "POST") {
    const options = { method, headers };
    if (body !== undefined) {
      options.headers = { "Content-Type": "application/json", ...headers };
      options.body = JSON.stringify(body);
    }
    const response = await fetch(url, options).catch(() => { throw new Error("无法连接运营服务，请刷新后重试。"); });
    const result = await response.json().catch(() => null);
    if (!response.ok || !result) throw new Error(result?.detail || "请求失败（HTTP " + response.status + "）");
    return result;
  }
  const request = (path = "", body, headers, method) => requestJson("/api/ops/catalog" + path, body, headers, method);

  function controls() {
    for (const id of ["refreshOpsBtn", "runPromptBtn", "validateEditedJsonBtn"]) $(id).disabled = state.busy;
    const edit = getEditor();
    const draftUnavailable = state.busy || !edit?.raw.trim() || Boolean(edit?.rejected);
    $("saveBtn").disabled = draftUnavailable || Boolean(edit?.item && !edit.dirty);
    $("previewPlayBtn").disabled = draftUnavailable;
    $("stockRehearsalBtn").disabled = draftUnavailable;
    $("runPromptBtn").classList.toggle("btn-primary", !edit?.dirty || Boolean(edit?.rejected));
    $("reviewDraftBtn").hidden = !edit?.proposal && !edit?.rejected;
    $("reviewDraftBtn").textContent = edit?.rejected ? "查看校验结果" : "查看草稿核对";
    const canResumeDraft = edit?.rejected?.fromPrompt && edit.proposal?.validation?.passed &&
      edit.raw === JSON.stringify(edit.proposal.config, null, 2);
    $("dismissPromptBtn").hidden = !canResumeDraft;
    $("dismissPromptBtn").disabled = state.busy;
    $("clearDraftBtn").hidden = !edit?.dirty || Boolean(edit.item);
    $("clearDraftBtn").disabled = state.busy;
    for (const btn of document.querySelectorAll("[data-action], [data-restore-version], [data-theme-choice]")) btn.disabled = state.busy;
    if (edit?.rejected && state.page === "config") {
      for (const btn of $("editActions").querySelectorAll("[data-action='publish']")) btn.disabled = true;
    }
    $("cloneSiteBtn").disabled = state.busy || $("cloneTemplate").disabled ||
      !$("sourceActivity").value || !$("cloneRegionSelect").value || !$("cloneTemplate").value.trim();
    $("fillReuseExampleBtn").hidden = !sameSiteReuse();
    $("fillReuseExampleBtn").disabled = state.busy || !state.reuseSource;
  }

  async function act(id, work) {
    if (state.busy) return;
    state.busy = true;
    controls();
    notice(id, "");
    try { await work(); }
    catch (error) { notice(id, error.message, "error"); }
    finally { state.busy = false; controls(); }
  }

  function modelBadge() {
    const session = $("sessionApiKey").value.trim();
    $("llmStatusBadge").className = "badge badge-" + (session || state.llm ? "success" : "neutral");
    $("llmStatusBadge").textContent = session ? "会话密钥" : state.llm ? "模型已配置" : "本地解析";
  }

  async function loadCatalog() {
    const data = await request();
    Object.assign(state, { items: data.items, sites: data.sites, llm: data.llm_configured,
      canDeleteDrafts: data.can_delete_drafts, loaded: true });
    modelBadge();
  }

  function go(hash) {
    if (location.hash !== hash) history.pushState(null, "", hash);
    return showRoute(true);
  }

  async function showRoute(focus = false) {
    const token = ++state.routeToken;
    const [route, key] = location.hash.slice(1).split("/");
    const aliases = { workspace: "config", "site-reuse": "reuse", "live-stats": "stats", snapshotCard: "audit" };
    const page = aliases[route] || route;
    state.page = Object.hasOwn(pages, page) || Object.hasOwn(standalonePages, page) ? page : "config";
    state.key = Object.hasOwn(pages, state.page) && key && /^[a-z0-9]{1,32}$/.test(key) ? key : "";
    const view = standalonePages[state.page]?.[1] || (!state.key ? "listView" : state.page === "config" ? "editView" : "detailView");
    for (const id of ["listView", "editView", "reuseView", "detailView", "helpView"]) $(id).hidden = id !== view;
    $("currentSection").textContent = (pages[state.page] || standalonePages[state.page])[0];
    $("refreshOpsBtn").hidden = view === "helpView";
    $("previewPlayBtn").hidden = view !== "editView" || !getEditor();
    $("previewPlayLink").hidden = true;
    for (const link of document.querySelectorAll('.section-nav a, .sidebar-links a[href="#help"], .account-link[href="#help"]')) {
      if (link.hash === "#" + state.page) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    if (focus) window.scrollTo(0, 0);
    if (view === "helpView") {
      notice("notice", "");
      if (focus) $("helpTitle").focus({ preventScroll: true });
      return;
    }
    if (view === "editView" && !getEditor()) {
      $("editTitle").textContent = "载入活动…";
      for (const id of ["editStatus", "editActions"]) $(id).replaceChildren();
      $("editView").querySelector(".editor-grid").hidden = true;
    }
    try {
      if (!state.loaded || view === "listView") await loadCatalog();
      if (token !== state.routeToken) return;
      if (view === "listView") showList();
      if (view === "reuseView") showReuse();
      if (view === "editView") {
        if (!getEditor()) {
          const item = state.key === "new" ? null : await request("/" + state.key);
          if (token !== state.routeToken) return;
          state.editors.set(state.key, createEditor(item));
        }
        showEditor();
      }
      if (view === "detailView") {
        $("detailTitle").textContent = "加载活动…";
        for (const id of ["detailMeta", "detailActions", "detailContent"]) $(id).replaceChildren();
        const item = await request("/" + state.key);
        if (token !== state.routeToken) return;
        showDetail(item);
      }
      if (focus) $(view).querySelector("h1").focus({ preventScroll: true });
      controls();
    } catch (error) {
      if (token === state.routeToken) notice("notice", error.message, "error");
    }
  }

  function options(select, entries, placeholder, current = select.value) {
    select.replaceChildren(new Option(placeholder, ""), ...entries.map(([value, label]) => new Option(label, value)));
    if (entries.some(([value]) => value === current)) select.value = current;
  }

  const td = (value, cls = "") => '<td class="' + cls + '">' + value + '</td>';
  const numeric = (value) => td(num(value), "number");

  function table(headers, rows, classes = "") {
    return '<div class="table-scroll ' + classes + '"><table class="data-table"><thead><tr>' +
      headers.map(([label, cls = ""]) => '<th class="' + cls + '" scope="col">' + esc(label) + "</th>").join("") +
      "</tr></thead><tbody>" + rows.map((row) => "<tr>" + row.join("") + "</tr>").join("") + "</tbody></table></div>";
  }

  function activityAudience(audience) {
    if (!audience) return "—";
    if (audience.mode === "percent") return "按比例 " + audience.percent + "%";
    if (audience.mode === "users") return "指定 " + (audience.size ?? audience.users.length) + " 位用户";
    return "全部用户";
  }

  function audienceChangeText(delta) {
    return delta ? "名单成员有变化，新增 " + num(delta.added) + " 人，移除 " + num(delta.removed) + " 人。" : "";
  }

  const actionButton = (item, action, label) => '<button type="button" class="btn btn-small' +
    (action === "offline" || action === "delete" ? " btn-danger" : "") + '" data-action="' + action +
    '" data-key="' + esc(item.id) + '">' + esc(label) + '</button>';
  const canDelete = (item) => state.canDeleteDrafts && item.status === "draft" && !item.version;

  function publishActions(item) {
    const actions = [];
    if (!item.enabled || item.pending) {
      actions.push(actionButton(item, "publish", item.enabled ? "更新生效" : "上线"));
    }
    if (item.enabled && item.status !== "ended") actions.push(actionButton(item, "offline", "下线"));
    if (canDelete(item)) actions.push(actionButton(item, "delete", "删除草稿"));
    return actions.join("");
  }

  function row(item) {
    const href = "#" + state.page + "/" + item.id;
    const site = state.sites.find((entry) => entry.region === item.region);
    const fields = [
      td('<div class="activity-cell"><a class="text-link" href="' + href + '"><strong>' + esc(item.name) +
        '</strong></a><span class="muted">' + esc(item.activity_id) + '</span></div>'),
      td('<div>' + esc(site?.name || item.region) + '</div><div class="muted">' + esc(item.region) + '</div>', "list-site"),
      td('<div class="status-cell">' + stage(item.status) + (item.pending ? tag("待生效", "warning") : "") + '</div>'),
    ];
    const config = state.page === "config";
    const detailLink = '<a class="btn btn-small" href="' + href + '" aria-label="' +
      (config ? "管理 " : "查看详情 ") + esc(item.name) + '">' + (config ? "管理" : "详情") +
      ' <span aria-hidden="true">→</span></a>';
    const detail = td(config && canDelete(item)
      ? '<div class="actions list-row-actions">' + detailLink + actionButton(item, "delete", "删除草稿") + '</div>'
      : detailLink, "list-action");
    if (state.page === "stats") return [...fields, numeric(item.total_draws), numeric(item.unique_users), numeric(item.issued), detail];
    if (state.page === "audit") return [...fields, td(item.last_action
      ? esc(actionName(item.last_action.type) + " · " + stamp(item.last_action.at)) : "暂无上线记录"), detail];
    const window = item.time_window;
    return [...fields,
      td('<div class="window-cell"><span>' + esc(dateLabel(window.start)) + '</span><span class="window-divider">至</span><span>' +
        esc(dateLabel(window.end)) + '</span></div><div class="muted">' + esc(window.timezone) + '</div>', "list-schedule"),
      td(esc(activityAudience(item.audience)), "list-audience"),
      detail,
    ];
  }

  function currentFilter() {
    if (!state.filters.has(state.page)) state.filters.set(state.page, { keyword: "", region: "", status: "", page: 1 });
    return state.filters.get(state.page);
  }

  function renderList() {
    const filter = currentFilter();
    const query = filter.keyword.trim().toLowerCase();
    const matching = state.items.filter((item) =>
      (!filter.region || filter.region === item.region) &&
      (!query || [item.name, item.activity_id, item.id].some((v) => v.toLowerCase().includes(query))));
    const counts = { "": matching.length };
    for (const item of matching) counts[item.status] = (counts[item.status] || 0) + 1;
    for (const button of $("statusFilters").children) {
      const status = button.dataset.status;
      button.setAttribute("aria-pressed", filter.status === status);
      button.lastElementChild.textContent = num(counts[status]);
    }
    const results = filter.status ? matching.filter((item) => item.status === filter.status) : matching;
    const limit = 12;
    const max = Math.max(1, Math.ceil(results.length / limit));
    filter.page = Math.min(max, Math.max(1, filter.page));
    const offset = (filter.page - 1) * limit;
    const headers = [["活动名称"], ["站点", "list-site"], ["状态"]];
    if (state.page === "stats") headers.push(["总参与", "number"], ["去重用户", "number"], ["已发放", "number"]);
    else if (state.page === "audit") headers.push(["最近一次操作"]);
    else headers.push(["活动时间（当地）", "list-schedule"], ["参与人群", "list-audience"]);
    headers.push(["操作", "list-action"]);
    $("activityRows").innerHTML = results.length ? table(headers, results.slice(offset, offset + limit).map(row), "list-table " + state.page + "-list")
      : '<p class="empty">' + (state.items.length ? "没有符合条件的活动" : "还没有活动") + '</p>';
    $("resultCount").textContent = "共 " + num(results.length) + " 项活动";
    $("pageNumber").textContent = filter.page + " / " + max;
    $("prevPage").disabled = filter.page === 1;
    $("nextPage").disabled = filter.page === max;
    $("clearFilters").disabled = !(filter.keyword || filter.region || filter.status);
    controls();
  }

  function showList() {
    [$("listTitle").textContent, $("listSubtitle").textContent] = pages[state.page];
    $("listSubtitle").hidden = !pages[state.page][1];
    $("newLink").hidden = state.page !== "config";
    const filter = currentFilter();
    $("keyword").value = filter.keyword;
    options($("regionFilter"), state.sites.map((site) => [site.region, siteLabel(site.region)]), "全部站点", filter.region);
    renderList();
  }

  function filterInput() {
    Object.assign(currentFilter(), { keyword: $("keyword").value, region: $("regionFilter").value, page: 1 });
    renderList();
  }

  function createEditor(item, proposal = null) {
    const config = proposal?.config || item?.config;
    return {
      item, proposal: proposal || (item ? { ...item, validation: { passed: true } } : null),
      name: proposal?.name || item?.name || "", audience: proposal?.audience || item?.audience_settings || { mode: "all" },
      start: localInput(config?.time_window?.start), end: localInput(config?.time_window?.end),
      zone: config?.time_window?.timezone || "", raw: config ? JSON.stringify(config, null, 2) : "",
      prompt: "", dirty: Boolean(proposal), aiOpen: !proposal,
    };
  }

  function editHint(edit) {
    $("saveHint").textContent = edit.dirty ? "配置有未保存的更改" :
      edit.item?.pending ? "草稿已保存，待更新生效。" : edit.item?.enabled ? "当前配置已发布。" :
      edit.item?.version ? "活动已下线。" : edit.item ? "草稿已保存，待上线。" : "可先用一句话生成配置。";
    $("percentField").hidden = $("audienceMode").value !== "percent";
    $("usersField").hidden = $("audienceMode").value !== "users";
  }

  function consumerLink(item) {
    return item.version ? '<a class="btn btn-small" href="/?activity=' + esc(item.id) +
      '" rel="noopener" target="_blank">打开正式活动 ↗</a>' : "";
  }

  function showEditor() {
    const edit = getEditor();
    const item = edit.item;
    const grid = $("editView").querySelector(".editor-grid");
    grid.hidden = false;
    $("previewPlayBtn").hidden = false;
    $("previewPlayLink").hidden = true;
    notice("previewFeedback", "");
    clearStockRehearsal();
    $("editTitle").textContent = item ? item.name : "新建活动";
    const region = item?.region || edit.proposal?.config?.region;
    $("editStatus").innerHTML = (item ? stage(item.status) : tag("草稿")) +
      (region ? '<span class="muted">' + esc(siteLabel(region)) + '</span>' : "") +
      (item?.pending ? tag("有待生效变更", "warning") : "");
    $("editActions").innerHTML = item ? publishActions(item) + consumerLink(item) : "";
    const issues = item?.release_review?.issues || [];
    const nameIssue = issues.find((issue) => issue.path === "name");
    const releaseIssue = (!item?.enabled || item.pending) && issues[0];
    notice("releaseNotice", nameIssue ? nameIssue.message : releaseIssue ? "草稿已保存。上线前请处理：" + releaseIssue.message
      : item?.pending ? "草稿已保存，线上仍使用当前生效配置。点击「更新生效」核对具体改动。" : "",
      nameIssue || releaseIssue ? "warning" : "info");
    $("activityName").value = edit.name;
    $("startTime").value = edit.start;
    $("endTime").value = edit.end;
    $("timezone").value = edit.zone;
    $("audienceMode").value = edit.audience.mode;
    $("audiencePercent").value = edit.audience.percent ?? 10;
    $("audienceUsers").value = (edit.audience.users || []).join("\n");
    $("rawDraftEditor").value = edit.raw;
    $("promptInput").value = edit.prompt;
    notice("promptFeedback", "");
    $("aiTitle").textContent = item ? "一句话修改" : "一句话配置";
    $("promptHint").hidden = !item;
    $("runPromptBtn").textContent = item ? "生成修改草稿" : "生成草稿";
    $("promptInput").placeholder = item ? "例如：把每人参与次数改为 2 次，其余保持原样。" :
      "描述目标站点、玩法、奖品、参与次数和活动时间。";
    $("promptSamples").innerHTML = promptButtons(item
      ? ["修改参与次数", "追加头奖库存", "填写结束时间", "复制到其他站点"] : ["英国站盲盒", "巴西站周年庆"]);
    $("promptCasePanel").hidden = Boolean(item);
    $("aiPanel").open = edit.aiOpen;
    editHint(edit);
    showProposal(edit.rejected || edit.noChange || edit.proposal);
    controls();
  }

  function captureEdit(dirty = true) {
    const edit = getEditor();
    if (!edit || $("editView").hidden) return;
    const mode = $("audienceMode").value;
    const audience = { mode };
    if (mode === "percent") audience.percent = Number($("audiencePercent").value);
    if (mode === "users") audience.users = $("audienceUsers").value.split(/\r?\n/).map((user) => user.trim()).filter(Boolean);
    Object.assign(edit, { name: $("activityName").value, start: $("startTime").value, end: $("endTime").value,
      zone: $("timezone").value, audience, raw: $("rawDraftEditor").value, prompt: $("promptInput").value,
      aiOpen: $("aiPanel").open, dirty: dirty || edit.dirty });
    editHint(edit);
    if (dirty) {
      $("previewPlayLink").hidden = true;
      notice("previewFeedback", "");
      clearStockRehearsal();
    }
    if (dirty && edit.noChange) {
      delete edit.noChange;
      showProposal(edit.proposal);
      notice("promptFeedback", "");
    }
    if (dirty && edit.proposal && !edit.rejected) {
      $("draftStatusTag").className = "badge badge-warning";
      $("draftStatusTag").textContent = "改动待校验";
    }
    controls();
  }

  function rules(summary) {
    if (!summary) return '<p class="muted">暂无规则摘要。</p>';
    return '<div class="rule-summary">' + summary.split("\n").filter(Boolean).map((line) => {
      const heading = line.match(/^【([^】]+)】(.*)$/);
      const rule = (text) => esc(text.replace(/玩法类型 ([a-z_]+)/, (_, game) => "玩法 " + (Object.hasOwn(games, game) ? games[game] : game)));
      return "<p>" + (heading ? "<strong>" + esc(heading[1]) + "</strong>" + rule(heading[2]) : esc(line)) + "</p>";
    }).join("") + "</div>";
  }

  function changes(rows) {
    const view = (value) => value == null ? "—" : typeof value === "string" ? value : JSON.stringify(value);
    return table([["字段"], ["变更前"], ["变更后"]], rows.map((item) => {
      const label = changeLabel(item.path);
      const value = (data) => item.path.startsWith("time_window.") ? view(data).replace("T", " ") : view(data);
      return [td(label ? esc(label) : code(item.path)), td(esc(value(item.before))), td(esc(value(item.after)))];
    }));
  }

  function issueList(issues) {
    return "<ul>" + issues.map((item) => "<li>" + (item.path ? code(item.path) + " " : "") +
      esc(item.message || item) + "</li>").join("") + "</ul>";
  }

  function themePreview(theme, editor) {
    const swatches = themeChannels.filter(([field]) => typeof theme?.[field] === "string" && hexColor.test(theme[field]));
    const options = editor?.rejected ? [] : editor?.paletteOptions || [];
    if (!swatches.length && !options.length) return "";
    const style = theme?.style === "modern-festive" ? "现代节庆" : theme?.style;
    return '<section class="theme-preview"><h3>活动主题' + (typeof style === "string" && style ?
      ' <span class="muted">' + esc(style) + '</span>' : '') + '</h3>' +
      (options.length ? '<div class="theme-choices" role="group" aria-label="选择主题配色">' + options.map((item, index) =>
        '<button class="theme-choice" type="button" data-theme-choice="' + index + '" aria-pressed="' + (index === editor.selectedPalette) +
        '"><span>' + esc(item.label) + '</span><span class="theme-choice-colors" aria-hidden="true">' + themeChannels.map(([field]) =>
          '<span style="background-color:' + esc(item.theme[field]) + '"></span>').join("") + '</span></button>').join("") + '</div>' : '') +
      (swatches.length ? '<ul class="theme-swatches">' + swatches.map(([field, label]) =>
        '<li><span class="theme-chip" style="background-color:' + esc(theme[field]) + '" aria-hidden="true"></span>' +
        '<span>' + label + ' ' + code(theme[field].toUpperCase()) + '</span></li>').join("") + '</ul>' : '') + '</section>';
  }

  function setPaletteOptions(editor, theme, requestText) {
    const text = requestText.normalize("NFKC");
    if (explicitColor.test(text)) return;
    const tone = /热烈|热情|庆典感/.test(text) ? "warm" : /清新|清爽/.test(text) ? "fresh" : "standard";
    const hasPalette = themeChannels.every(([field]) => typeof theme?.[field] === "string" && hexColor.test(theme[field]));
    editor.paletteOptions = hasPalette ? [{ label: "生成配色", theme }] : [];
    editor.selectedPalette = hasPalette ? 0 : -1;
    for (const candidate of paletteAlternatives[tone]) {
      if (hasPalette && themeChannels.every(([field]) => candidate[field].toLowerCase() === theme[field].toLowerCase())) continue;
      editor.paletteOptions.push({ label: candidate.style, theme: candidate });
      if (editor.paletteOptions.length === 3) break;
    }
  }

  function showProposal(proposal) {
    $("draftStatusTag").hidden = !proposal;
    if (!proposal) {
      $("draftOverview").innerHTML = '<p class="muted">填写一句话需求后，可在这里核对规则和奖品。</p>';
      return;
    }
    const validation = proposal.validation;
    const clarification = proposal.status === "clarification_required";
    const failed = !validation?.passed;
    const noChange = proposal.status === "no_change";
    const releaseIssues = proposal.current_status ? proposal.release_review?.issues || [] : [];
    const tone = noChange ? "neutral" : failed && !clarification ? "error" : clarification || releaseIssues.length ? "warning" : "success";
    $("draftStatusTag").className = "badge badge-" + tone;
    $("draftStatusTag").textContent = noChange ? "无变更" : clarification ? "需要澄清" : failed ? "校验拦截" :
      releaseIssues.length ? "上线受限" : "校验通过";
    const questions = proposal.questions || [];
    const issues = [...(proposal.issues || []), ...(validation?.errors || []), ...(clarification ? [] : questions)];
    const assumptions = Array.isArray(proposal.config?.assumptions)
      ? proposal.config.assumptions.filter((item) => item && typeof item === "object") : [];
    $("draftOverview").innerHTML = '<div class="stack">' +
      (proposal.current_status ? '<div class="heading-meta">当前活动 ' + stage(proposal.current_status) +
        (proposal.current_version ? '<span class="muted">v' + esc(proposal.current_version) + '</span>' : "") + '</div>' : "") +
      (noChange ? '<p class="muted">当前草稿已是目标值，无需保存或发布本次请求。</p>' : "") +
      (issues.length ? '<div class="notice notice-' + tone + '">' + issueList(issues) + "</div>" : "") +
      (clarification && questions.length ? '<section class="clarification"><h3>请先确认</h3>' + issueList(questions) +
        '<button class="btn btn-small" type="button" data-return-to-prompt>补充需求</button></section>' : "") +
      (releaseIssues.length ? '<div class="notice notice-warning"><strong>上线前需解决</strong>' + issueList(releaseIssues) + '</div>' : "") +
      (proposal.changes?.length && proposal.current_status ? '<section><h3>本次变更</h3>' + changes(proposal.changes) + '</section>' : "") +
      (proposal.release_review?.status && proposal.current_status && !releaseIssues.length &&
        (proposal.changes || []).some((change) => change.path.startsWith("time_window.")) ?
        '<div class="heading-meta">确认后 ' + stage(proposal.release_review.status) + '</div>' : "") +
      (proposal.used_fallback && !failed && !noChange ? '<p class="muted">本地解析生成，请核对草稿。</p>' : "") +
      (validation?.warnings?.length ? '<div class="notice notice-warning">' + issueList(validation.warnings) + "</div>" : "") +
      (proposal.rule_summary ? rules(proposal.rule_summary) : "") +
      themePreview(proposal.config?.theme, getEditor()) +
      (assumptions.length ? '<details><summary>生成时补全 · ' + num(assumptions.length) + " 项</summary>" +
        table([["字段"], ["当前取值"], ["补全依据"]], assumptions.map((a) => {
          const label = typeof a.path === "string" && changeLabel(a.path);
          return [td(label ? esc(label) : code(a.path)), td(esc(a.value)), td(esc(a.reason))];
        })) + "</details>" : "") +
      (proposal.changes?.length && !proposal.current_status ? '<details><summary>变更差异 · ' + num(proposal.changes.length) + " 项</summary>" +
        changes(proposal.changes) + "</details>" : "") + "</div>";
  }

  function editPayload() {
    captureEdit(false);
    const edit = getEditor();
    let config;
    try { config = JSON.parse(edit.raw); }
    catch { throw new Error("请先生成草稿，或在技术配置中填写有效的 JSON。"); }
    if (!config || Array.isArray(config) || typeof config !== "object") throw new Error("配置必须是 JSON 对象。");
    const window = edit.proposal?.config?.time_window;
    const normalize = (value) => value.length === 16 ? value + ":00" : value;
    const hasTimeEdit = !window || normalize(edit.start) !== normalize(localInput(window.start)) ||
      normalize(edit.end) !== normalize(localInput(window.end)) || edit.zone !== window.timezone;
    return {
      id: edit.item?.id, revision: edit.item?.revision, config, audience: edit.audience,
      name: edit.name || config.copy?.[config.default_locale]?.title || config.activity_id,
      ...(hasTimeEdit && edit.start && edit.end && edit.zone
        ? { time_window: { start: edit.start, end: edit.end, timezone: edit.zone } } : {}),
    };
  }

  function acceptProposal(result, prior, key, keepSettings = false) {
    delete prior.noChange;
    if (result.status === "no_change") {
      delete prior.rejected;
      prior.noChange = result;
      if (state.key === key && state.page === "config") showProposal(result);
      return;
    }
    if (!result.validation?.passed) {
      prior.rejected = result;
      if (state.key === key && state.page === "config") showProposal(result);
      return;
    }
    const edit = createEditor(prior.item, result);
    edit.prompt = prior.prompt;
    edit.aiOpen = prior.aiOpen;
    if (!edit.item && result.requestText) setPaletteOptions(edit, result.config.theme, result.requestText);
    else if (prior.paletteOptions) {
      edit.paletteOptions = prior.paletteOptions;
      edit.selectedPalette = prior.selectedPalette;
    }
    const priorRegion = prior.proposal?.config?.region;
    if (keepSettings && (!priorRegion || priorRegion === result.config.region)) {
      edit.name = prior.name || edit.name;
      if (edit.audience.mode === "all") edit.audience = prior.audience;
      const priorWindow = prior.proposal?.config?.time_window;
      if (priorWindow && (prior.zone !== priorWindow.timezone ||
        localInput(priorWindow.start).slice(0, 16) !== prior.start.slice(0, 16) ||
        localInput(priorWindow.end).slice(0, 16) !== prior.end.slice(0, 16))) {
        Object.assign(edit, { start: prior.start, end: prior.end, zone: prior.zone });
      }
    }
    state.editors.set(key, edit);
    if (state.key === key && state.page === "config") showEditor();
  }


  function sourceOptions() {
    const region = $("sourceRegion").value;
    options($("sourceActivity"), state.items.filter((item) => item.region === region).map((item) =>
      [item.id, item.name + " · " + statuses[item.status][0]]), "请选择源活动");
    $("sourceActivity").disabled = !region;
    reuseTargetOptions();
  }

  function reuseTargetOptions() {
    const region = $("sourceRegion").value;
    const same = sameSiteReuse();
    const target = $("cloneRegionSelect");
    const sites = region ? state.sites.filter((site) => same ? site.region === region : site.region !== region) : [];
    options(target, sites.map((site) => [site.region, siteLabel(site.region) + " · " + site.currency]),
      same ? "与源站点相同" : "请选择目标站点", same ? region : state.crossReuseTarget);
    target.disabled = same || !region;
    $("reuseModeHint").textContent = same ? "沿用源活动已生效的规则和人群，填一个新名称即可生成草稿。" :
      "复制源活动规则，在目标站点生成新草稿，并设置该站点的默认语言。";
  }

  function showReuse() {
    const present = new Set(state.items.map((item) => item.region));
    options($("sourceRegion"), state.sites.filter((site) => present.has(site.region)).map((site) =>
      [site.region, siteLabel(site.region)]), "请选择源站点");
    sourceOptions();
    loadTemplate();
  }

  function reuseSelection() {
    const source = state.items.find((item) => item.id === $("sourceActivity").value);
    const target = $("cloneRegionSelect").value;
    if (!source || !target) return null;
    return { source, target, id: `${source.id}/${source.revision}/${target}` };
  }

  async function loadTemplate() {
    const token = ++state.templateToken;
    const selection = reuseSelection();
    const input = $("cloneTemplate");
    const same = sameSiteReuse();
    state.reuseSource = null;
    $("templateTitle").textContent = same ? "新活动草稿" : "新活动模板";
    $("reuseNameFields").hidden = !same;
    $("reuseName").disabled = true;
    $("reuseName").value = state.reuseNames.get(selection?.id) || "";
    $("reusePlan").hidden = true;
    $("reuseTemplateDetails").open = !same;
    $("reuseTemplateSummary").hidden = !same;
    $("templateField").hidden = !selection;
    $("reuseTemplateEmpty").hidden = Boolean(selection);
    notice("cloneError", "");
    const edited = state.reuseEdits.get(selection?.id);
    input.value = same ? "" : edited ?? "";
    input.disabled = same || !selection || edited === undefined;
    controls();
    if (!selection) return;
    const { source, target } = selection;
    const site = state.sites.find((entry) => entry.region === target);
    $("cloneTemplateHint").textContent = same ?
      "默认排到活动当地七天后的 10:00–22:00。常见节点用对应标题，其余用通用当地语言标题。" :
      `日期和钟点默认沿用源活动，按${site.name}当地时间（${site.timezone}）理解。` +
      `优惠券等货币奖品使用 ${site.currency}，面额数字沿用。请在草稿中核对面额，并在试玩中检查消费者文案。`;
    if (!same && edited !== undefined) return;
    input.placeholder = "正在准备复用模板…";
    try {
      if (same) {
        $("reuseSourceLocale").textContent = "正在读取源活动语言和时区…";
        const item = await request("/" + source.id);
        if (token !== state.templateToken) return;
        if (item.revision !== source.revision) throw new Error("源活动已变化，请刷新后重试。");
        state.reuseSource = item.active_config || item.config;
        const locale = state.reuseSource.default_locale;
        let language = locale;
        try { language = new Intl.DisplayNames(["zh-CN"], { type: "language" }).of(locale); } catch {}
        $("reuseSourceLocale").textContent = `消费者默认语言：${language}（${locale}）。沿用源活动时区 ${state.reuseSource.time_window.timezone}。`;
        $("reuseName").disabled = false;
        input.placeholder = "输入中文名称后会填入可编辑模板。";
        updateSameSiteTemplate();
      } else {
        const data = await request("/" + source.id + "/template?target_region=" + encodeURIComponent(target));
        if (token !== state.templateToken) return;
        input.value = data.template;
        input.disabled = false;
      }
    } catch (error) {
      if (token === state.templateToken) {
        input.placeholder = "";
        notice("cloneError", error.message, "error");
      }
    }
    controls();
  }

  function sameSiteTemplate(name, config) {
    const today = new Intl.DateTimeFormat("sv-SE", { timeZone: config.time_window.timezone,
      year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
    const date = new Date(today + "T00:00:00Z");
    date.setUTCDate(date.getUTCDate() + 7);
    const day = date.toISOString().slice(0, 10);
    const locale = config.default_locale.toLowerCase().split("-")[0];
    const recognizedTitle = /会员/.test(name) ? memberDayTitles[locale] :
      /新年|元旦/.test(name) ? newYearTitles[locale] : /年末|年终/.test(name) ? yearEndTitles[locale] : "";
    const title = locale === "zh" ? name : recognizedTitle || eventTitles[locale] || config.copy?.[config.default_locale]?.title || eventTitles.en;
    const count = config.per_user_draws ?? config.limits.per_user_draws;
    return [`活动名称：${name}`, `消费者标题：${title}`, `每人次数：${count}`,
      `开始时间：${day} 10:00`, `结束时间：${day} 22:00`].join("\n");
  }

  function showReusePlan(template) {
    const fields = new Map(template.split("\n").map((line) => line.split(/[:：](.*)/s, 2).map((part) => part.trim())));
    const pairs = [["消费者标题", fields.get("消费者标题")], ["建议排期", `${fields.get("开始时间") || "—"} 至 ${fields.get("结束时间") || "—"}`],
      ["每人次数", fields.get("每人次数")]];
    $("reusePlan").innerHTML = pairs.map(([label, value]) => `<dt>${label}</dt><dd>${esc(value || "—")}</dd>`).join("");
    $("reusePlan").hidden = !template.trim();
  }

  function updateSameSiteTemplate() {
    const selection = reuseSelection();
    if (!selection || !state.reuseSource) return;
    const name = $("reuseName").value.trim();
    const manual = state.reuseEdits.get(selection.id);
    $("cloneTemplate").value = name ? manual ?? sameSiteTemplate(name, state.reuseSource) : "";
    $("cloneTemplate").disabled = !name;
    showReusePlan($("cloneTemplate").value);
    controls();
  }

  function crossSitePrompt(text) {
    const normalized = text.normalize("NFKC");
    const match = normalized.match(/(?:复制|复用|克隆)(?:\s*(?:一份|一个|一次))?\s*(?:到|至|给)\s*([^,。;!?]+)/u);
    if (!match) return null;
    const destination = match[1].trim();
    const site = state.sites.find(({ name }) => destination.startsWith(name.split("（")[0].replace(/站$/, "")));
    if (!site) throw new Error("请写明目标站点，例如「把当前活动复制一份给日本站」。");
    const clauses = normalized.split(/[,。;!?]/u).map((clause) => clause.trim());
    const currency = clauses.map((clause) => clause.match(/^币种\s*(?:换成|改成|改为|为|用)\s*(.+)$/u)?.[1]).find(Boolean);
    if (currency && ![site.currency, new Intl.DisplayNames(["zh-CN"], { type: "currency" }).of(site.currency)].includes(currency)) {
      throw new Error(site.name + "使用 " + site.currency + "。请核对需求中的币种。");
    }
    const languageList = clauses.find((clause) => /^(?:[\p{Script=Han}]+语)(?:(?:和|及|、)[\p{Script=Han}]+语)*$/u.test(clause));
    if (languageList) {
      const labels = new Intl.DisplayNames(["zh-CN"], { type: "language" });
      const locales = site.locales.map((locale) => labels.of(locale));
      const requested = languageList.split(/和|及|、/u);
      if (requested.length !== locales.length || requested.some((language) => !locales.includes(language))) {
        throw new Error("目标站点的语言为 " + locales.join("、") + "。请先用「活动复用」创建草稿，再核对需要调整的语言。");
      }
    }
    const dateRange = normalized.match(/(?:从|自)\s*(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*日\s*(?:到|至)\s*(?:(\d{4})\s*年\s*)?(\d{1,2})\s*月\s*(\d{1,2})\s*日/u);
    if (/\d+\s*月\s*\d+\s*日|\d{1,2}:\d{2}/u.test(normalized) &&
        (!dateRange || /\d{1,2}:\d{2}/u.test(normalized))) {
      throw new Error("请在「活动复用」模板填写完整的开始和结束时间。");
    }
    const campaign = destination.match(/用于\s*(.+)$/u)?.[1];
    return { site, dateRange, campaign };
  }

  function applyReusePrompt(template, { site, dateRange, campaign }) {
    if (campaign) template = template.replace(/^活动名称[:：].*$/mu, () => "活动名称：" + site.name + " · " + campaign);
    if (!dateRange) return template;
    const sourceYear = Number(template.match(/^开始时间[:：]\s*(\d{4})-/mu)?.[1]);
    const startYear = Number(dateRange[1]) || sourceYear;
    const endYear = Number(dateRange[4]) || startYear;
    const date = (year, month, day) => [year, month.padStart(2, "0"), day.padStart(2, "0")].join("-");
    return template
      .replace(/^开始时间[:：].*$/mu, () => "开始时间：" + date(startYear, dateRange[2], dateRange[3]) + " 00:00:00")
      .replace(/^结束时间[:：].*$/mu, () => "结束时间：" + date(endYear, dateRange[5], dateRange[6]) + " 23:59:59");
  }

  function ensureNewDraftIsAvailable() {
    if (state.editors.get("new")?.dirty) throw new Error("新建页还有未保存的配置。请先保存，或回到新建页清空草稿。");
  }

  async function openReuseDraft(proposal) {
    if (!proposal.validation.passed) {
      throw new Error(proposal.validation.errors.map((issue) => issue.path + " " + issue.message).join("；"));
    }
    state.editors.set("new", createEditor(null, proposal));
    await go("#config/new");
    notice("notice", "已生成独立的新活动草稿。核对后可试玩并保存。", "success");
  }

  function clearStockRehearsal() {
    $("stockRehearsalResult").hidden = true;
    notice("stockRehearsalFeedback", "");
  }

  async function rehearseStock() {
    if (!$("settingsForm").reportValidity()) return;
    clearStockRehearsal();
    const token = state.routeToken;
    const draft = await request("/validate", editPayload());
    if (!draft.validation.passed) throw new Error(draft.validation.errors[0].message);
    const config = draft.config;
    const firstTier = config.tiers[0];
    const label = firstTier.i18n?.[config.default_locale]?.name || firstTier.prize_id;
    for (const [index, tier] of config.tiers.entries()) tier.probability = index === 0 ? 1 : 0;
    firstTier.stock_total = 1;
    config.limits.per_user_wins = 1;
    if (Object.hasOwn(config, "per_user_wins")) config.per_user_wins = 1;
    if (Object.hasOwn(config, "per_user_draws")) config.per_user_draws = 1;
    config.limits.per_user_draws = 1;
    const { url } = await request("/play-preview", { name: draft.name, config, audience: { mode: "all" } });
    const session = new URL(url, location.origin).searchParams.get("session");
    const scope = "/api/preview/" + encodeURIComponent(session);
    const readStock = async () => {
      const data = await requestJson(scope + "/activity");
      return data.tiers_live.find((tier) => tier.prize_id === firstTier.prize_id);
    };
    const before = await readStock();
    const first = await requestJson(scope + "/draw", { user_id: "inventory-player-a", request_id: "first" });
    const afterFirst = await readStock();
    const second = await requestJson(scope + "/draw", { user_id: "inventory-player-b", request_id: "second" });
    const afterSecond = await readStock();
    if (token !== state.routeToken) return;
    const passed = before.remaining_stock === 1 && afterFirst.remaining_stock === 0 && afterSecond.remaining_stock === 0 &&
      first.prize_id === firstTier.prize_id && second.prize_id === null && afterSecond.issued === 1;
    const rows = [["发放前", before, "—"], ["测试用户 A", afterFirst, first.prize_id ? "领到奖品" : "未领取"],
      ["测试用户 B", afterSecond, second.prize_id ? "领到奖品" : "未领取"]];
    $("stockRehearsalResult").innerHTML = '<p class="muted">头奖 · ' + esc(label) + '。独立测试库存 1 份，测试抽中率 100%。</p>' +
      table([["步骤"], ["累计已发", "number"], ["剩余库存", "number"], ["结果"]],
        rows.map(([step, tier, outcome]) => [td(step), numeric(tier.issued), numeric(tier.remaining_stock), td(outcome)]));
    $("stockRehearsalResult").hidden = false;
    notice("stockRehearsalFeedback", passed ? "演练通过。第 2 位用户遇到库存耗尽，累计只发了 1 份。" :
      "库存演练出现异常，请核对发放结果。", passed ? "success" : "error");
  }

  function card(title, content) {
    return '<section class="card"><div class="card-header"><h2>' + esc(title) +
      '</h2></div><div class="card-body">' + content + '</div></section>';
  }

  function showDetail(item) {
    const audit = state.page === "audit";
    $("detailBack").href = audit ? "#audit" : "#stats";
    $("detailBack").textContent = audit ? "← 返回上线核对" : "← 返回线上统计";
    $("detailTitle").textContent = item.name;
    $("detailMeta").innerHTML = stage(item.status) + '<span class="muted">' +
      esc(siteLabel(item.region) + " · " + activityAudience(item.audience)) + '</span>';
    $("detailActions").innerHTML = '<a class="btn" href="#config/' + esc(item.id) + '">打开配置</a>' +
      (audit ? "" : consumerLink(item));
    if (audit) showAudit(item);
    else showStats(item);
  }

  function showStats(item) {
    const metrics = [["总参与", item.total_draws], ["去重用户", item.unique_users], ["奖品已发放", item.issued]];
    const tiers = table([["档位"], ["总库存", "number"], ["已发放", "number"], ["剩余", "number"]],
      item.stats.tiers.map((tier) => [td(code(tier.prize_id)), numeric(tier.stock_total), numeric(tier.issued),
        numeric(tier.stock_total - tier.issued)]));
    $("detailContent").innerHTML = '<div class="kpi-grid">' + metrics.map(([label, value]) =>
      '<div class="card kpi"><span class="muted">' + label + '</span><strong>' + num(value) + '</strong></div>').join("") +
      '</div>' + card("各档发放", tiers) + card(item.version ? "已发布规则" : "草稿规则", rules(item.active_summary || item.rule_summary));
  }

  function showAudit(item) {
    if (!item.audit.length) {
      $("detailContent").innerHTML = card("上线记录", '<p class="muted">这个活动还没有上线或下线记录。</p>');
      return;
    }
    $("detailContent").innerHTML = card("上线记录", '<div class="form-stack"><div>' +
      '<label for="auditEntry">选择核对记录</label><select id="auditEntry">' +
      item.audit.map((entry) => '<option value="' + esc(entry.id) + '">' + esc(stamp(entry.at) + " · " +
        actionName(entry.type) + (entry.restored_from ? " v" + entry.restored_from + " →" : " ·") +
        " v" + entry.version) + '</option>').join("") + '</select></div>' +
      '<div id="auditVersionAction" class="actions"></div></div>') +
      '<div class="stack" id="auditCompare"></div>';
    const show = () => {
      const entry = item.audit.find((record) => record.id === $("auditEntry").value);
      let versionAction = "";
      if (entry.type !== "offline") {
        if (entry.version === item.version) versionAction = tag("当前配置 v" + item.version, "info");
        else if (entry.snapshot_available) versionAction = '<button type="button" class="btn btn-small" data-restore-version="' +
          esc(entry.version) + '" data-key="' + esc(item.id) + '">核对并恢复 v' + esc(entry.version) + '</button>';
        else versionAction = '<p class="muted">此版本缺少完整配置，仍可查看上线记录。</p>';
      }
      $("auditVersionAction").innerHTML = versionAction;
      showComparison(entry);
      controls();
    };
    $("auditEntry").addEventListener("change", show);
    show();
  }

  function showComparison(entry) {
    const before = new Map(entry.before.tiers.map((tier) => [tier.prize_id, tier]));
    const after = new Map(entry.after.tiers.map((tier) => [tier.prize_id, tier]));
    const metrics = [
      ["总参与", entry.before.total_draws, entry.after.total_draws],
      ["去重用户", entry.before.unique_users, entry.after.unique_users],
      ...Array.from(new Set([...before.keys(), ...after.keys()]), (id) =>
        [code(id) + " 已发放", before.get(id)?.issued || 0, after.get(id)?.issued || 0]),
    ];
    const mismatch = metrics.some(([, a, b]) => a !== b);
    const inventories = table([["奖品档位"], ["操作前库存", "number"], ["操作后库存", "number"]],
      Array.from(new Set([...before.keys(), ...after.keys()]), (id) => [
        td(code(id)), td(before.has(id) ? num(before.get(id).stock_total) : "—", "number"),
        td(after.has(id) ? num(after.get(id).stock_total) : "—", "number"),
      ]));
    const summary = '<div class="stack"><div class="audit-meta">' + stage(entry.status_before) + " → " +
      stage(entry.status_after) + '<span class="muted">' + esc(activityAudience(entry.audience_before) + " → " +
      activityAudience(entry.audience_after)) + '</span></div>' +
      (entry.audience_delta ? '<p>' + esc(audienceChangeText(entry.audience_delta)) + '</p>' : "") +
      '<div class="notice notice-' +
      (mismatch ? "error" : "success") + '">' + (mismatch ? "前后数据出现变化，请核对。" : "参与、用户与已发放数据前后一致。") +
      '</div>' + table([["统计项目"], ["操作前", "number"], ["操作后", "number"]],
        metrics.map(([label, a, b]) => [td(label), numeric(a), td(num(b), a === b ? "number" : "number audit-changed")])) + '</div>';
    $("auditCompare").innerHTML = card("操作前后核对", summary) + card("库存变更", inventories) +
      (entry.changes.length ? card("本次生效的配置差异", changes(entry.changes)) : "");
  }

  function releaseFacts(item) {
    const after = item.planned_time || item.time_window;
    const before = item.version ? item.time_window : null;
    const windowText = (window) => esc(dateLabel(window.start)) + " 至 " + esc(dateLabel(window.end)) +
      "（" + esc(window.timezone) + "）";
    const changedTime = before && ["start", "end", "timezone"].some((key) => before[key] !== after[key]);
    const oldAudience = activityAudience(item.audience);
    const newAudience = activityAudience(item.planned_audience || item.audience);
    const delta = audienceChangeText(item.release_review?.audience_delta);
    return '<dl class="publish-facts"><dt>活动站点</dt><dd>' + esc(siteLabel(item.region)) +
      '</dd><dt>生效时间</dt><dd>' + (changedTime ? '<span class="muted">原时间 ' + windowText(before) + '</span><br>新时间 ' : "") +
      windowText(after) + '</dd><dt>参与人群</dt><dd>' +
      esc(item.version && oldAudience !== newAudience ? oldAudience + " → " + newAudience : newAudience) +
      (delta ? '<br><strong>' + esc(delta) + '</strong>' : "") + '</dd></dl>';
  }

  function changeLabel(path) {
    const labels = {
      "limits.per_user_draws": "每人参与次数", "limits.per_user_wins": "每人中奖上限",
      "limits.reset_period": "次数重置周期", per_user_draws: "每人参与次数", per_user_wins: "每人中奖上限",
      "time_window.start": "开始时间", "time_window.end": "结束时间", "time_window.timezone": "活动时区",
      default_locale: "默认语言", "tiers[*].probability": "各档中奖概率", "tiers[*].stock_total": "各档初始库存",
    };
    const tier = path.match(/^tiers\[(\d+)\]\.(stock_total|probability|reward)$/);
    return Object.hasOwn(labels, path) ? labels[path] : tier ? "第 " + (Number(tier[1]) + 1) + " 档" +
      { stock_total: "库存", probability: "中奖概率", reward: "奖品" }[tier[2]] : "";
  }

  function releaseChanges(items) {
    const visible = [];
    const remaining = [];
    for (const item of items) {
      if (item.path.startsWith("time_window.")) continue;
      if (changeLabel(item.path)) visible.push(item);
      else remaining.push(item);
    }
    return (visible.length ? '<section><h3>关键规则改动</h3>' + changes(visible) + '</section>' : "") +
      (remaining.length ? '<details><summary>其它字段改动（' + num(remaining.length) + ' 项）</summary>' +
        changes(remaining) + '</details>' : "");
  }

  function confirmChange(item, action) {
    const dialog = $("confirmDialog");
    const offline = action === "offline";
    const deleting = action === "delete";
    const removesActivity = offline || deleting;
    const restoring = action === "restore";
    const review = item.release_review;
    const issues = removesActivity ? [] : review?.issues || [];
    $("confirmTitle").textContent = (deleting ? "删除草稿" : offline ? "确认下线" : restoring ? "恢复 v" + item.target_version : "上线前核对") + " · " + item.name;
    $("confirmText").textContent = deleting ? "确认后，草稿与此页未保存的改动将一起删除，无法恢复。"
      : offline ? "下线立即停止新参与，历史统计和发奖记录保留。"
      : issues.length ? (restoring ? "当前无法恢复，请核对以下原因。" : "请先修正以下问题，再提交上线。")
      : restoring && !item.enabled ? "确认后生成新的配置版本，活动保持下线，历史统计和发奖记录保留。"
      : review?.status === "scheduled" ? (item.status === "live"
        ? "确认后当前参与将暂停，到新开始时间自动开放。历史记录保留。"
        : "确认后进入待开始，到设定时间自动开放。")
      : restoring ? "确认后以新版本生效。历史统计和发奖记录保留。" : "确认后立即按以下配置生效。历史统计和发奖记录保留。";
    $("confirmReview").hidden = removesActivity;
    $("confirmReview").innerHTML = removesActivity ? "" :
      (issues.length ? '<div class="notice notice-error">' + issueList(issues) + '</div>' : "") +
      releaseFacts(item) + releaseChanges(item.changes || []);
    $("cancelConfirm").value = issues.length && !restoring ? "edit" : "cancel";
    $("cancelConfirm").textContent = issues.length && !restoring ? (state.key === item.id ? "返回编辑" : "去编辑") : "取消";
    $("confirmAction").disabled = Boolean(issues.length);
    $("confirmAction").textContent = deleting ? "确认删除" : offline ? "确认下线" : restoring ? "确认恢复" : item.enabled ? "确认更新" : "确认上线";
    $("confirmAction").className = "btn " + (removesActivity ? "btn-danger" : "btn-primary");
    dialog.returnValue = "";
    return new Promise((resolve) => {
      dialog.addEventListener("close", () => resolve(dialog.returnValue === "confirm"), { once: true });
      dialog.showModal();
    });
  }

  async function changeStatus(key, action) {
    if (state.busy || $("confirmDialog").open) return;
    const edit = state.page === "config" && state.key === key ? getEditor() : null;
    if (edit?.dirty && action === "publish") {
      notice("notice", "请先保存当前改动，再提交生效。", "warning");
      return;
    }
    const item = edit?.item || state.items.find((entry) => entry.id === key);
    if (!item) return;
    const token = state.routeToken;
    act("notice", async () => {
      const latest = await request("/" + key);
      if (token !== state.routeToken) return;
      if (latest.revision !== item.revision) {
        if (!state.editors.get(key)?.dirty) state.editors.set(key, createEditor(latest));
        await loadCatalog();
        await showRoute();
        notice("notice", "配置已更新，请重新核对后再确认。", "warning");
        return;
      }
      if (!await confirmChange(latest, action)) {
        if ($("confirmDialog").returnValue === "edit") {
          const editor = state.editors.get(key);
          if (!editor?.dirty) state.editors.set(key, createEditor(latest));
          else if (editor.item?.revision === latest.revision) editor.item = latest;
          await go("#config/" + key);
          if (editor?.dirty && editor.item?.revision !== latest.revision) {
            notice("notice", "此页有未保存的改动，已保存草稿也有更新。请核对两个版本后再修改。", "warning");
          }
        }
        return;
      }
      if (token !== state.routeToken) return;
      if (action === "delete") {
        await request("/" + key + "?revision=" + latest.revision, undefined, {}, "DELETE");
        state.editors.delete(key);
        await loadCatalog();
        await go("#config");
        notice("notice", "草稿已删除。", "success");
        return;
      }
      const result = await request("/" + key + "/status", { action, revision: latest.revision });
      const current = state.editors.get(key);
      state.editors.set(key, current?.dirty ? { ...current, item: result } : createEditor(result));
      await loadCatalog();
      await go("#audit/" + key);
    });
  }

  async function restoreVersion(key, version) {
    if (state.busy || $("confirmDialog").open) return;
    if (state.editors.get(key)?.dirty) {
      notice("notice", "请先处理活动编辑页中未保存的改动，再恢复历史版本。", "warning");
      return;
    }
    const token = state.routeToken;
    await act("notice", async () => {
      const plan = await request("/" + key + "/versions/" + version);
      if (token !== state.routeToken) return;
      const confirmed = await confirmChange(plan, "restore");
      if (!confirmed || token !== state.routeToken) return;
      const result = await request("/" + key + "/status", { action: "restore", revision: plan.revision, target_version: version });
      state.editors.set(key, createEditor(result));
      await loadCatalog();
      await go("#audit/" + key);
      notice("notice", "已从 v" + version + " 恢复为 v" + result.version + "。可在下方核对恢复前后的统计。", "success");
    });
  }

  document.addEventListener("click", (event) => {
    const clickedMenu = event.target.closest(".topbar-menu");
    for (const menu of document.querySelectorAll(".topbar-menu[open]")) {
      if (menu !== clickedMenu || event.target.closest("a")) menu.open = false;
    }
    const action = event.target.closest("[data-action]");
    if (action) changeStatus(action.dataset.key, action.dataset.action);
    const restore = event.target.closest("[data-restore-version]");
    if (restore) restoreVersion(restore.dataset.key, Number(restore.dataset.restoreVersion));
    if (event.target.closest("[data-return-to-prompt]")) {
      $("aiPanel").open = true;
      $("promptInput").focus();
    }
    const palette = event.target.closest("[data-theme-choice]");
    if (palette && !state.busy) {
      const edit = getEditor();
      const index = Number(palette.dataset.themeChoice);
      const choice = edit?.paletteOptions?.[index];
      if (choice && !edit.rejected && index !== edit.selectedPalette) {
        const config = { ...edit.proposal.config,
          theme: { ...edit.proposal.config.theme, ...choice.theme } };
        edit.proposal = { ...edit.proposal, config };
        edit.selectedPalette = index;
        $("rawDraftEditor").value = JSON.stringify(config, null, 2);
        showProposal(edit.proposal);
        captureEdit();
        $("draftOverview").querySelector('[data-theme-choice="' + index + '"]').focus({ preventScroll: true });
      }
    }
    const sample = event.target.closest("[data-prompt]");
    if (sample) {
      $("promptInput").value = samples[sample.dataset.prompt];
      captureEdit(false);
      $("promptInput").focus();
    }
    const link = event.target.closest('a[href^="#"]');
    if (link && event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) {
      event.preventDefault();
      notice("notice", "");
      go(link.hash);
    }
  });

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    const menu = document.querySelector(".topbar-menu[open]");
    if (!menu) return;
    menu.open = false;
    menu.querySelector("summary").focus();
  });

  window.addEventListener("hashchange", () => showRoute(true));
  $("refreshOpsBtn").addEventListener("click", () => act("notice", async () => {
    const existing = getEditor();
    if (state.page === "config" && existing?.item) {
      if (existing.dirty && !window.confirm("重新载入最新配置将清空此页尚未保存的改动。继续刷新？")) return;
      state.editors.delete(state.key);
    }
    await loadCatalog();
    await showRoute();
  }));
  $("sessionApiKey").addEventListener("input", modelBadge);
  $("statusFilters").innerHTML = [["", "全部"], ...Object.entries(statuses).map(([status, [label]]) => [status, label])]
    .map(([status, label]) => '<button type="button" class="status-filter" data-status="' + status +
      '" aria-pressed="' + (!status) + '">' + label + '<span class="status-count"></span></button>').join("");
  $("statusFilters").addEventListener("click", (event) => {
    const button = event.target.closest(".status-filter");
    if (!button) return;
    Object.assign(currentFilter(), { status: button.dataset.status, page: 1 });
    renderList();
  });
  $("filters").addEventListener("submit", (event) => { event.preventDefault(); filterInput(); });
  $("keyword").addEventListener("input", filterInput);
  $("regionFilter").addEventListener("change", filterInput);
  $("clearFilters").addEventListener("click", () => { state.filters.delete(state.page); showList(); });
  $("prevPage").addEventListener("click", () => { currentFilter().page -= 1; renderList(); });
  $("nextPage").addEventListener("click", () => { currentFilter().page += 1; renderList(); });
  $("settingsForm").addEventListener("input", () => captureEdit());
  $("audienceMode").addEventListener("change", () => captureEdit());
  $("rawDraftEditor").addEventListener("input", () => {
    const edit = getEditor();
    if (edit?.paletteOptions) {
      delete edit.paletteOptions;
      showProposal(edit.rejected || edit.proposal);
    }
    captureEdit();
  });
  $("promptInput").addEventListener("input", () => captureEdit(false));
  $("aiPanel").addEventListener("toggle", () => captureEdit(false));
  $("clearDraftBtn").addEventListener("click", () => {
    if (!window.confirm("清空本页未保存的草稿？")) return;
    state.editors.set("new", createEditor(null));
    notice("notice", "");
    notice("promptFeedback", "");
    showEditor();
  });
  $("settingsForm").addEventListener("submit", (event) => {
    event.preventDefault();
    act("notice", async () => {
      const key = state.key;
      if (getEditor().rejected) throw new Error("请先修正上次的需求与校验结果，或在技术配置中重新校验。");
      const item = await request("", editPayload());
      state.editors.delete(key);
      state.editors.set(item.id, createEditor(item));
      await loadCatalog();
      await go("#config/" + item.id);
      notice("notice", "草稿已保存。可检查设置后点击上线。", "success");
    });
  });
  $("validateEditedJsonBtn").addEventListener("click", () => act("notice", async () => {
    const edit = getEditor();
    const key = state.key;
    const result = await request("/validate", editPayload());
    acceptProposal(result, edit, key);
    if (result.validation?.passed) notice("promptFeedback", "");
    notice("notice", result.validation.passed ? "配置校验通过。" : "校验未通过，请查看活动规则。",
      result.validation.passed ? "success" : "error");
  }));
  $("previewPlayBtn").addEventListener("click", () => act("previewFeedback", async () => {
    if (!$("settingsForm").reportValidity()) return;
    const key = state.key;
    const draft = editPayload();
    const tab = window.open("about:blank", "_blank");
    if (tab) tab.opener = null;
    try {
      const result = await request("/play-preview", draft);
      if (tab && !tab.closed) tab.location.replace(result.url);
      if (state.page === "config" && state.key === key) {
        $("previewPlayLink").href = result.url;
        $("previewPlayLink").hidden = false;
        notice("previewFeedback", tab && !tab.closed ? "已打开草稿试玩页。" : "草稿试玩页已生成，点击「打开试玩页」进入。", "success");
      }
    } catch (error) {
      if (tab && !tab.closed) tab.close();
      throw error;
    }
  }));
  $("reviewDraftBtn").addEventListener("click", () => {
    $("draftReview").scrollIntoView({ block: "start" });
    $("rulesTitle").focus({ preventScroll: true });
  });
  $("stockRehearsalBtn").addEventListener("click", () => act("stockRehearsalFeedback", rehearseStock));
  $("promptCheckSamples").innerHTML = promptButtons(["概率超过 100%", "多站点需澄清", "库存为负", "排期倒序", "人群需澄清"]);
  $("dismissPromptBtn").addEventListener("click", () => {
    const edit = getEditor();
    delete edit.rejected;
    showProposal(edit.proposal);
    notice("promptFeedback", "已返回上一个通过校验的草稿。可继续核对、试玩或保存。", "info");
    controls();
  });
  $("promptForm").addEventListener("submit", (event) => {
    event.preventDefault();
    act("promptFeedback", async () => {
      captureEdit(false);
      const edit = getEditor();
      const key = state.key;
      const session = $("sessionApiKey").value.trim();
      if (edit.item && edit.dirty) throw new Error("请先保存已有改动，或刷新恢复到已保存的草稿，再使用一句话修改。");
      const text = edit.prompt;
      $("runPromptBtn").textContent = "生成中…";
      try {
        const reuse = edit.item && crossSitePrompt(text);
        if (reuse) {
          if (reuse.site.region === edit.item.region) throw new Error("同站点更换节点请使用「活动复用」。");
          ensureNewDraftIsAvailable();
          const route = state.routeToken;
          const source = "/" + edit.item.id;
          const { template } = await request(source + "/template?target_region=" + encodeURIComponent(reuse.site.region));
          const proposal = await request(source + "/clone", {
            target_region: reuse.site.region, template: applyReusePrompt(template, reuse),
          });
          if (route === state.routeToken && edit.prompt === text && !edit.dirty) await openReuseDraft(proposal);
          return;
        }
        const result = await request("/preview", {
          mode: edit.item ? "modify" : "generate", id: edit.item?.id, revision: edit.item?.revision, input_text: text,
          draft_region: edit.item ? undefined : edit.proposal?.config?.region,
        }, session ? { "X-DeepSeek-Api-Key": session } : {});
        if (edit.prompt !== text || (edit.item && edit.dirty)) {
          if (state.key === key && state.page === "config") notice("promptFeedback", "输入或配置已变化，请核对后重新生成。", "warning");
          return;
        }
        acceptProposal({ ...result, fromPrompt: true, requestText: text }, edit, key, !edit.item);
        if (state.key === key && state.page === "config") {
          if (result.status === "no_change") notice("promptFeedback", "无变更，当前草稿已是目标值。");
          else if (result.validation?.passed) notice("promptFeedback", result.release_review?.issues.length ?
            "草稿已生成，请先解决活动规则中的上线问题。" : edit.item ? "修改草稿已生成，可以核对差异并试玩。" :
            "草稿已生成，请核对规则并保存。", result.release_review?.issues.length ? "warning" : "success");
          else {
            const reason = result.questions?.[0] || result.issues?.[0]?.message || "请查看活动规则里的校验结果。";
            notice("promptFeedback", reason + " 修改上方需求后可重新生成。", "warning");
          }
        }
      } finally {
        $("runPromptBtn").textContent = getEditor()?.item ? "生成修改草稿" : "生成草稿";
      }
    });
  });

  $("sourceRegion").addEventListener("change", () => { sourceOptions(); loadTemplate(); });
  $("reuseMode").addEventListener("change", () => { reuseTargetOptions(); loadTemplate(); });
  $("sourceActivity").addEventListener("change", loadTemplate);
  $("cloneRegionSelect").addEventListener("change", () => {
    state.crossReuseTarget = $("cloneRegionSelect").value;
    loadTemplate();
  });
  $("cloneTemplate").addEventListener("input", () => {
    const selection = reuseSelection();
    if (selection) state.reuseEdits.set(selection.id, $("cloneTemplate").value);
    if (sameSiteReuse()) showReusePlan($("cloneTemplate").value);
    controls();
  });
  $("reuseName").addEventListener("input", () => {
    const selection = reuseSelection();
    if (!selection) return;
    const name = $("reuseName").value;
    state.reuseNames.set(selection.id, name);
    const manual = state.reuseEdits.get(selection.id);
    if (manual !== undefined) state.reuseEdits.set(selection.id, manual.replace(/^活动名称[:：][^\n]*/m, () => `活动名称：${name.trim()}`));
    updateSameSiteTemplate();
  });
  $("fillReuseExampleBtn").addEventListener("click", () => {
    const selection = reuseSelection();
    if (!selection || !state.reuseSource) return;
    if (state.reuseEdits.has(selection.id) && !window.confirm("用会员日示例替换当前模板？")) return;
    state.reuseEdits.delete(selection.id);
    const site = state.sites.find((entry) => entry.region === selection.target);
    $("reuseName").value = `${site.name} · 会员日`;
    $("reuseName").dispatchEvent(new Event("input"));
  });
  $("cloneForm").addEventListener("submit", (event) => {
    event.preventDefault();
    act("cloneError", async () => {
      ensureNewDraftIsAvailable();
      const selection = reuseSelection();
      if (!selection || $("cloneTemplate").disabled) throw new Error("请先选择源活动和目标站点，等模板加载后再生成草稿。");
      const token = state.routeToken;
      const template = $("cloneTemplate").value;
      const proposal = await request("/" + selection.source.id + "/clone", {
        target_region: selection.target, template,
      });
      if (token !== state.routeToken || selection.id !== reuseSelection()?.id || template !== $("cloneTemplate").value) return;
      await openReuseDraft(proposal);
    });
  });

  showRoute();
})();

