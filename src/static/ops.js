(() => {
  const $ = (id) => document.getElementById(id);
  const state = { items: [], sites: [], page: "config", key: "", loaded: false, busy: false,
    editors: new Map(), filters: new Map(), reuseEdits: new Map(), crossReuseTarget: "", routeToken: 0, templateToken: 0 };
  const pages = {
    config: ["活动配置", "按站点和状态管理活动，保存草稿后可安排上线。"],
    stats: ["线上统计", "查看各活动的参与、奖品发放和剩余库存。"],
    audit: ["上线核对", "查找活动，核对每次上线和下线前后的数据。"],
  };
  const statuses = { live: ["进行中", "success"], scheduled: ["待开始", "info"],
    draft: ["草稿", "neutral"], offline: ["已下线", "warning"], ended: ["已结束", "neutral"] };
  const games = { wheel: "转盘", mystery_box: "盲盒", quiz: "风格测试", checkin: "签到",
    group_buy: "拼团", assist: "好友助力", scratch: "刮刮卡", calendar: "倒数日历" };
  const samples = {
    "英国站盲盒": "给英国站新年倒计时做一个风格测试盲盒，头奖 50 英镑券共 50 张，二等奖 15 英镑券共 300 张，三等奖免邮 1000 张，每人整场 3 次机会，最多中 1 次，英语。",
    "修改参与次数": "把当前活动每人参与次数改为 2 次，其他不变。",
    "追加头奖库存": "头奖库存追加 30 份",
    "填写结束时间": "结束时间改为当地时间 YYYY 年 MM 月 DD 日 HH:mm",
    "概率超过 100%": "德国站做转盘，头奖中奖率 60%、二等奖 30%、三等奖 20%，每人 3 次机会。",
    "多站点需澄清": "加拿大和法国站都做一个黑五转盘，每人 3 次机会，法语英语都要支持。",
  };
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
  const actionName = (type) => type === "offline" ? "下线" : "上线";
  const getEditor = () => state.editors.get(state.key);
  const sameSiteReuse = () => $("reuseMode").querySelector(":checked").value === "same";

  function notice(id, text, tone = "info") {
    const node = $(id);
    node.className = "notice notice-" + tone;
    node.textContent = text;
    node.hidden = !text;
  }

  async function request(path = "", body, headers = {}) {
    const response = await fetch("/api/ops/catalog" + path, body === undefined ? {} : {
      method: "POST", headers: { "Content-Type": "application/json", ...headers }, body: JSON.stringify(body),
    }).catch(() => { throw new Error("无法连接运营服务，请刷新后重试。"); });
    const result = await response.json().catch(() => null);
    if (!response.ok || !result) throw new Error(result?.detail || "请求失败（HTTP " + response.status + "）");
    return result;
  }

  function controls() {
    for (const id of ["refreshOpsBtn", "runPromptBtn", "validateEditedJsonBtn"]) $(id).disabled = state.busy;
    const edit = getEditor();
    const draftUnavailable = state.busy || !edit?.raw.trim() || Boolean(edit?.rejected);
    $("saveBtn").disabled = draftUnavailable || Boolean(edit?.item && !edit.dirty);
    $("previewPlayBtn").disabled = draftUnavailable;
    $("dismissPromptBtn").hidden = !edit?.item || !edit?.rejected;
    $("dismissPromptBtn").disabled = state.busy;
    $("clearDraftBtn").hidden = !edit?.dirty || Boolean(edit.item);
    $("clearDraftBtn").disabled = state.busy;
    for (const btn of document.querySelectorAll("[data-action]")) btn.disabled = state.busy;
    if (edit?.rejected && state.page === "config") {
      for (const btn of $("editActions").querySelectorAll("[data-action='publish']")) btn.disabled = true;
    }
    $("cloneSiteBtn").disabled = state.busy || $("cloneTemplate").disabled ||
      !$("sourceActivity").value || !$("cloneRegionSelect").value || !$("cloneTemplate").value.trim();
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
    $("llmStatusBadge").className = "badge badge-" + (session || state.llm ? "success" : "warning");
    $("llmStatusBadge").textContent = session ? "会话密钥" : state.llm ? "模型已配置" : "本地解析";
  }

  async function loadCatalog() {
    const data = await request();
    Object.assign(state, { items: data.items, sites: data.sites, llm: data.llm_configured, loaded: true });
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
    state.page = page === "reuse" || Object.hasOwn(pages, page) ? page : "config";
    state.key = key && /^[a-z0-9]{1,32}$/.test(key) && state.page !== "reuse" ? key : "";
    const view = state.page === "reuse" ? "reuseView" : !state.key ? "listView" :
      state.page === "config" ? "editView" : "detailView";
    for (const id of ["listView", "editView", "reuseView", "detailView"]) $(id).hidden = id !== view;
    $("previewPlayBtn").hidden = view !== "editView" || !getEditor();
    $("previewPlayLink").hidden = true;
    for (const link of document.querySelectorAll(".section-nav a")) {
      if (link.hash === "#" + state.page) link.setAttribute("aria-current", "page");
      else link.removeAttribute("aria-current");
    }
    if (focus) window.scrollTo(0, 0);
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
    (action === "offline" ? " btn-danger" : "") + '" data-action="' + action +
    '" data-key="' + esc(item.id) + '">' + esc(label) + '</button>';

  function publishActions(item) {
    const actions = [];
    if (!item.enabled || item.pending) {
      actions.push(actionButton(item, "publish", item.enabled ? "更新生效" : "上线"));
    }
    if (item.enabled && item.status !== "ended") actions.push(actionButton(item, "offline", "下线"));
    return actions.join("");
  }

  function row(item) {
    const href = "#" + state.page + "/" + item.id;
    const fields = [
      td('<div class="activity-cell"><a class="text-link" href="' + href + '"><strong>' + esc(item.name) +
        '</strong></a><span class="muted">' + esc(item.activity_id) + '</span></div>'),
      td(esc(siteLabel(item.region))),
      td('<div class="status-cell">' + stage(item.status) + (item.pending ? tag("有待生效变更", "warning") : "") + '</div>'),
    ];
    const detail = td('<a class="btn btn-small" href="' + href + '">查看详情</a>');
    if (state.page === "stats") return [...fields, numeric(item.total_draws), numeric(item.unique_users), numeric(item.issued), detail];
    if (state.page === "audit") return [...fields, td(item.last_action
      ? esc(actionName(item.last_action.type) + " · " + stamp(item.last_action.at)) : "暂无上线记录"), detail];
    const window = item.time_window;
    return [...fields,
      td('<div class="window-cell">' + esc(dateLabel(window.start)) + "<br>" + esc(dateLabel(window.end)) +
        '</div><div class="muted">' + esc(window.timezone) + '</div>'),
      td(esc(activityAudience(item.audience))),
      td('<div class="actions"><a class="btn btn-small" href="' + href + '">编辑</a>' + publishActions(item) + '</div>'),
    ];
  }

  function currentFilter() {
    if (!state.filters.has(state.page)) state.filters.set(state.page, { keyword: "", region: "", status: "", page: 1 });
    return state.filters.get(state.page);
  }

  function renderList() {
    const filter = currentFilter();
    const query = filter.keyword.trim().toLowerCase();
    const results = state.items.filter((item) =>
      (!filter.status || filter.status === item.status) && (!filter.region || filter.region === item.region) &&
      (!query || [item.name, item.activity_id, item.id].some((v) => v.toLowerCase().includes(query))));
    const limit = 12;
    const max = Math.max(1, Math.ceil(results.length / limit));
    filter.page = Math.min(max, Math.max(1, filter.page));
    const offset = (filter.page - 1) * limit;
    const headers = [["活动"], ["站点"], ["状态"]];
    if (state.page === "stats") headers.push(["总参与", "number"], ["去重用户", "number"], ["已发放", "number"]);
    else if (state.page === "audit") headers.push(["最近一次操作"]);
    else headers.push(["活动时间（当地）"], ["参与人群"]);
    headers.push(["操作"]);
    $("activityRows").innerHTML = results.length ? table(headers, results.slice(offset, offset + limit).map(row), "list-table")
      : '<p class="empty">没有找到符合筛选条件的活动。</p>';
    $("resultCount").textContent = "共 " + num(results.length) + " 项活动";
    $("pageNumber").textContent = filter.page + " / " + max;
    $("prevPage").disabled = filter.page === 1;
    $("nextPage").disabled = filter.page === max;
    controls();
  }

  function showList() {
    [$("listTitle").textContent, $("listSubtitle").textContent] = pages[state.page];
    $("newLink").hidden = state.page !== "config";
    const filter = currentFilter();
    $("keyword").value = filter.keyword;
    $("statusFilter").value = filter.status;
    options($("regionFilter"), state.sites.map((site) => [site.region, siteLabel(site.region)]), "全部站点", filter.region);
    renderList();
  }

  function filterInput() {
    Object.assign(currentFilter(), { keyword: $("keyword").value, region: $("regionFilter").value,
      status: $("statusFilter").value, page: 1 });
    renderList();
  }

  function createEditor(item, proposal = null) {
    const config = proposal?.config || item?.config;
    return {
      item, proposal: proposal || (item ? { ...item, validation: { passed: true } } : null),
      name: proposal?.name || item?.name || "", audience: proposal?.audience || item?.audience_settings || { mode: "all" },
      start: localInput(config?.time_window?.start), end: localInput(config?.time_window?.end),
      zone: config?.time_window?.timezone || "", raw: config ? JSON.stringify(config, null, 2) : "",
      prompt: "", dirty: Boolean(proposal), aiOpen: true,
    };
  }

  function editHint(edit) {
    $("saveHint").textContent = edit.dirty ? "配置有未保存的更改" :
      edit.item ? "已保存。上线后配置才会生效。" : "可先用一句话生成配置";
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
    $("editTitle").textContent = item ? item.name : "新建活动";
    $("editStatus").innerHTML = item ? stage(item.status) + '<span class="muted">' + esc(siteLabel(item.region)) +
      '</span>' + (item.pending ? tag("有待生效变更", "warning") : "") : tag("草稿");
    $("editActions").innerHTML = item ? publishActions(item) + consumerLink(item) : "";
    const issues = item && (!item.enabled || item.pending) ? item.release_review?.issues : [];
    notice("releaseNotice", issues?.length ? "草稿已保存。上线前请处理：" + issues[0].message
      : item?.pending ? "草稿已保存，线上仍使用当前生效配置。点击「更新生效」核对具体改动。" : "",
      issues?.length ? "warning" : "info");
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
    $("promptSamples").innerHTML = (item ? ["修改参与次数", "追加头奖库存", "填写结束时间"] : ["英国站盲盒", "概率超过 100%", "多站点需澄清"])
      .map((label) => '<button class="btn btn-small" type="button" data-prompt="' + esc(label) + '">' + esc(label) + '</button>').join("");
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
    if (dirty) $("previewPlayLink").hidden = true;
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
    const issues = [...(proposal.issues || []), ...(validation?.errors || []), ...(proposal.questions || [])];
    const assumptions = Array.isArray(proposal.config?.assumptions)
      ? proposal.config.assumptions.filter((item) => item && typeof item === "object") : [];
    $("draftOverview").innerHTML = '<div class="stack">' +
      (proposal.current_status ? '<div class="heading-meta">当前活动 ' + stage(proposal.current_status) +
        (proposal.current_version ? '<span class="muted">v' + esc(proposal.current_version) + '</span>' : "") + '</div>' : "") +
      (noChange ? '<p class="muted">当前草稿已是目标值，无需保存或发布本次请求。</p>' : "") +
      (issues.length ? '<div class="notice notice-' + tone + '">' + issueList(issues) + "</div>" : "") +
      (releaseIssues.length ? '<div class="notice notice-warning"><strong>上线前需解决</strong>' + issueList(releaseIssues) + '</div>' : "") +
      (proposal.changes?.length && proposal.current_status ? '<section><h3>本次变更</h3>' + changes(proposal.changes) + '</section>' : "") +
      (proposal.release_review?.status && proposal.current_status && !releaseIssues.length &&
        (proposal.changes || []).some((change) => change.path.startsWith("time_window.")) ?
        '<div class="heading-meta">确认后 ' + stage(proposal.release_review.status) + '</div>' : "") +
      (proposal.used_fallback && !failed && !noChange ? '<div class="notice notice-warning">由本地规则解析，请核对与需求是否一致。</div>' : "") +
      (validation?.warnings?.length ? '<div class="notice notice-warning">' + issueList(validation.warnings) + "</div>" : "") +
      (proposal.rule_summary ? rules(proposal.rule_summary) : "") +
      (assumptions.length ? '<details><summary>生成时补全 · ' + num(assumptions.length) + " 项</summary>" +
        table([["字段"], ["取值"], ["原因"]], assumptions.map((a) => [td(code(a.path)), td(esc(a.value)), td(esc(a.reason))])) + "</details>" : "") +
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
    if (keepSettings) {
      edit.name = prior.name || edit.name;
      edit.audience = prior.audience;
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
    $("reuseModeHint").textContent = same ? "优先沿用源活动已生效的规则和人群，为新节点重新排期。" :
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
    $("templateField").hidden = !selection;
    notice("cloneError", "");
    const edited = state.reuseEdits.get(selection?.id);
    input.value = edited ?? "";
    input.disabled = !selection || edited === undefined;
    controls();
    if (!selection) return;
    const { source, target } = selection;
    const site = state.sites.find((entry) => entry.region === target);
    $("cloneTemplateHint").textContent = sameSiteReuse() ?
      "消费者标题用活动默认语言。按 " + source.time_window.timezone + " 填写新排期，例如 YYYY-MM-DD HH:mm。保存前可核对人群和其他文案。" :
      `日期和钟点默认沿用源活动，按${site.name}当地时间（${site.timezone}）理解。` +
      `优惠券等货币奖品使用 ${site.currency}，面额数字沿用。请在草稿中核对面额，并在试玩中检查消费者文案。`;
    if (edited !== undefined) return;
    input.placeholder = "正在准备复用模板…";
    try {
      const data = await request("/" + source.id + "/template?target_region=" + encodeURIComponent(target));
      if (token === state.templateToken) {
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
    $("detailContent").innerHTML = card("上线记录", '<label for="auditEntry">选择核对记录</label><select id="auditEntry">' +
      item.audit.map((entry) => '<option value="' + esc(entry.id) + '">' +
        esc(stamp(entry.at) + " · " + actionName(entry.type) + " · v" + entry.version) + '</option>').join("") + '</select>') +
      '<div class="stack" id="auditCompare"></div>';
    const show = () => showComparison(item.audit.find((entry) => entry.id === $("auditEntry").value));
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
    };
    const tier = path.match(/^tiers\[(\d+)\]\.(stock_total|probability)$/);
    return Object.hasOwn(labels, path) ? labels[path] : tier ? "第 " + (Number(tier[1]) + 1) + " 档" +
      (tier[2] === "stock_total" ? "库存" : "中奖概率") : "";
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
    const review = item.release_review;
    const issues = offline ? [] : review?.issues || [];
    $("confirmTitle").textContent = (offline ? "确认下线" : "上线前核对") + " · " + item.name;
    $("confirmText").textContent = offline ? "下线立即停止新参与，历史统计和发奖记录保留。"
      : issues.length ? "请先修正以下问题，再提交上线。"
      : review?.status === "scheduled" ? (item.status === "live"
        ? "确认后当前参与将暂停，到新开始时间自动开放。历史记录保留。"
        : "确认后进入待开始，到设定时间自动开放。")
      : "确认后立即按以下配置生效。历史统计和发奖记录保留。";
    $("confirmReview").hidden = offline;
    $("confirmReview").innerHTML = offline ? "" :
      (issues.length ? '<div class="notice notice-error">' + issueList(issues) + '</div>' : "") +
      releaseFacts(item) + releaseChanges(item.changes || []);
    $("cancelConfirm").value = issues.length ? "edit" : "cancel";
    $("cancelConfirm").textContent = issues.length ? (state.key === item.id ? "返回编辑" : "去编辑") : "取消";
    $("confirmAction").disabled = Boolean(issues.length);
    $("confirmAction").textContent = offline ? "确认下线" : item.enabled ? "确认更新" : "确认上线";
    $("confirmAction").className = "btn " + (offline ? "btn-danger" : "btn-primary");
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
      const result = await request("/" + key + "/status", { action, revision: latest.revision });
      const current = state.editors.get(key);
      state.editors.set(key, current?.dirty ? { ...current, item: result } : createEditor(result));
      await loadCatalog();
      await go("#audit/" + key);
    });
  }

  document.addEventListener("click", (event) => {
    const action = event.target.closest("[data-action]");
    if (action) changeStatus(action.dataset.key, action.dataset.action);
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
  $("filters").addEventListener("submit", (event) => { event.preventDefault(); filterInput(); });
  $("keyword").addEventListener("input", filterInput);
  for (const id of ["regionFilter", "statusFilter"]) $(id).addEventListener("change", filterInput);
  $("clearFilters").addEventListener("click", () => { state.filters.delete(state.page); showList(); });
  $("prevPage").addEventListener("click", () => { currentFilter().page -= 1; renderList(); });
  $("nextPage").addEventListener("click", () => { currentFilter().page += 1; renderList(); });
  $("settingsForm").addEventListener("input", () => captureEdit());
  $("audienceMode").addEventListener("change", () => captureEdit());
  $("rawDraftEditor").addEventListener("input", () => captureEdit());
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
  $("previewPlayBtn").addEventListener("click", () => act("notice", async () => {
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
        notice("notice", tab && !tab.closed ? "已打开草稿试玩页。" : "草稿试玩页已生成，点击「打开试玩页」进入。", "success");
      }
    } catch (error) {
      if (tab && !tab.closed) tab.close();
      throw error;
    }
  }));
  $("dismissPromptBtn").addEventListener("click", () => {
    const edit = getEditor();
    delete edit.rejected;
    showProposal(edit.proposal);
    notice("promptFeedback", "");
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
        const result = await request("/preview", {
          mode: edit.item ? "modify" : "generate", id: edit.item?.id, revision: edit.item?.revision, input_text: text,
        }, session ? { "X-DeepSeek-Api-Key": session } : {});
        if (edit.item && (edit.dirty || edit.prompt !== text)) {
          if (state.key === key && state.page === "config") notice("promptFeedback", "输入或配置已变化，请核对后重新生成。", "warning");
          return;
        }
        acceptProposal(result, edit, key, !edit.item);
        if (state.key === key && state.page === "config") {
          if (result.status === "no_change") notice("promptFeedback", "无变更，当前草稿已是目标值。");
          else if (result.validation?.passed) notice("promptFeedback", result.release_review?.issues.length ?
            "草稿已生成，请先解决活动规则中的上线问题。" : edit.item ? "修改草稿已生成，可以核对差异并试玩。" :
            "草稿已生成，请核对规则并保存。", result.release_review?.issues.length ? "warning" : "success");
          else notice("promptFeedback", result.questions?.[0] || result.issues?.[0]?.message || "请查看活动规则里的校验结果。", "warning");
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
    controls();
  });
  $("cloneForm").addEventListener("submit", (event) => {
    event.preventDefault();
    act("cloneError", async () => {
      if (state.editors.get("new")?.dirty) {
        throw new Error("新建页还有未保存的配置。请先保存，或回到新建页清空草稿。");
      }
      const selection = reuseSelection();
      if (!selection || $("cloneTemplate").disabled) throw new Error("请先选择源活动和目标站点，等模板加载后再生成草稿。");
      const token = state.routeToken;
      const template = $("cloneTemplate").value;
      const proposal = await request("/" + selection.source.id + "/clone", {
        target_region: selection.target, template,
      });
      if (token !== state.routeToken || selection.id !== reuseSelection()?.id || template !== $("cloneTemplate").value) return;
      if (!proposal.validation.passed) {
        throw new Error(proposal.validation.errors.map((issue) => issue.path + " " + issue.message).join("；"));
      }
      state.editors.set("new", createEditor(null, proposal));
      await go("#config/new");
      notice("notice", "已生成新活动草稿。核对配置后可试玩并保存。", "success");
    });
  });

  showRoute();
})();

