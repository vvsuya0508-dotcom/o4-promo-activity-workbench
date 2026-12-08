(() => {
  const lookbook = window.StyleEdit;
  const params = new URLSearchParams(location.search);
  const isPreview = location.pathname === "/preview";
  const activityKey = params.get("activity");
  const playScope = isPreview ? "/api/preview/" + encodeURIComponent(params.get("session") || "missing")
    : activityKey ? "/api/play/" + encodeURIComponent(activityKey) : "";
  const playUrl = (resource, fallback) => playScope ? playScope + "/" + resource : fallback;
  const playerStorage = isPreview ? "sessionStorage" : "localStorage";
  const playerKey = isPreview ? "o4_preview_user_id" : "o4_user_id";
  const byId = (id) => document.getElementById(id);
  const ui = Object.fromEntries([
    "remaining", "chance-label", "hero", "hero-title", "hero-subtitle", "top-prize", "activity-notice", "preview-notice", "language-notice",
    "quiz", "question", "question-hint", "progress-label", "progress", "quiz-picks", "choices",
    "back-pick", "next-pick", "return-look", "quiz-status", "result",
    "look-title", "look-reason", "look-picks", "look-products", "swap-feedback", "swap-status", "undo-swap",
    "look-total", "budget-status", "budget-options", "budget-form", "budget-limit", "budget-order", "budget-clear",
    "budget-result", "budget-choices", "another-look",
    "retake", "save-look", "retry-card", "share-look", "card-status",
    "box-hint", "draw", "draw-result", "show-rules", "box-rules", "rules-dialog", "rules-content",
    "refresh-stock", "stock-status", "demo-tools", "demo-user-form", "demo-user", "simulate-drop",
  ].map((id) => [id, byId(id)]));

  const copy = {
    brand: ["The Style Edit", "今日风格卡"],
    chances: ["box opens left", "次开盒机会"],
    oneChance: ["box open left", "次开盒机会"],
    rules: ["Prize odds & rules", "奖品概率与规则"],
    back: ["Previous pick", "上一题"],
    nextColour: ["Choose colours next", "下一步，选颜色"],
    nextMood: ["Choose a feel next", "下一步，选穿着感觉"],
    reveal: ["See my look", "查看我的搭配"],
    building: ["Putting your look together…", "正在搭配…"],
    openingLook: ["Bringing back your look…", "正在找回搭配…"],
    retake: ["Edit my picks", "修改选择"],
    anotherLook: ["Try another outfit", "换一套搭配"],
    outfitChanged: ["Changed to another outfit.", "已换成另一套搭配。"],
    noOtherLook: ["There’s no other outfit within your current budget.", "当前预算内没有其他搭配。"],
    returnLook: ["Back to my look", "回到原来的搭配"],
    picked: ["Your picks", "你的选择"],
    save: ["Save look card", "保存搭配卡"],
    tryAgain: ["Try again", "再试一次"],
    share: ["Share look card", "分享搭配卡"],
    shareBonus: ["Share look card (+1 open)", "分享搭配卡（另加 1 次）"],
    boxTitle: ["Optional mystery box", "惊喜盲盒 · 自愿参加"],
    openBox: ["Open box · 1 chance", "开盲盒 · 消耗 1 次"],
    close: ["Close", "关闭"],
    refresh: ["Refresh prize stock", "刷新奖品余量"],
    refreshing: ["Checking availability…", "正在查询奖品余量…"],
    refreshFailed: ["Couldn’t refresh stock. Try again in a moment.", "奖品余量暂时刷不出来，请稍后重试。"],
    refreshed: ["Prize stock updated.", "奖品余量已更新。"],
    footer: ["No purchase needed.", "无需购买。"],
    title: ["Build your next look.", "搭出你的下一套穿搭"],
    subtitle: ["Make three picks to build a look you can customise and keep. Then try the mystery box for a chance to win.", "做三个选择，搭一套可以自己调整、保存的穿搭。想试手气，还能开盲盒。"],
    progress: ["Pick {step} of {total}", "第 {step} 题，共 {total} 题"],
    topPrize: ["Box top prize · {name} ({stock} left)", "盲盒头奖 · {name}（剩余 {stock} 份）"],
    topOut: ["Box top prize · {name} (sold out)", "盲盒头奖 · {name}（已领完）"],
    loading: ["Loading…", "加载中…"],
    unavailable: ["We couldn’t connect. Try refreshing the page.", "暂时连不上，请刷新页面重试。"],
    activityMissing: ["This activity is unavailable. Check the link you were sent.", "活动暂不可用，请确认链接是否正确。"],
    previewExpired: ["This trial has expired. Open a new preview from the workbench.", "本次试玩已失效，请从运营台重新打开。"],
    previewNotice: ["Workbench trial · Draws and stock are separate from the live event.", "运营试玩 · 库存与次数独立，仅用于验证草稿。"],
    wardrobeError: ["Your look couldn’t load. Your picks are still here. Please try again.", "搭配暂时加载不出来，刚才的选择还在，可以再试一次。"],
    swap: ["Swap this piece", "换一件"],
    swapRole: ["Swap {role}", "更换{role}"],
    swapped: ["Swapped in {name}.", "已换成{name}。"],
    priceLess: ["{amount} less", "少花 {amount}"],
    priceMore: ["{amount} more", "多花 {amount}"],
    samePrice: ["Same price", "价格不变"],
    changeSummary: ["{description} {difference}.", "{description}{difference}。"],
    lookTotal: ["Catalogue total · 3 items", "三件目录价合计"],
    budgetOpen: ["Try a budget", "按预算再搭"],
    budgetLimit: ["Maximum for the three items (USD)", "这三件的预算上限（USD）"],
    budgetSearch: ["Compare outfits", "查看预算内搭配"],
    budgetOrder: ["Sort by total", "按整套总价排序"],
    budgetHigh: ["Highest to lowest", "价格从高到低"],
    budgetLow: ["Lowest to highest", "价格从低到高"],
    budgetApply: ["Use this version", "换成这套"],
    budgetClear: ["Clear budget", "取消预算"],
    budgetInvalid: ["Enter a valid USD amount.", "请输入有效的美元金额。"],
    budgetUnder: ["Within your {limit} budget", "在 {limit} 的预算内"],
    budgetOver: ["{amount} over your {limit} budget", "超出 {limit} 的预算 {amount}"],
    budgetMatches: ["{count} outfits within {limit}.", "预算 {limit} 内有 {count} 套搭配。"],
    budgetPoolCeiling: ["The highest total for this occasion is {total}.", "当前场合的搭配最高为 {total}。"],
    budgetNoFit: ["The lowest total for these picks is {total}, {amount} over your budget. Try a higher budget or edit your picks.", "按当前选择，最低合计是 {total}，超出预算 {amount}。你可以提高预算或修改选择。"],
    currentLook: ["Current outfit", "当前搭配"],
    moreBudgetLooks: ["See {count} more outfits", "查看另外 {count} 套搭配"],
    budgetApplied: ["Budget version applied.", "已换成预算内的搭配。"],
    undoBudget: ["Undo budget version", "撤销预算搭配"],
    undo: ["Undo swap", "撤销更换"],
    restored: ["Restored {name}.", "已换回{name}。"],
    lookRestored: ["Previous look restored.", "已恢复原来的搭配。"],
    preparingCard: ["Preparing your image…", "正在生成搭配图片…"],
    fileError: ["Couldn’t make the image. Your look is still here.", "图片制作失败，搭配还在。"],
    saved: ["Your PNG is ready. Check your browser’s downloads.", "搭配卡 PNG 已准备好，请查看浏览器下载。"],
    shared: ["Sharing completed.", "已完成分享。"],
    shareFailed: ["Couldn’t open sharing. You can still save the card.", "分享没有完成，你仍可保存图片。"],
    bonusGranted: ["One extra box open was added.", "已增加 1 次开盒机会。"],
    bonusUnavailable: ["Sharing finished. No extra open was added.", "分享已结束，本次未增加开盒机会。"],
    oneOpen: ["Your look is already yours. Open a box if you’d like a chance to win.", "搭配卡已经是你的了。想试手气，可以开一个盲盒。"],
    closedButton: ["Box unavailable", "暂时无法开盒"],
    opening: ["Opening…", "开盒中…"],
    retry: ["Check my last open", "找回刚才的开盒结果"],
    pending: ["We couldn’t confirm your last result. Check it again without using another chance.", "刚才的结果没传回来，再查一次不会重复扣次数。"],
    lastResult: ["Last box result", "上一次开盒结果"],
    won: ["You won {name}!", "你抽中了{name}！"],
    lost: ["No prize this time", "这次没有抽中奖品"],
    keepLook: ["Your look is ready to keep. Save it now or come back to change a piece.", "搭配卡可以带走了。你也可以回去换一件，搭得更合心意。"],
    keepLookLink: ["Back to my look", "回到我的搭配"],
    notOpen: ["This event hasn’t started yet. You can still build a look.", "活动还没开始，你可以先搭一套穿搭。"],
    ended: ["This event has ended. You can still build a look.", "活动已结束，你仍可搭一套穿搭。"],
    offline: ["This event is offline. You can still build a look.", "活动已下线，你仍可搭一套穿搭。"],
    ineligible: ["You aren’t eligible to open a box in this event. You can still build a look.", "当前不符合本场活动的开盒条件，你仍可搭一套穿搭。"],
    closedNow: ["The box is currently closed. No chance was used.", "盲盒暂时关闭，这次没有扣次数。"],
    out: ["You’ve used all your box opens. You can still make and save looks.", "开盒机会用完了，你仍可以继续搭配和保存图片。"],
    cap: ["You’ve reached your prize limit. Your look is still yours to keep.", "你已达到本场中奖上限，仍可以保存和修改搭配。"],
    remainingInfo: ["{count} box opens left", "还剩 {count} 次开盒机会"],
    remainingOne: ["1 box open left", "还剩 1 次开盒机会"],
    soldOut: ["Sold out", "已领完"],
    allOut: ["All prizes have been claimed. You can still save your look.", "奖品已全部领完，你仍可保存搭配。"],
    left: ["{count} left", "剩余 {count} 份"],
    tierRule: ["{odds}% chance per draw · {total} prizes in total", "每次抽中该档的概率 {odds}% · 共 {total} 份"],
    limit: ["{draws} base opens {period}. {wins}", "基础开盒机会 {draws} 次（{period}）。{wins}"],
    perDay: ["per day", "每天"],
    perEvent: ["per event", "整场"],
    noWinLimit: ["No individual win cap.", "个人中奖次数不限。"],
    winLimit: ["At most {count} prize(s) per person.", "每人最多中 {count} 次。"],
    oddsNote: ["Each box can come back without a prize. If the drawn tier is sold out, that open still uses a chance. Your outfit choices don’t affect the odds.", "开盒有可能未中奖。若抽中已经领完的奖项，本次仍消耗一次机会。穿搭选择不会影响中奖概率。"],
    bonusRule: ["A compatible device can grant an extra open after sharing the card, subject to the event limit.", "支持分享图片的设备，完成分享后可获得额外开盒机会，具体以活动上限为准。"],
    dates: ["Event: {start} – {end} ({zone})", "活动时间：{start} 至 {end}（{zone}）"],
    coupon: ["{value} {currency} voucher", "{value} {currency} 优惠券"],
    product: ["{value} {currency} special offer", "{value} {currency} 活动价"],
    points: ["{value} points", "{value} 积分"],
    shipping: ["Free shipping", "免邮"],
    gift: ["Event gift", "活动礼品"],
    redeem: ["See the event rules for use details.", "使用方式请查看活动规则。"],
    couponMin: ["Use at checkout on orders of {min} {currency} or more.", "结账满 {min} {currency} 时可使用。"],
  };
  const t = (key, values = {}) => {
    const message = state.loc === "ja" ? window.StyleEditJapanese[key] : copy[key][state.loc === "zh" ? 1 : 0];
    return message.replace(/\{(\w+)\}/g, (_, name) => values[name] ?? "");
  };
  const uid = () => globalThis.crypto?.randomUUID?.() || `${Date.now()}-${Math.random().toString(36).slice(2)}`;
  function readStorage(area, key) {
    try { return window[area].getItem(key); } catch { return null; }
  }
  function writeStorage(area, key, value) {
    try {
      if (value == null) window[area].removeItem(key);
      else window[area].setItem(key, value);
    } catch {
      // Keep the current session usable if browser storage is blocked.
    }
  }
  const initialUser = readStorage(playerStorage, playerKey) || (isPreview ? "preview_player" : `guest_${uid()}`);
  const state = {
    loc: "en",
    locale: "en",
    userId: initialUser,
    activity: null,
    user: null,
    choices: {},
    step: 0,
    look: null,
    view: "quiz",
    lastChange: null,
    budgetCents: null,
    file: null,
    preparation: null,
    drawing: false,
    sharing: false,
    loadingActivity: true,
    activityError: null,
    refreshing: 0,
    pending: null,
  };
  writeStorage(playerStorage, playerKey, initialUser);
  ui["preview-notice"].hidden = !isPreview;
  if (isPreview) ui["preview-notice"].textContent = t("previewNotice");

  function node(tag, className, content) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (content != null) element.textContent = content;
    return element;
  }

  function notice(element, message, kind) {
    element.textContent = message;
    element.hidden = !message;
    if (kind) element.className = `notice ${kind}`;
  }

  async function json(url, options) {
    const controller = new AbortController();
    const timeout = setTimeout(() => controller.abort(), 8000);
    try {
      const response = await fetch(url, { ...options, signal: controller.signal });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw Object.assign(new Error(String(response.status)), { status: response.status, code: body?.error });
      }
      return await response.json();
    } finally {
      clearTimeout(timeout);
    }
  }

  function post(path, body) {
    return json(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  }

  function activeCopy(cfg) {
    return cfg.copy?.[state.locale] || cfg.copy?.[state.loc] || {};
  }

  function applyTheme(theme = {}) {
    const root = document.documentElement;
    root.dir = theme.rtl ? "rtl" : "ltr";
    const hexColor = (value) => typeof value === "string" && /^#[\da-f]{6}$/i.test(value);
    function luminance(color) {
      const rgb = [1, 3, 5].map((offset) => parseInt(color.slice(offset, offset + 2), 16) / 255);
      const linear = rgb.map((channel) => channel <= 0.04045
        ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4);
      return linear[0] * 0.2126 + linear[1] * 0.7152 + linear[2] * 0.0722;
    }
    const readableOn = (text, background) => {
      if (!hexColor(text)) return false;
      const a = luminance(text);
      const b = luminance(background);
      return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05) >= 4.5;
    };
    const foreground = (background) => readableOn("#ffffff", background) ? "#ffffff" : "#000000";
    const masthead = hexColor(theme.primary) ? theme.primary : "#171717";
    const paper = hexColor(theme.background) ? theme.background : "#f5f5f4";
    const heroText = readableOn(theme.text, paper) ? theme.text : foreground(paper);
    const themeColors = {
      "--masthead": masthead,
      "--masthead-text": foreground(masthead),
      "--campaign-paper": paper,
      "--hero-text": heroText,
      "--hero-accent": readableOn(theme.secondary, paper) ? theme.secondary : heroText,
      "--theme-accent": hexColor(theme.secondary) ? theme.secondary : null,
      "--accent": readableOn(theme.secondary, "#ffffff") ? theme.secondary : null,
      "--ink": readableOn(theme.text, "#ffffff") && readableOn(theme.text, "#f6f6f5") ? theme.text : null,
    };
    for (const [property, value] of Object.entries(themeColors)) {
      if (value) root.style.setProperty(property, value);
      else root.style.removeProperty(property);
    }
  }

  function tierDisplay(tier) {
    const local = tier.i18n?.[state.locale] || tier.i18n?.[state.loc] || tier.i18n?.en || {};
    const reward = tier.reward || {};
    const key = { coupon: "coupon", product: "product", points: "points", free_shipping: "shipping", gift: "gift" }[reward.type];
    return {
      name: local.name || (key ? t(key, reward) : t("gift")),
      usage: local.how_to_use || (reward.type === "coupon" && reward.min_spend
        ? t("couponMin", { min: reward.min_spend, currency: reward.currency })
        : t("redeem")),
    };
  }

  function dateText(value, zone) {
    if (!value) return "–";
    try {
      return new Intl.DateTimeFormat(state.locale, {
        dateStyle: "medium", timeStyle: "short", timeZone: zone,
      }).format(new Date(value));
    } catch {
      return value;
    }
  }

  function updateRules() {
    const box = ui["rules-content"];
    if (!state.activity || !state.user) {
      box.replaceChildren(node("p", "", t(state.loadingActivity ? "loading" : state.activityError || "unavailable")));
      return;
    }
    const cfg = state.activity.config;
    const window = cfg.time_window || {};
    const content = [
      node("p", "", t("limit", {
        draws: state.user.per_user_draws,
        period: t(cfg.limits?.reset_period === "daily" ? "perDay" : "perEvent"),
        wins: state.user.per_user_wins == null ? t("noWinLimit") : t("winLimit", { count: state.user.per_user_wins }),
      })),
      node("p", "rules-note", t("dates", {
        start: dateText(window.start, window.timezone), end: dateText(window.end, window.timezone), zone: window.timezone || "UTC",
      })),
    ];
    const odds = new Intl.NumberFormat(state.locale, { maximumFractionDigits: 8 });
    for (const tier of state.activity.tiers_live) {
      const row = node("div", "tier");
      const description = node("div");
      description.append(node("strong", "", tierDisplay(tier).name), node("p", "", t("tierRule", {
        odds: odds.format(tier.probability * 100), total: tier.stock_total,
      })));
      const stock = tier.remaining_stock > 0 ? t("left", { count: tier.remaining_stock }) : t("soldOut");
      row.append(description, node("span", "", stock));
      content.push(row);
    }
    content.push(node("p", "rules-note", t("oddsNote")));
    if (state.user.share_bonus_max > 0) content.push(node("p", "rules-note", t("bonusRule")));
    box.replaceChildren(...content);
  }

  function showRemaining(count) {
    ui.remaining.textContent = count ?? "–";
    ui["chance-label"].textContent = t(count === 1 ? "oneChance" : "chances");
  }

  function reachedPrizeLimit() {
    const user = state.user;
    return user?.per_user_wins != null && user.user_wins >= user.per_user_wins;
  }

  const closedHints = { not_started: "notOpen", ended: "ended", offline: "offline", ineligible: "ineligible" };
  const activityStatus = () => state.user?.activity_status === "ineligible"
    ? "ineligible" : state.activity?.activity_status;

  function updateDrawControls() {
    const draw = ui.draw;
    draw.closest(".box-panel").setAttribute("aria-busy", String(state.drawing));
    const activity = state.activity;
    const status = activityStatus();
    let disabled = false;
    let label = "openBox";
    let hint = "oneOpen";
    if (state.drawing) {
      label = "opening";
      disabled = true;
    } else if (state.pending) {
      label = "retry";
      hint = "pending";
    } else if (!state.user || !activity) {
      hint = state.loadingActivity ? "loading" : state.activityError || "unavailable";
      disabled = true;
    } else if (status !== "open") {
      hint = closedHints[status] || "closedNow";
      disabled = true;
    } else if (!activity.tiers_live.some((tier) => tier.remaining_stock > 0)) {
      hint = "allOut";
      disabled = true;
    } else if (reachedPrizeLimit()) {
      hint = "cap";
      disabled = true;
    } else if (state.user.remaining_chances <= 0) {
      hint = "out";
      disabled = true;
    }
    draw.textContent = t(disabled && !state.drawing ? "closedButton" : label);
    draw.disabled = disabled;
    ui["box-hint"].textContent = t(hint);
  }

  function updateCampaign() {
    const cfg = state.activity.config;
    const previousLoc = state.loc;
    const activityLocale = cfg.default_locale || cfg.locales?.[0];
    state.locale = typeof activityLocale === "string" && activityLocale ? activityLocale : "en";
    const language = state.locale.split("-")[0].toLowerCase();
    const translated = ["en", "zh", "ja"].includes(language);
    state.loc = translated ? language : "en";
    document.documentElement.lang = translated ? state.locale : "en";
    ui["language-notice"].hidden = translated;
    applyTheme(cfg.theme);
    document.querySelectorAll("[data-text]").forEach((element) => {
      element.textContent = t(element.dataset.text);
    });

    const campaign = activeCopy(cfg);
    ui["hero-title"].textContent = campaign.title || t("title");
    ui["hero-subtitle"].textContent = campaign.subtitle || t("subtitle");
    ui["hero-title"].lang = campaign.title ? state.locale : document.documentElement.lang;
    ui["hero-subtitle"].lang = campaign.subtitle ? state.locale : document.documentElement.lang;
    const status = activityStatus();
    showRemaining(status === "open" ? state.user.remaining_chances : null);
    const leading = state.activity.tiers_live[0];
    ui["top-prize"].textContent = leading ? t(leading.remaining_stock > 0 ? "topPrize" : "topOut", {
      name: tierDisplay(leading).name, stock: leading.remaining_stock,
    }) : "";
    notice(ui["activity-notice"], status === "open" ? "" : t(closedHints[status] || "closedNow"), "warning");
    if (previousLoc !== state.loc) {
      renderQuiz();
      if (state.look) renderLook();
    }
    updateRules();
    updateDrawControls();
    updateShareControls();
  }

  function pendingStorageKey(activityId = state.activity.config.activity_id) {
    return `o4_style_edit:pending:${playScope}:${activityId}:${state.userId}`;
  }

  function setPending(id) {
    state.pending = id;
    writeStorage("sessionStorage", pendingStorageKey(), id);
  }

  async function syncActivity() {
    const version = ++state.refreshing;
    const requestedUser = state.userId;
    try {
      const encodedUser = encodeURIComponent(requestedUser);
      const [activity, user] = await Promise.all([
        json(playUrl("activity", "/api/activity")),
        json(playUrl(`user_state?user=${encodedUser}`, `/api/user_state?user_id=${encodedUser}`)),
      ]);
      if (version !== state.refreshing) return false;
      const sameActivity = state.activity?.config.activity_id === activity.config.activity_id;
      state.loadingActivity = false;
      state.activityError = null;
      state.activity = activity;
      state.user = user;
      state.pending = readStorage("sessionStorage", pendingStorageKey()) || (sameActivity ? state.pending : null);
      updateCampaign();
      if (state.view === "look" && !state.drawing && ui["draw-result"].hidden) restoreOutcome();
      return true;
    } catch (error) {
      if (version === state.refreshing) {
        state.loadingActivity = false;
        if (error.status === 404) {
          state.activityError = isPreview ? "previewExpired" : "activityMissing";
          state.activity = null;
          state.user = null;
          state.pending = null;
          showRemaining(null);
          ui["top-prize"].textContent = "";
        }
        if (!state.activity) notice(ui["activity-notice"], t(state.activityError || "unavailable"), "error");
        updateRules();
        updateDrawControls();
        updateShareControls();
      }
      return false;
    }
  }

  const totalQuestions = lookbook.questions.length;
  const primaryActions = ["nextColour", "nextMood", "reveal"];

  function renderPicks(target, choices, steps = totalQuestions) {
    const tags = lookbook.questions.slice(0, steps).flatMap((question) => {
      const chosen = question.options.find((option) => option.key === choices[question.key]);
      return chosen ? [node("li", "", chosen.label[state.loc])] : [];
    });
    target.setAttribute("aria-label", t("picked"));
    target.replaceChildren(...tags);
    target.hidden = tags.length === 0;
  }

  function renderQuiz() {
    const question = lookbook.questions[state.step];
    ui.hero.hidden = state.view === "look" || state.step !== 0 || Boolean(state.look);
    ui.question.textContent = question.title[state.loc];
    ui["question-hint"].textContent = question.hint[state.loc];
    ui["progress-label"].textContent = t("progress", { step: state.step + 1, total: totalQuestions });
    [...ui.progress.children].forEach((item, index) => {
      item.className = index === state.step ? "current" : index < state.step ? "done" : "";
    });
    renderPicks(ui["quiz-picks"], state.choices, state.step);
    ui.choices.dataset.kind = question.key;
    ui.choices.replaceChildren(...question.options.map((option) => {
      const label = node("label", "choice");
      const radio = node("input", "sr-only");
      radio.type = "radio";
      radio.name = "style-pick";
      radio.value = option.key;
      radio.checked = state.choices[question.key] === option.key;
      radio.disabled = Boolean(state.preparation);
      radio.setAttribute("aria-labelledby", `option-${option.key}`);
      label.append(radio);
      if (option.image) {
        const image = node("span", "choice-art sprite");
        image.style.cssText = lookbook.spriteStyle(option.image);
        image.setAttribute("aria-hidden", "true");
        label.append(image);
      } else if (option.colors) {
        const colors = node("span", "choice-art swatches");
        colors.setAttribute("aria-hidden", "true");
        for (const color of option.colors) {
          const dot = node("i");
          dot.style.background = color;
          colors.append(dot);
        }
        label.append(colors);
      }
      const name = node("strong", "", option.label[state.loc]);
      name.id = `option-${option.key}`;
      label.append(name);
      if (option.desc) {
        const description = node("span", "choice-caption", option.desc[state.loc]);
        description.id = `hint-${option.key}`;
        radio.setAttribute("aria-describedby", description.id);
        label.append(description);
      }
      radio.addEventListener("change", () => {
        state.choices[question.key] = option.key;
        ui["next-pick"].disabled = false;
        notice(ui["quiz-status"], "");
        persistLook();
      });
      return label;
    }));
    ui["back-pick"].hidden = state.step === 0;
    ui["back-pick"].disabled = Boolean(state.preparation);
    ui["next-pick"].textContent = t(state.preparation || primaryActions[state.step]);
    ui["next-pick"].disabled = Boolean(state.preparation) || !state.choices[question.key];
    ui["return-look"].hidden = !state.look;
    ui["return-look"].disabled = Boolean(state.preparation);
    ui.quiz.setAttribute("aria-busy", String(Boolean(state.preparation)));
  }

  let wardrobeRequest;
  function getWardrobe() {
    wardrobeRequest ||= json("/api/gameplay/wardrobe").then(({ items }) =>
      new Map(items.map((item) => [item.item_id, item]))).catch((error) => {
      wardrobeRequest = null;
      throw error;
    });
    return wardrobeRequest;
  }

  function lookKey() {
    return `o4_style_edit:look:${playScope}:${state.userId}`;
  }

  function persistLook() {
    const look = state.look;
    writeStorage("sessionStorage", lookKey(), JSON.stringify({
      choices: state.choices, step: state.step, view: state.view,
      budgetCents: state.budgetCents,
      look: look && {
        answers: look.answers, pieces: lookbook.selectedItems(look).map((item) => item.item_id), seen: look.seen,
      },
    }));
  }

  function validChoices(values) {
    return Object.fromEntries(lookbook.questions.flatMap((question) =>
      question.options.some((option) => option.key === values?.[question.key])
        ? [[question.key, values[question.key]]] : []));
  }

  async function restoreLook() {
    let saved;
    try { saved = JSON.parse(readStorage("sessionStorage", lookKey())); } catch { return; }
    if (!saved) return;
    state.choices = validChoices(saved.choices);
    if (Number.isSafeInteger(saved.budgetCents) && saved.budgetCents >= 0) {
      state.budgetCents = saved.budgetCents;
    }
    const firstUnanswered = lookbook.questions.findIndex((question) => !state.choices[question.key]);
    const lastReached = firstUnanswered < 0 ? totalQuestions - 1 : firstUnanswered;
    state.step = Number.isInteger(saved.step) ? Math.max(0, Math.min(saved.step, lastReached)) : 0;
    if (saved.look) {
      state.preparation = "openingLook";
      renderQuiz();
      try {
        const restored = lookbook.makeLook(validChoices(saved.look.answers), await getWardrobe());
        if (restored) {
          restored.indices = restored.groups.map((group, slot) =>
            Math.max(0, group.findIndex((item) => item.item_id === saved.look.pieces?.[slot])));
          if (Array.isArray(saved.look.seen)) restored.seen = saved.look.seen;
          state.look = restored;
        }
      } catch {
        notice(ui["quiz-status"], t("wardrobeError"));
      } finally {
        state.preparation = null;
      }
    }
    if (state.look && saved.view === "look") showLook(false);
    else renderQuiz();
  }

  function showLook(moveFocus = true) {
    state.view = "look";
    ui.hero.hidden = true;
    ui.quiz.hidden = true;
    ui.result.hidden = false;
    renderLook();
    if (ui["draw-result"].hidden) restoreOutcome();
    persistLook();
    if (moveFocus) {
      ui["look-title"].focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
  }

  async function revealLook() {
    if (state.preparation) return;
    state.preparation = "building";
    notice(ui["quiz-status"], "");
    renderQuiz();
    try {
      if (!state.look || lookbook.questions.some(({ key }) => state.look.answers[key] !== state.choices[key])) {
        const look = lookbook.makeLook(state.choices, await getWardrobe());
        if (!look) throw new Error("Wardrobe incomplete");
        state.look = look;
        state.lastChange = null;
      }
      showLook();
    } catch {
      notice(ui["quiz-status"], t("wardrobeError"));
    } finally {
      state.preparation = null;
      if (state.view === "quiz") {
        renderQuiz();
        ui["next-pick"].focus({ preventScroll: true });
      }
    }
  }

  function usd(cents) {
    return `USD ${(cents / 100).toFixed(2)}`;
  }

  function priceDifference(delta) {
    if (delta === 0) return t("samePrice");
    return t(delta < 0 ? "priceLess" : "priceMore", { amount: usd(Math.abs(delta)) });
  }

  function updateBudgetDisplay() {
    const total = lookbook.totalCents(state.look);
    ui["look-total"].textContent = usd(total);
    const limit = state.budgetCents;
    ui["budget-clear"].hidden = limit == null;
    const status = ui["budget-status"];
    status.hidden = limit == null;
    if (limit == null) {
      status.textContent = "";
      return;
    }
    status.dataset.over = String(total > limit);
    status.textContent = t(total > limit ? "budgetOver" : "budgetUnder", {
      limit: usd(limit), amount: usd(Math.max(0, total - limit)),
    });
  }

  function clearBudgetChoices() {
    notice(ui["budget-result"], "");
    ui["budget-choices"].replaceChildren();
    ui["budget-choices"].hidden = true;
  }

  function updateProduct(slot) {
    const item = lookbook.selectedItems(state.look)[slot];
    const card = ui["look-products"].children[slot];
    const name = lookbook.itemName(item, state.loc);
    card.querySelector(".product-art").style.cssText = lookbook.spriteStyle(item.item_id);
    card.querySelector(".product-name").textContent = name;
    card.querySelector(".product-note").textContent = lookbook.describeItem(state.look, item, state.loc);
    card.querySelector(".product-price").textContent = usd(lookbook.priceCents(item));
    const delta = card.querySelector(".product-delta");
    const last = state.lastChange;
    delta.hidden = last?.slot !== slot;
    if (!delta.hidden) {
      delta.dataset.higher = String(last.delta > 0);
      delta.textContent = priceDifference(last.delta);
    }
  }

  function updateLookPieces() {
    lookbook.roles.forEach((_, slot) => updateProduct(slot));
    updateBudgetDisplay();
  }

  function changeMessage(description, delta) {
    ui["swap-feedback"].hidden = false;
    ui["swap-status"].textContent = t("changeSummary", { description, difference: priceDifference(delta) });
  }

  function renderLastChange() {
    const change = state.lastChange;
    ui["swap-feedback"].hidden = !change;
    ui["undo-swap"].hidden = !change;
    if (!change) return;
    const name = change.slot == null ? null : lookbook.itemName(lookbook.selectedItems(state.look)[change.slot], state.loc);
    ui["undo-swap"].textContent = t(change.kind === "budget" ? "undoBudget" : "undo");
    changeMessage(name ? t("swapped", { name }) : t(change.kind === "budget" ? "budgetApplied" : "outfitChanged"), change.delta);
  }

  function commitLook(indices, slot, kind) {
    const before = state.look.indices;
    const delta = lookbook.totalCents(state.look, indices) - lookbook.totalCents(state.look, before);
    state.lastChange = { indices: before, slot, delta, kind };
    state.look.indices = indices;
    clearBudgetChoices();
    updateLookPieces();
    renderLastChange();
    persistLook();
    prepareCard();
  }

  function renderLook() {
    ui["look-title"].textContent = state.look.title[state.loc];
    ui["look-reason"].textContent = state.look.reason[state.loc];
    renderPicks(ui["look-picks"], state.look.answers);
    ui["budget-limit"].value = state.budgetCents == null ? "" : state.budgetCents / 100;
    clearBudgetChoices();
    ui["look-products"].replaceChildren(...lookbook.roles.map((role, slot) => {
      const card = node("div", "look-product");
      const visual = node("div", "product-art sprite");
      visual.setAttribute("aria-hidden", "true");
      const text = node("div", "product-label");
      text.append(node("span", "product-role", role[state.loc]), node("strong", "product-name"),
        node("span", "product-price"), node("span", "product-delta"), node("p", "product-note"));
      const swap = node("button", "swap", t("swap"));
      swap.type = "button";
      swap.setAttribute("aria-label", t("swapRole", { role: role[state.loc] }));
      swap.hidden = state.look.groups[slot].length < 2;
      swap.addEventListener("click", () => {
        const next = [...state.look.indices];
        next[slot] = (next[slot] + 1) % state.look.groups[slot].length;
        commitLook(next, slot);
      });
      card.append(visual, text, swap);
      return card;
    }));
    updateLookPieces();
    renderLastChange();
    prepareCard();
    updateDrawControls();
  }

  ui["another-look"].addEventListener("click", () => {
    const next = lookbook.nextLook(state.look, state.budgetCents ?? Infinity);
    if (next) commitLook(next, null, "alternative");
    else {
      ui["swap-feedback"].hidden = false;
      ui["swap-status"].textContent = t("noOtherLook");
    }
  });

  ui["undo-swap"].addEventListener("click", () => {
    if (!state.lastChange) return;
    const { slot, indices, delta, kind } = state.lastChange;
    state.look.indices = indices;
    state.lastChange = null;
    clearBudgetChoices();
    updateLookPieces();
    const name = slot == null ? null : lookbook.itemName(lookbook.selectedItems(state.look)[slot], state.loc);
    changeMessage(name ? t("restored", { name }) : t("lookRestored"), -delta);
    ui["undo-swap"].hidden = true;
    const returnTarget = slot == null ? (kind === "budget" ? ui["budget-options"].querySelector("summary") : ui["another-look"])
      : ui["look-products"].children[slot].querySelector(".swap");
    returnTarget.focus({ preventScroll: true });
    persistLook();
    prepareCard();
  });

  function renderBudgetChoices(limit) {
    clearBudgetChoices();
    const { options, lowest, highest } = lookbook.budgetLooks(state.look, limit, ui["budget-order"].value);
    if (!options.length) {
      notice(ui["budget-result"], t("budgetNoFit", { total: usd(lowest), amount: usd(lowest - limit) }));
      return;
    }
    let message = t("budgetMatches", { count: options.length, limit: usd(limit) });
    if (highest < limit) message += " " + t("budgetPoolCeiling", { total: usd(highest) });
    notice(ui["budget-result"], message);

    function choicesList(entries) {
      const list = node("ul", "budget-plan-list");
      for (const entry of entries) {
        const items = lookbook.selectedItems(state.look, entry.indices);
        const plan = node("li", "budget-plan");
        const details = node("div");
        details.append(node("strong", "budget-plan-price", usd(entry.total)),
          node("p", "budget-plan-items", items.map((item) => lookbook.itemName(item, state.loc)).join(" · ")));
        const apply = node("button", "button secondary", t(entry.changes ? "budgetApply" : "currentLook"));
        apply.type = "button";
        apply.disabled = !entry.changes;
        apply.addEventListener("click", () => {
          commitLook(entry.indices, null, "budget");
          ui["budget-options"].open = false;
          ui["budget-options"].querySelector("summary").focus({ preventScroll: true });
        });
        plan.append(details, apply);
        list.append(plan);
      }
      return list;
    }
    const choices = ui["budget-choices"];
    choices.append(choicesList(options.slice(0, 3)));
    if (options.length > 3) {
      const more = node("details", "budget-plan-more");
      more.append(node("summary", "", t("moreBudgetLooks", { count: options.length - 3 })), choicesList(options.slice(3)));
      choices.append(more);
    }
    choices.hidden = false;
  }

  ui["budget-form"].addEventListener("submit", (event) => {
    event.preventDefault();
    if (!state.look) return;
    const limit = Math.round(ui["budget-limit"].valueAsNumber * 100);
    if (!Number.isSafeInteger(limit) || limit < 0) {
      clearBudgetChoices();
      notice(ui["budget-result"], t("budgetInvalid"));
      return;
    }
    state.budgetCents = limit;
    updateBudgetDisplay();
    persistLook();
    renderBudgetChoices(limit);
  });
  ui["budget-limit"].addEventListener("input", clearBudgetChoices);
  ui["budget-order"].addEventListener("change", () => {
    if (!ui["budget-choices"].hidden) renderBudgetChoices(state.budgetCents);
  });
  ui["budget-clear"].addEventListener("click", () => {
    state.budgetCents = null;
    ui["budget-limit"].value = "";
    clearBudgetChoices();
    updateBudgetDisplay();
    persistLook();
    ui["budget-limit"].focus();
  });

  function canShareFile(file) {
    if (!file || !navigator.share || !navigator.canShare) return false;
    try {
      return navigator.canShare({ files: [file] });
    } catch {
      return false;
    }
  }
  let cardPromise;
  let downloadUrl;
  function prepareCard() {
    state.file = null;
    if (downloadUrl) {
      URL.revokeObjectURL(downloadUrl);
      downloadUrl = null;
    }
    ui["save-look"].removeAttribute("href");
    ui["save-look"].setAttribute("aria-disabled", "true");
    ui["retry-card"].hidden = true;
    notice(ui["card-status"], t("preparingCard"));
    const current = lookbook.cardFile(state.look, state.loc).catch(() => null);
    cardPromise = current;
    current.then((file) => {
      if (current !== cardPromise) return;
      state.file = file;
      if (file) {
        downloadUrl = URL.createObjectURL(file);
        ui["save-look"].href = downloadUrl;
        ui["save-look"].download = file.name;
        ui["save-look"].removeAttribute("aria-disabled");
        notice(ui["card-status"], "");
      } else {
        notice(ui["card-status"], t("fileError"));
        ui["retry-card"].hidden = false;
      }
      updateShareControls();
    });
    updateShareControls();
  }

  function bonusAvailable() {
    return activityStatus() === "open"
      && state.user?.share_bonus_max > state.user?.bonus_draws
      && !reachedPrizeLimit()
      && state.activity.tiers_live.some((tier) => tier.remaining_stock > 0);
  }

  function updateShareControls() {
    ui["share-look"].hidden = !canShareFile(state.file);
    ui["share-look"].disabled = !state.file || state.sharing;
    ui["share-look"].textContent = t(bonusAvailable() ? "shareBonus" : "share");
  }

  ui["save-look"].addEventListener("click", () => {
    if (state.file) notice(ui["card-status"], t("saved"));
  });
  ui["retry-card"].addEventListener("click", prepareCard);

  ui["share-look"].addEventListener("click", async () => {
    if (!canShareFile(state.file) || state.sharing) return;
    state.sharing = true;
    updateShareControls();
    const bonus = bonusAvailable();
    const user = state.userId;
    const activityId = state.activity?.config.activity_id;
    try {
      await navigator.share({ title: state.look.title[state.loc], files: [state.file] });
      notice(ui["card-status"], t("shared"));
      if (bonus && user === state.userId && activityId === state.activity?.config.activity_id) {
        const response = await post(playUrl("share_bonus", "/api/gameplay/share_bonus"), { user_id: user }).catch(() => null);
        if (response?.granted) {
          state.user.remaining_chances = response.remaining_chances;
          state.user.bonus_draws = response.bonus_draws;
          showRemaining(response.remaining_chances);
          updateDrawControls();
          await syncActivity();
          notice(ui["card-status"], t("bonusGranted"));
        } else {
          await syncActivity();
          notice(ui["card-status"], t("bonusUnavailable"));
        }
      }
    } catch (error) {
      if (error.name !== "AbortError") notice(ui["card-status"], t("shareFailed"));
    } finally {
      state.sharing = false;
      updateShareControls();
    }
  });

  function renderDraw(data, previous = false) {
    const box = ui["draw-result"];
    const content = [];
    if (previous) content.push(node("p", "progress-label", t("lastResult")));
    if (data.prize_id) {
      const tier = state.activity.tiers_live.find((candidate) => candidate.prize_id === data.prize_id) || {};
      const display = tierDisplay(tier);
      content.push(node("strong", "", t("won", { name: display.name })), node("p", "", display.usage));
      box.className = "notice";
    } else {
      content.push(node("strong", "", t("lost")), node("p", "", t("keepLook")));
      box.className = "notice warning";
    }
    const count = state.user.remaining_chances;
    content.push(node("p", "draw-followup", t(count === 1 ? "remainingOne" : "remainingInfo", { count })));
    const lookLink = node("button", "text-button", t("keepLookLink"));
    lookLink.type = "button";
    lookLink.addEventListener("click", focusLook);
    content.push(lookLink);
    box.replaceChildren(...content);
    box.hidden = false;
  }

  function restoreOutcome() {
    if (state.pending) {
      notice(ui["draw-result"], t("pending"), "error");
    } else if (state.user?.history?.length) {
      const history = state.user.history;
      const latest = reachedPrizeLimit() ? history.find((entry) => entry.prize_id) || history[0] : history[0];
      renderDraw(latest, true);
    }
  }

  async function openBox() {
    if (!state.look || !state.activity || ui.draw.disabled) return;
    state.drawing = true;
    const retry = state.pending;
    const requestId = retry || `ui_${uid()}`;
    setPending(requestId);
    updateDrawControls();
    notice(ui["draw-result"], "", "");
    const user = state.userId;
    const activityId = state.activity.config.activity_id;
    try {
      if (retry) {
        if (!await syncActivity()) {
          if (state.activityError) {
            notice(ui["draw-result"], t(state.activityError), "warning");
            return;
          }
          throw new Error("Connection unavailable");
        }
        if (activityId !== state.activity.config.activity_id) {
          writeStorage("sessionStorage", pendingStorageKey(activityId), null);
          return;
        }
        const confirmed = state.user.history?.find((entry) => entry.request_id === requestId);
        if (confirmed) {
          setPending(null);
          renderDraw(confirmed);
          return;
        }
      }
      const data = await post(playUrl("draw", "/api/draw"), { user_id: user, request_id: requestId });
      if (ui["simulate-drop"].checked) {
        ui["simulate-drop"].checked = false;
        throw new Error("Response unavailable");
      }
      setPending(null);
      state.user.remaining_chances = data.remaining_chances;
      if (data.prize_id) state.user.user_wins += 1;
      showRemaining(data.remaining_chances);
      renderDraw(data);
      syncActivity();
    } catch (error) {
      if (error.status === 403) {
        setPending(null);
        notice(ui["draw-result"], t(error.code === "audience_restricted" ? "ineligible" : "closedNow"), "warning");
      } else if (error.status === 429) {
        setPending(null);
        state.user.remaining_chances = 0;
        showRemaining(0);
        notice(ui["draw-result"], t("out"), "warning");
      } else if (error.status === 404) {
        setPending(null);
        notice(ui["draw-result"], t(isPreview ? "previewExpired" : "activityMissing"), "warning");
      } else {
        notice(ui["draw-result"], t("pending"), "error");
      }
      syncActivity();
    } finally {
      state.drawing = false;
      updateDrawControls();
      updateShareControls();
      if (!ui["rules-dialog"].open && !ui["draw-result"].hidden) ui["draw-result"].focus();
    }
  }

  function focusLook() {
    ui["look-title"].focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }

  function showQuestion() {
    state.view = "quiz";
    ui.result.hidden = true;
    ui.quiz.hidden = false;
    notice(ui["quiz-status"], "");
    renderQuiz();
    persistLook();
    ui.question.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }

  ui["next-pick"].addEventListener("click", () => {
    if (state.preparation || !state.choices[lookbook.questions[state.step].key]) return;
    if (state.step === totalQuestions - 1) {
      revealLook();
      return;
    }
    state.step += 1;
    showQuestion();
  });
  ui["back-pick"].addEventListener("click", () => {
    if (state.preparation || state.step === 0) return;
    state.step -= 1;
    showQuestion();
  });
  ui.retake.addEventListener("click", () => {
    state.step = 0;
    state.choices = { ...state.look.answers };
    showQuestion();
  });
  ui["return-look"].addEventListener("click", () => {
    if (!state.look) return;
    state.choices = { ...state.look.answers };
    showLook();
  });
  ui.draw.addEventListener("click", openBox);
  async function refreshRules(userRequested = false) {
    ui["refresh-stock"].disabled = true;
    if (userRequested) notice(ui["stock-status"], t("refreshing"));
    const ok = await syncActivity();
    notice(ui["stock-status"], ok ? (userRequested ? t("refreshed") : "") : t("refreshFailed"));
    ui["refresh-stock"].disabled = false;
  }
  function openRules() {
    updateRules();
    ui["rules-dialog"].showModal();
    refreshRules();
  }
  ui["show-rules"].addEventListener("click", openRules);
  ui["box-rules"].addEventListener("click", openRules);
  ui["refresh-stock"].addEventListener("click", () => refreshRules(true));

  if (isPreview && params.get("demo") === "1") {
    ui["demo-tools"].hidden = false;
    ui["demo-user"].value = state.userId;
    ui["demo-user-form"].addEventListener("submit", async (event) => {
      event.preventDefault();
      const value = ui["demo-user"].value.trim();
      if (!value || state.drawing || state.sharing) return;
      state.userId = value;
      state.user = null;
      state.pending = null;
      state.loadingActivity = true;
      writeStorage(playerStorage, playerKey, value);
      showRemaining(null);
      notice(ui["draw-result"], "", "");
      notice(ui["card-status"], "");
      updateDrawControls();
      await syncActivity();
    });
  }

  renderQuiz();
  restoreLook();
  syncActivity();
})();
