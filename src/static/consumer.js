(() => {
  const params = new URLSearchParams(location.search);
  const isPreview = location.pathname === "/preview";
  const activityKey = isPreview ? null : params.get("activity");
  const playScope = isPreview ? "/api/preview/" + encodeURIComponent(params.get("session") || "missing")
    : activityKey ? "/api/play/" + encodeURIComponent(activityKey) : "";
  const playUrl = (resource, fallback) => playScope ? playScope + "/" + resource : fallback;
  const playerStorage = isPreview ? sessionStorage : localStorage;
  const playerKey = isPreview ? "o4_preview_user_id" : "o4_user_id";
  const state = {
    userId: playerStorage.getItem(playerKey) || (isPreview ? "preview_player" : "guest_01"),
    activity: null,
    userState: null,
    quiz: { occasion: "party", palette: "neutral", vibe: "apparel" },
    isDrawing: false,
    pendingRequestId: null,
  };

  if (playScope) document.querySelector('[data-i18n="navConsumer"]').href = location.pathname + location.search;
  if (isPreview) document.getElementById("previewModeBanner").hidden = false;
  if (activityKey) {
    document.querySelector('[data-i18n="navOps"]').hidden = true;
    document.getElementById("networkDemo").hidden = true;
  }

  const I18N = {
    en: {
      brandName: "O4 Promo Studio",
      navConsumer: "Consumer View",
      navOps: "Ops Workbench",
      playerLabel: "Player:",
      switchBtn: "Switch",
      chancesLeft: "Chances left",
      rulesBtn: "Odds & Rules",
      quizHeading: "Step 1 · Pick Your Style Vibe",
      quizBadge: "3 quick picks",
      q1Label: "1. What occasion are you shopping for?",
      q1PartyTitle: "Festive Party",
      q1PartySub: "Statement looks / Evening glam",
      q1WorkTitle: "Daily Commute",
      q1WorkSub: "Tailored & chic / Everyday staples",
      q1CozyTitle: "Cozy Refresh",
      q1CozySub: "Soft comfort / Warm home mood",
      q1TravelTitle: "Light Getaway",
      q1TravelSub: "Resort ease / Active outdoors",
      q2Label: "2. Which colour palette speaks to you?",
      q2NeutralTitle: "Minimal Neutrals",
      q2NeutralSub: "Oatmeal / Ivory / Charcoal",
      q2RichTitle: "Rich Heritage",
      q2RichSub: "Burgundy / Forest / Navy",
      q2PastelTitle: "Soft Pastels",
      q2PastelSub: "Lavender / Blush / Mist Blue",
      q2WarmTitle: "Warm Caramel",
      q2WarmSub: "Caramel Brown / Mustard",
      q3Label: "3. Which category do you want to explore first?",
      q3ApparelTitle: "Fashion & Shoes",
      q3ApparelSub: "Dresses / Coats / Accessories",
      q3HomeTitle: "Home Living",
      q3HomeSub: "Bedding / Scents / Organisers",
      q3ActiveTitle: "Active & Leisure",
      q3ActiveSub: "Leggings / Camp / Sneakers",
      q3GiftTitle: "Gift Picks",
      q3GiftSub: "Top-rated / Gifting favourites",
      revealBtn: "Reveal My Style & Unlock Box",
      styleCardTag: "Your Style Card",
      retakeBtn: "Retake Quiz",
      catalogHeading: "Curated Picks for You",
      boxHeading: "Step 3 · Open Your Mystery Box",
      tapToOpen: "Tap to Open",
      openBoxBtn: "Open Mystery Box",
      shareBtn: "Share Style Card (+1 Bonus Chance)",
      poolHeading: "Prize Pool & Live Stock",
      refreshBtn: "Refresh",
      netSimSummary: "Demo Helper: Network Drop Recovery Test (CX-E09)",
      netSimDesc: "When checked, the next box open sends a real request with a unique request_id, then simulates a network drop on response to demonstrate that the UI never fakes a win and safely reconciles the true outcome without double-charging.",
      netSimCheck: "Simulate network timeout on next box open",
      complianceFooter: "Style recommendations are for outfit inspiration only and do not guarantee a prize. All prize odds and stock limits are publicly disclosed and strictly enforced by the server.",
      rulesModalTitle: "Campaign Rules & Prize Odds",
      closeBtn: "Close",
      userModalTitle: "Switch Test Player ID",
      userModalDesc: "Each user_id tracks its own remaining chances and win cap for testing.",
      confirmBtn: "Confirm",
      cancelBtn: "Cancel",
      defaultTitle: "Style Quest & Mystery Box",
      defaultSub: "3 quick style picks → Your curated capsule edit → Unlock a surprise reward",
      topPrizeFmt: "Top Prize: {name} ({stock} left)",
      notStartedBanner: "This campaign hasn't started yet ({start} – {end}). You can preview the rules and curated picks now.",
      endedBanner: "This campaign ended on {end}. Thanks for joining — stay tuned for the next drop!",
      oddsRowFmt: "Odds {pct}% · Total {total}",
      soldOutTag: "Sold Out",
      leftTagFmt: "{stock} left",
      totalOddsFmt: "Overall win rate {winPct}% · Non-winning rate {noWinPct}%",
      modalWindowLabel: "Campaign Window:",
      modalRulesLabel: "Participation Rules:",
      modalRulesFallback: "Base {draws} chances per user, max {wins} win(s).",
      modalRulesUnlimited: "Base {draws} chances per user, with no win cap.",
      modalRulesDaily: "Base chances reset at local midnight.",
      modalRulesCampaign: "Base chances are counted across the campaign.",
      modalRulesShare: "Sharing can add up to {bonus} bonus chance(s).",
      modalOddsLabel: "Disclosed Prize Odds & Live Stock:",
      drawingBtn: "Checking stock & opening...",
      notStartedBtn: "Not Started Yet",
      endedBtn: "Campaign Ended",
      outsideWindowHint: "Outside the active campaign window; no chances will be used.",
      noChancesBtn: "No Chances Left",
      noChancesShareHint: "Base chances used up — tap \"Share Style Card\" below for +1 bonus chance!",
      noChancesDoneHint: "All chances for this round have been used. Come back next round!",
      noChancesBanner: "No chances left (0 remaining): {hint}",
      retryBtn: "Safely Retry Last Unconfirmed Open",
      chancesHintFmt: "{rem} chance(s) left · Odds and stock are transparently enforced",
      winBoxTitle: "You Won!",
      winHeadingFmt: "Unlocked: {name}",
      howToUseLabel: "How to use:",
      remainingUpdatedFmt: "Remaining chances updated to {rem}.",
      noWinBoxTitle: "Style Unlocked!",
      noWinHeading: "No prize this time, but your style edit is saved",
      noWinFallback: "So close! Browse your curated picks or share your style card for another chance.",
      noWinSubFmt: "Remaining chances: {rem} (if a tier just sold out, it resolves as non-winning).",
      activityClosedErr: "Campaign Not Open:",
      outsideWindowErr: "Outside the active campaign window.",
      noChancesErrTitle: "No Chances Left:",
      noChancesErrDesc: "0 chances remaining to open a box.",
      netErrTitle: "Network / Server Unreachable ({msg})",
      netErrDesc: "Rest assured: we never fake a win. Your idempotent request_id is preserved while we sync your true chances and win history from the server.",
      syncBtn: "Sync True State",
      reconciledFmt: "State reconciled: your previous request was already processed by the server (Outcome: {outcome}). Current chances: {rem} — no duplicate charge!",
      noPrizeLabel: "No prize",
      shareGrantedFmt: "Shared! +1 bonus chance added. Current chances: {rem}.",
      shareNoneFallback: "No more share bonus chances available.",
      fallbackUse: "Auto-applies at checkout or in your member rewards.",
      couponFmt: "{value} {currency} Voucher",
      couponUseMinFmt: "Auto-applies at checkout on orders {min} {currency}+.",
      couponUseFmt: "Select this voucher at checkout to apply.",
      productFmt: "{value} {currency} Special Deal",
      productUse: "Purchase 1 eligible campaign item at the promotional price.",
      freeShipName: "Free Express Shipping",
      freeShipUse: "Select standard/express shipping at checkout to waive the fee once.",
      pointsFmt: "{value} Member Points",
      pointsUse: "Credited instantly to your points balance for checkout discounts.",
    },
    zh: {
      brandName: "O4 大促互动实验室",
      navConsumer: "消费者玩法页",
      navOps: "运营配置工作台",
      playerLabel: "当前玩家：",
      switchBtn: "切换账号",
      chancesLeft: "剩余机会",
      rulesBtn: "概率与名额公示",
      quizHeading: "Step 1 · 选出你的大促灵感偏好",
      quizBadge: "3 题即刻解锁",
      q1Label: "1. 你这次最想为哪种场景做准备？",
      q1PartyTitle: "节日派对",
      q1PartySub: "闪耀吸睛 / 晚宴聚会",
      q1WorkTitle: "日常通勤",
      q1WorkSub: "利落高级 / 百搭实穿",
      q1CozyTitle: "居家焕新",
      q1CozySub: "柔软舒适 / 氛围感",
      q1TravelTitle: "轻盈出行",
      q1TravelSub: "度假漫游 / 活力户外",
      q2Label: "2. 哪组色彩氛围最击中你？",
      q2NeutralTitle: "极简燕麦灰",
      q2NeutralSub: "燕麦 / 象牙白 / 墨黑",
      q2RichTitle: "复古浓郁调",
      q2RichSub: "酒红 / 墨绿 / 藏青",
      q2PastelTitle: "柔雾粉紫蓝",
      q2PastelSub: "薰衣草紫 / 浅粉 / 雾霾蓝",
      q2WarmTitle: "暖阳焦糖系",
      q2WarmSub: "焦糖棕 / 芥末黄",
      q3Label: "3. 这波大促最想重点逛哪类好物？",
      q3ApparelTitle: "服饰鞋包",
      q3ApparelSub: "连衣裙 / 外套 / 配饰",
      q3HomeTitle: "居家美学",
      q3HomeSub: "床品 / 香薰 / 收纳",
      q3ActiveTitle: "运动休闲",
      q3ActiveSub: "瑜伽裤 / 露营 / 跑鞋",
      q3GiftTitle: "心意送礼",
      q3GiftSub: "高评分好物 / 礼赠推荐",
      revealBtn: "生成我的风格卡 & 解锁盲盒",
      styleCardTag: "专属大促风格卡",
      retakeBtn: "重选偏好",
      catalogHeading: "为你匹配的真实目录清单",
      boxHeading: "Step 3 · 开启你的大促权益盲盒",
      tapToOpen: "点击开盒",
      openBoxBtn: "立即拆开盲盒",
      shareBtn: "分享风格卡（可领额外次数）",
      poolHeading: "奖品名额与实时库存",
      refreshBtn: "刷新状态",
      netSimSummary: "演示辅助：网络异常恢复自测开关（用于验证 CX-E09）",
      netSimDesc: "勾选后，下一次“点击开盒”会先向服务端发出带唯一 request_id 的真实请求，随后在前端模拟网络丢包中断，演示界面如何在断网时绝不误报中奖，并通过状态同步与幂等重试找回真实结果而不重复扣次数。",
      netSimCheck: "模拟下一次开盒响应断网超时",
      complianceFooter: "个性化风格与商品推荐仅作穿搭灵感参考，不构成任何中奖许诺；奖品概率与名额公开透明，发放结果严格由服务端按公示概率与剩余库存决定。",
      rulesModalTitle: "活动规则与中奖概率公示",
      closeBtn: "关闭",
      userModalTitle: "切换或输入测试用户 ID",
      userModalDesc: "不同 user_id 独立计算参与次数和中奖上限，用于演示多人/次数耗尽状态。",
      confirmBtn: "确认切换",
      cancelBtn: "取消",
      defaultTitle: "大促风格测试 × 惊喜盲盒",
      defaultSub: "30 秒测出大促风格，解锁搭配好物并拆盲盒",
      topPrizeFmt: "头奖：{name}（余 {stock} 份）",
      notStartedBanner: "活动尚未开始（开放时间：{start} 至 {end}），你可以先预览规则与单品。",
      endedBanner: "本场活动已于 {end} 结束，感谢参与！下场大促即将开启。",
      oddsRowFmt: "中奖率 {pct}% · 总名额 {total}",
      soldOutTag: "已抢光",
      leftTagFmt: "余 {stock} 份",
      totalOddsFmt: "综合中奖率 {winPct}%，未中奖概率 {noWinPct}%",
      modalWindowLabel: "活动时间：",
      modalRulesLabel: "参与规则：",
      modalRulesFallback: "每人基础 {draws} 次机会，最多中奖 {wins} 次",
      modalRulesUnlimited: "每人基础 {draws} 次机会，中奖次数不限。",
      modalRulesDaily: "基础次数在活动当地时间每天零点重置。",
      modalRulesCampaign: "基础次数按整场活动累计。",
      modalRulesShare: "分享最多额外获得 {bonus} 次机会。",
      modalOddsLabel: "各档公开概率与当前余量：",
      drawingBtn: "正在校验库存并开盒...",
      notStartedBtn: "活动尚未开始",
      endedBtn: "活动已结束",
      outsideWindowHint: "当前不在活动开放时间窗口内，不会消耗次数",
      noChancesBtn: "次数已用完",
      noChancesShareHint: "基础次数已用完，点击下方「分享风格卡」可再获 1 次机会！",
      noChancesDoneHint: "本轮可用次数已全部用完，欢迎明天或下场活动再来！",
      noChancesBanner: "次数已用完（0 次剩余）：{hint}",
      retryBtn: "安全重试上次未确认的开盒",
      chancesHintFmt: "当前剩余 {rem} 次机会 · 中奖概率与库存全程公开",
      winBoxTitle: "中奖啦!",
      winHeadingFmt: "恭喜开出：{name}",
      howToUseLabel: "使用说明：",
      remainingUpdatedFmt: "剩余机会已实时更新为 {rem} 次",
      noWinBoxTitle: "收获灵感!",
      noWinHeading: "本次未中奖，但你的风格清单已保存",
      noWinFallback: "这次差一点点！看看为你挑的灵感单品或分享给好友再来一次吧～",
      noWinSubFmt: "剩余机会：{rem} 次（如该档奖品刚被抢光，系统亦会按未中奖处理）",
      activityClosedErr: "活动未开放：",
      outsideWindowErr: "不在活动时间窗口内",
      noChancesErrTitle: "机会已用完：",
      noChancesErrDesc: "当前剩余 0 次，无法继续开盒。",
      netErrTitle: "网络/服务暂不可达（{msg}）",
      netErrDesc: "请放心：我们不会虚报中奖。系统已保留本次幂等请求号，正在向服务端核对您的真实剩余次数与历史中奖记录。",
      syncBtn: "同步真实状态",
      reconciledFmt: "状态已核对恢复：刚才那次请求服务端已实际处理（结果：{outcome}），当前剩余 {rem} 次，未丢失也未重复扣次！",
      noPrizeLabel: "未中奖",
      shareGrantedFmt: "分享成功！已额外获得 1 次机会，当前剩余 {rem} 次。",
      shareNoneFallback: "暂无可领取的分享次数",
      fallbackUse: "可在结算页自动抵扣或查看会员账户权益。",
      couponFmt: "{value} {currency} 优惠券",
      couponUseMinFmt: "订单满 {min} {currency} 时结算自动抵扣。",
      couponUseFmt: "下单结算时选择本券即可抵扣。",
      productFmt: "{value} {currency} 特惠购",
      productUse: "进入指定活动商品页即可按活动到手价购买 1 件。",
      freeShipName: "免邮特权 1 次",
      freeShipUse: "结算选择标准配送即可自动免除运费。",
      pointsFmt: "{value} 平台积分",
      pointsUse: "实时发放至积分账户，可用于下次下单抵扣。",
    },
  };

  const CATEGORY_EN = {
    "女装": "Women's",
    "男装": "Men's",
    "鞋履": "Footwear",
    "箱包配饰": "Bags & Accessories",
    "家纺": "Home Textiles",
    "家居收纳": "Home Storage",
    "厨房餐具": "Kitchen & Dining",
    "家居装饰": "Home Decor",
    "运动户外": "Active & Outdoor",
  };

  const COLOR_EN = {
    "燕麦色": "Oatmeal",
    "象牙白": "Ivory",
    "浅灰": "Light Grey",
    "黑色": "Black",
    "酒红": "Burgundy",
    "墨绿": "Forest Green",
    "藏青": "Navy",
    "浅粉": "Blush Pink",
    "薰衣草紫": "Lavender",
    "雾霾蓝": "Mist Blue",
    "焦糖": "Caramel",
    "芥末黄": "Mustard",
  };

  const els = {
    currentUserLabel: document.getElementById("currentUserLabel"),
    remainingChances: document.getElementById("remainingChances"),
    activityClosedBanner: document.getElementById("activityClosedBanner"),
    siteBadge: document.getElementById("siteBadge"),
    heroTitle: document.getElementById("heroTitle"),
    heroSub: document.getElementById("heroSub"),
    topPrizeHint: document.getElementById("topPrizeHint"),
    tierListBox: document.getElementById("tierListBox"),
    quizSection: document.getElementById("quizSection"),
    resultStageCard: document.getElementById("resultStageCard"),
    personaTitle: document.getElementById("personaTitle"),
    personaDesc: document.getElementById("personaDesc"),
    catalogPicks: document.getElementById("catalogPicks"),
    mysteryBoxEl: document.getElementById("mysteryBoxEl"),
    mysteryBoxText: document.getElementById("mysteryBoxText"),
    drawBtn: document.getElementById("drawBtn"),
    drawSubHint: document.getElementById("drawSubHint"),
    drawOutcomeBox: document.getElementById("drawOutcomeBox"),
    shareBonusBtn: document.getElementById("shareBonusBtn"),
    shareFeedback: document.getElementById("shareFeedback"),
    simulateNetErrChk: document.getElementById("simulateNetErrChk"),
    rulesModal: document.getElementById("rulesModal"),
    rulesModalBody: document.getElementById("rulesModalBody"),
    userModal: document.getElementById("userModal"),
    customUserIdInput: document.getElementById("customUserIdInput"),
  };

  function isZhLocale(loc) {
    return String(loc || "").toLowerCase().startsWith("zh");
  }

  function t(loc, key, vars = {}) {
    const dict = isZhLocale(loc) ? I18N.zh : I18N.en;
    let str = dict[key] ?? I18N.en[key] ?? key;
    for (const [k, v] of Object.entries(vars)) {
      str = str.replaceAll(`{${k}}`, String(v ?? ""));
    }
    return str;
  }

  function applyStaticI18n(loc) {
    document.documentElement.lang = loc || "en";
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      const key = el.getAttribute("data-i18n");
      el.textContent = t(loc, key);
    });
  }

  function makeReqId() {
    if (window.crypto && crypto.randomUUID) return "ui_" + crypto.randomUUID();
    return "ui_" + Date.now() + "_" + Math.random().toString(16).slice(2, 10);
  }

  function escapeHtml(s) {
    return String(s ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function getLocaleCopy(cfg) {
    const loc = cfg.default_locale || (cfg.locales && cfg.locales[0]) || "en";
    const copyObj = (cfg.copy && (cfg.copy[loc] || Object.values(cfg.copy)[0])) || {};
    return { loc, copyObj };
  }

  function getTierDisplay(tier, loc) {
    const i18n = (tier.i18n && (tier.i18n[loc] || Object.values(tier.i18n)[0])) || {};
    const rw = tier.reward || {};
    let fallbackName = tier.prize_id;
    let fallbackUse = t(loc, "fallbackUse");
    if (rw.type === "coupon") {
      fallbackName = t(loc, "couponFmt", { value: rw.value, currency: rw.currency || "" });
      fallbackUse = rw.min_spend
        ? t(loc, "couponUseMinFmt", { min: rw.min_spend, currency: rw.currency || "" })
        : t(loc, "couponUseFmt");
    } else if (rw.type === "product") {
      fallbackName = t(loc, "productFmt", { value: rw.value, currency: rw.currency || "" });
      fallbackUse = t(loc, "productUse");
    } else if (rw.type === "free_shipping") {
      fallbackName = t(loc, "freeShipName");
      fallbackUse = t(loc, "freeShipUse");
    } else if (rw.type === "points") {
      fallbackName = t(loc, "pointsFmt", { value: rw.value });
      fallbackUse = t(loc, "pointsUse");
    }
    return {
      name: i18n.name || fallbackName,
      howToUse: i18n.how_to_use || fallbackUse,
    };
  }

  function applyTheme(cfg) {
    const theme = cfg.theme || {};
    const root = document.documentElement;
    if (theme.primary) root.style.setProperty("--primary", theme.primary);
    if (theme.secondary) root.style.setProperty("--secondary", theme.secondary);
    if (theme.background) root.style.setProperty("--bg", theme.background);
    if (theme.text) root.style.setProperty("--text", theme.text);
    document.body.dir = theme.rtl ? "rtl" : "ltr";
  }

  function renderActivityAndState() {
    if (!state.activity || !state.userState) return;
    const cfg = state.activity.config;
    const status = state.userState.activity_status || state.activity.activity_status;
    const tiersLive = state.activity.tiers_live || [];
    const { loc, copyObj } = getLocaleCopy(cfg);
    applyTheme(cfg);
    applyStaticI18n(loc);

    els.currentUserLabel.textContent = state.userId;
    els.remainingChances.textContent = String(state.userState.remaining_chances);

    els.siteBadge.textContent = cfg.region || "—";
    const titleText = copyObj.title || t(loc, "defaultTitle");
    els.heroTitle.textContent = titleText;
    document.title = `${isPreview ? "未上线 · " : ""}${titleText} | O4`;
    els.heroSub.textContent = copyObj.subtitle || t(loc, "defaultSub");

    if (tiersLive.length > 0) {
      const top = getTierDisplay(tiersLive[0], loc);
      els.topPrizeHint.textContent = t(loc, "topPrizeFmt", {
        name: top.name,
        stock: tiersLive[0].remaining_stock,
      });
    }

    // Banner for not_started / ended (CX-E07)
    if (status === "not_started") {
      els.activityClosedBanner.style.display = "block";
      els.activityClosedBanner.textContent = t(loc, "notStartedBanner", {
        start: cfg.time_window?.start || "-",
        end: cfg.time_window?.end || "-",
      });
    } else if (status === "ended") {
      els.activityClosedBanner.style.display = "block";
      els.activityClosedBanner.textContent = t(loc, "endedBanner", {
        end: cfg.time_window?.end || "-",
      });
    } else if (status === "offline" || status === "ineligible") {
      els.activityClosedBanner.style.display = "block";
      els.activityClosedBanner.textContent = availabilityText(status, loc);
    } else {
      els.activityClosedBanner.style.display = "none";
    }

    // Tier list & stock status (CX-E02, CX-E08)
    const totalProb = tiersLive.reduce((acc, tier) => acc + Number(tier.probability || 0), 0);
    els.tierListBox.innerHTML = tiersLive.map((tier) => {
      const disp = getTierDisplay(tier, loc);
      const pct = (Number(tier.probability || 0) * 100).toFixed(1);
      const soldOut = Number(tier.remaining_stock) <= 0;
      return `
        <div class="tier-row">
          <div>
            <strong>${escapeHtml(disp.name)}</strong>
            <div class="muted">${escapeHtml(t(loc, "oddsRowFmt", { pct, total: tier.stock_total }))}</div>
          </div>
          <div>
            ${soldOut
              ? `<span class="tag tag-soldout">${escapeHtml(t(loc, "soldOutTag"))}</span>`
              : `<span class="tag tag-ok">${escapeHtml(t(loc, "leftTagFmt", { stock: tier.remaining_stock }))}</span>`}
          </div>
        </div>
      `;
    }).join("") + `<div class="muted" style="margin-top:8px;">${escapeHtml(t(loc, "totalOddsFmt", {
      winPct: (totalProb * 100).toFixed(1),
      noWinPct: Math.max(0, (1 - totalProb) * 100).toFixed(1),
    }))}</div>`;

    // Rules modal body
    const currentRules = t(loc, state.userState.per_user_wins == null ? "modalRulesUnlimited" : "modalRulesFallback", {
      draws: state.userState.per_user_draws,
      wins: state.userState.per_user_wins,
    });
    const rulesText = activityKey || isPreview ? [currentRules,
      t(loc, cfg.limits?.reset_period === "daily" ? "modalRulesDaily" : "modalRulesCampaign"),
      state.userState.share_bonus_max > 0 ? t(loc, "modalRulesShare", { bonus: state.userState.share_bonus_max }) : "",
    ].filter(Boolean).join(" ") : copyObj.rules || currentRules;
    els.rulesModalBody.innerHTML = `
      <p><strong>${escapeHtml(t(loc, "modalWindowLabel"))}</strong> ${escapeHtml(cfg.time_window?.start)} ~ ${escapeHtml(cfg.time_window?.end)} (${escapeHtml(cfg.time_window?.timezone || "-")})</p>
      <p><strong>${escapeHtml(t(loc, "modalRulesLabel"))}</strong> ${escapeHtml(rulesText)}</p>
      <p><strong>${escapeHtml(t(loc, "modalOddsLabel"))}</strong></p>
      ${els.tierListBox.innerHTML}
    `;

    els.mysteryBoxText.textContent = t(loc, "tapToOpen");
    updateDrawButtonState();
  }

  function availabilityText(status, loc) {
    if (status === "ineligible") return loc === "zh" ? "当前用户不在本活动参与范围内。" : "Your account is not eligible for this event.";
    return loc === "zh" ? "活动已下线。" : "This event is offline.";
  }

  function updateDrawButtonState() {
    if (!state.activity || !state.userState) return;
    const { loc } = getLocaleCopy(state.activity.config);
    const status = state.userState.activity_status || state.activity.activity_status;
    const rem = state.userState.remaining_chances;
    if (state.isDrawing) {
      els.drawBtn.disabled = true;
      els.drawBtn.textContent = t(loc, "drawingBtn");
      els.mysteryBoxEl.classList.add("shaking");
      return;
    }
    els.mysteryBoxEl.classList.remove("shaking");
    if (status !== "open") {
      els.drawBtn.disabled = true;
      els.drawBtn.textContent = status === "not_started" ? t(loc, "notStartedBtn") : t(loc, "endedBtn");
      els.drawSubHint.textContent = (status === "offline" || status === "ineligible")
        ? availabilityText(status, loc) : t(loc, "outsideWindowHint");
      if (playScope) {
        els.shareBonusBtn.disabled = true;
        els.drawBtn.textContent = els.drawSubHint.textContent;
      }
      return;
    }
    if (playScope) els.shareBonusBtn.disabled = false;
    if (rem <= 0) {
      els.drawBtn.disabled = true;
      els.drawBtn.textContent = t(loc, "noChancesBtn");
      const canShare = (state.userState.share_bonus_max || 0) > (state.userState.bonus_draws || 0);
      els.drawSubHint.textContent = canShare ? t(loc, "noChancesShareHint") : t(loc, "noChancesDoneHint");
      if (!els.drawOutcomeBox.innerHTML) {
        els.drawOutcomeBox.style.display = "block";
        els.drawOutcomeBox.innerHTML = `<div class="alert alert-warn">${escapeHtml(t(loc, "noChancesBanner", { hint: els.drawSubHint.textContent }))}</div>`;
      }
      return;
    }
    els.drawBtn.disabled = false;
    els.drawBtn.textContent = state.pendingRequestId ? t(loc, "retryBtn") : t(loc, "openBoxBtn");
    els.drawSubHint.textContent = t(loc, "chancesHintFmt", { rem });
  }

  async function refreshAll() {
    try {
      const query = encodeURIComponent(state.userId);
      const [actRes, usrRes] = await Promise.all([
        fetch(playUrl("activity", "/api/activity")),
        fetch(playUrl("user_state?user=" + query, "/api/user_state?user_id=" + query)),
      ]);
      if (!actRes.ok || !usrRes.ok) throw new Error("Activity unavailable");
      state.activity = await actRes.json();
      state.userState = await usrRes.json();
      renderActivityAndState();
    } catch {
      if (!playScope) return;
      state.activity = null;
      state.userState = null;
      els.activityClosedBanner.style.display = "block";
      els.activityClosedBanner.textContent = isPreview
        ? "试玩页暂不可用，预览可能已过期。请从运营台重新打开。"
        : "This event is currently unavailable.";
      els.drawBtn.disabled = true;
      els.shareBonusBtn.disabled = true;
    }
  }

  // Quiz button bindings
  document.querySelectorAll(".quiz-options").forEach((group) => {
    const qKey = group.getAttribute("data-q");
    group.querySelectorAll(".opt-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        group.querySelectorAll(".opt-btn").forEach((b) => b.classList.remove("selected"));
        btn.classList.add("selected");
        state.quiz[qKey] = btn.getAttribute("data-val");
      });
    });
  });

  document.getElementById("revealStyleBtn").addEventListener("click", async () => {
    if (playScope && !state.activity) return;
    const res = await fetch("/api/gameplay/match", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(state.quiz),
    });
    const data = await res.json();
    const loc = state.activity ? getLocaleCopy(state.activity.config).loc : "en";
    const zh = isZhLocale(loc);

    els.personaTitle.textContent = zh ? `${data.persona.title_zh} (${data.persona.title_en})` : data.persona.title_en;
    els.personaDesc.textContent = zh ? data.persona.summary : (data.persona.summary_en || data.persona.summary);
    els.catalogPicks.innerHTML = data.recommendations.map((item) => {
      const itemName = zh ? item.name_zh : (item.name_en || item.name_zh);
      const itemColor = zh ? item.color : (COLOR_EN[item.color] || item.color);
      const itemCat = zh ? item.category : (CATEGORY_EN[item.category] || item.category);
      return `
        <div class="product-item">
          <div class="product-swatch">${escapeHtml(itemColor)}</div>
          <div style="flex:1; min-width:0;">
            <div style="font-weight:700; font-size:13px;">${escapeHtml(itemName)} <span class="muted">(${escapeHtml(item.item_id)})</span></div>
            <div class="muted">${escapeHtml(itemCat)} · ★ ${item.rating} · <strong>USD ${item.price_usd.toFixed(2)}</strong> <span style="text-decoration:line-through;">USD ${item.orig_price_usd.toFixed(2)}</span></div>
          </div>
        </div>
      `;
    }).join("");

    els.quizSection.style.display = "none";
    els.resultStageCard.style.display = "block";
    els.resultStageCard.scrollIntoView({ behavior: "smooth", block: "start" });
  });

  document.getElementById("retakeQuizBtn").addEventListener("click", () => {
    els.resultStageCard.style.display = "none";
    els.quizSection.style.display = "block";
  });

  async function executeDraw() {
    if (state.isDrawing) return;
    if (!state.activity || state.userState?.activity_status !== "open") return;
    if (!state.pendingRequestId && state.userState && state.userState.remaining_chances <= 0) return;

    const { loc } = getLocaleCopy(state.activity.config);
    state.isDrawing = true;
    const reqId = state.pendingRequestId || makeReqId();
    state.pendingRequestId = reqId;
    updateDrawButtonState();

    const simulateDrop = els.simulateNetErrChk.checked;
    try {
      const res = await fetch(playUrl("draw", "/api/draw"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ user_id: state.userId, request_id: reqId }),
      });

      if (simulateDrop) {
        els.simulateNetErrChk.checked = false;
        throw new Error("Simulated network timeout");
      }

      const data = await res.json();
      if (res.status === 403) {
        state.pendingRequestId = null;
        els.drawOutcomeBox.style.display = "block";
        els.drawOutcomeBox.innerHTML = `<div class="alert alert-warn"><strong>${escapeHtml(t(loc, "activityClosedErr"))}</strong> ${escapeHtml(data.message || t(loc, "outsideWindowErr"))}</div>`;
        await refreshAll();
        return;
      }
      if (res.status === 429) {
        state.pendingRequestId = null;
        els.drawOutcomeBox.style.display = "block";
        els.drawOutcomeBox.innerHTML = `<div class="alert alert-warn"><strong>${escapeHtml(t(loc, "noChancesErrTitle"))}</strong> ${escapeHtml(t(loc, "noChancesErrDesc"))}</div>`;
        await refreshAll();
        return;
      }
      if (!res.ok) {
        throw new Error(data.message || `Error (${res.status})`);
      }

      state.pendingRequestId = null;
      await refreshAll();

      const cfg = state.activity.config;
      const activeLoc = getLocaleCopy(cfg).loc;
      els.drawOutcomeBox.style.display = "block";

      if (data.prize_id) {
        const tier = (cfg.tiers || []).find((item) => item.prize_id === data.prize_id) || { prize_id: data.prize_id, reward: {} };
        const disp = getTierDisplay(tier, activeLoc);
        els.mysteryBoxText.textContent = t(activeLoc, "winBoxTitle");
        els.drawOutcomeBox.innerHTML = `
          <div class="alert alert-ok">
            <div style="font-size:15px; font-weight:800; margin-bottom:4px;">${escapeHtml(t(activeLoc, "winHeadingFmt", { name: disp.name }))}</div>
            <div><strong>${escapeHtml(t(activeLoc, "howToUseLabel"))}</strong> ${escapeHtml(disp.howToUse)}</div>
            <div class="muted" style="margin-top:6px;">${escapeHtml(t(activeLoc, "remainingUpdatedFmt", { rem: data.remaining_chances }))}</div>
          </div>
        `;
      } else {
        const npI18n = (cfg.no_prize && cfg.no_prize.i18n) || {};
        const npText = (npI18n[activeLoc] && npI18n[activeLoc].text) || (Object.values(npI18n)[0]?.text) || t(activeLoc, "noWinFallback");
        els.mysteryBoxText.textContent = t(activeLoc, "noWinBoxTitle");
        els.drawOutcomeBox.innerHTML = `
          <div class="alert alert-warn">
            <div style="font-weight:700; margin-bottom:4px;">${escapeHtml(t(activeLoc, "noWinHeading"))}</div>
            <div>${escapeHtml(npText)}</div>
            <div class="muted" style="margin-top:6px;">${escapeHtml(t(activeLoc, "noWinSubFmt", { rem: data.remaining_chances }))}</div>
          </div>
        `;
      }
    } catch (err) {
      // CX-E09: Never fake a win on error; reconcile real state via /api/user_state and allow safe idempotent retry
      els.drawOutcomeBox.style.display = "block";
      els.drawOutcomeBox.innerHTML = `
        <div class="alert alert-err">
          <strong>${escapeHtml(t(loc, "netErrTitle", { msg: err.message }))}</strong>
          <div style="margin-top:4px;">${escapeHtml(t(loc, "netErrDesc"))}</div>
          <div style="margin-top:8px; display:flex; gap:8px;">
            <button type="button" class="btn btn-outline btn-sm" id="reconcileNowBtn">${escapeHtml(t(loc, "syncBtn"))}</button>
          </div>
        </div>
      `;
      await refreshAll().catch(() => {});
      const recBtn = document.getElementById("reconcileNowBtn");
      if (recBtn) {
        recBtn.addEventListener("click", async () => {
          await refreshAll();
          const last = state.userState?.history?.find((h) => h.request_id === reqId);
          if (last) {
            state.pendingRequestId = null;
            els.drawOutcomeBox.innerHTML = `
              <div class="alert alert-ok">
                ${escapeHtml(t(loc, "reconciledFmt", {
                  outcome: last.prize_id || t(loc, "noPrizeLabel"),
                  rem: state.userState.remaining_chances,
                }))}
              </div>
            `;
            updateDrawButtonState();
          }
        });
      }
    } finally {
      state.isDrawing = false;
      updateDrawButtonState();
    }
  }

  els.drawBtn.addEventListener("click", executeDraw);
  els.mysteryBoxEl.addEventListener("click", executeDraw);

  els.shareBonusBtn.addEventListener("click", async () => {
    const loc = state.activity ? getLocaleCopy(state.activity.config).loc : "en";
    if (!state.activity || (playScope && state.userState?.activity_status !== "open")) return;
    const res = await fetch(playUrl("share_bonus", "/api/gameplay/share_bonus"), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_id: state.userId }),
    });
    const data = await res.json();
    if (isPreview && !res.ok) {
      await refreshAll();
      return;
    }
    if (data.granted) {
      els.shareFeedback.textContent = t(loc, "shareGrantedFmt", { rem: data.remaining_chances });
      await refreshAll();
    } else {
      els.shareFeedback.textContent = data.reason || t(loc, "shareNoneFallback");
    }
  });

  document.getElementById("refreshLiveBtn").addEventListener("click", refreshAll);
  document.getElementById("openRulesModalBtn").addEventListener("click", () => els.rulesModal.classList.add("open"));
  document.getElementById("closeRulesModalBtn").addEventListener("click", () => els.rulesModal.classList.remove("open"));
  document.getElementById("switchUserBtn").addEventListener("click", () => {
    els.customUserIdInput.value = state.userId;
    els.userModal.classList.add("open");
  });
  document.getElementById("cancelUserBtn").addEventListener("click", () => els.userModal.classList.remove("open"));
  document.getElementById("saveUserBtn").addEventListener("click", async () => {
    const next = els.customUserIdInput.value.trim();
    if (next) {
      state.userId = next;
      state.pendingRequestId = null;
      playerStorage.setItem(playerKey, next);
      els.drawOutcomeBox.style.display = "none";
      els.drawOutcomeBox.innerHTML = "";
      els.userModal.classList.remove("open");
      await refreshAll();
    }
  });

  refreshAll();
})();
