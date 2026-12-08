"""DeepSeek-powered one-sentence configuration engine with deterministic site/time guardrails."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from core.ops_store import compute_config_diff
from core.site_kb import CAMPAIGN_2026_DATES, SiteInfo, SiteKnowledgeBase
from core.validator import validate_activity_config

SYSTEM_PROMPT_TEMPLATE = """你是跨境电商大促互动活动配置专家，负责把运营的“一句话需求”转换成严格符合 O4 协议的 JSON 输出。

## 必须遵守的标准与字段协议
1. 站点信息表（sites.csv）：
{sites_table}

2. 2026 年常见商业节点参考日期（需求写了明确日期时以需求为准，未写日期时参考下表并记录在 assumptions）：
- 双 11: 2026-11-11
- 黑五: 2026-11-27 ~ 2026-11-30
- 网一: 2026-11-30
- 双 12: 2026-12-12
- 年末大促: 2026-11-20 ~ 2026-12-05
- 新年倒计时: 2026-12-26 ~ 2026-12-31
- 年中清仓: 2026-06-15 ~ 2026-06-21
- 周年庆: 2026-12-01 ~ 2026-12-07
- 会员日: 2026-12-08 ~ 2026-12-10
- 返校季: 2026-08-10 ~ 2026-08-20

3. 核心字段规范：
- gameplay 优先使用 8 个标准值之一：wheel | scratch | checkin | group_buy | quiz | mystery_box | calendar | assist。组合玩法写用户拿结果前的主要动作（如“签到后抽奖”写 checkin，“拼团开奖”写 group_buy，“风格测试盲盒”与“导购测试后抽奖”写 quiz，“好友助力后抽奖”写 assist）。用户直接开盲盒且无需先做其他互动时写 mystery_box。
- region 必须是 sites.csv 的标准 region 代码（一个活动只对应一个站点；若需求同时点名多个站点，必须拦截并返回 clarification_required，询问运营是否拆分为多个站点活动）。
- locales 为 BCP 47 标签数组（如 ["ar", "en"]），default_locale 必须在 locales 中。
- time_window 包含 start、end（带时区偏移的 RFC 3339 字符串，如 2026-11-20T00:00:00+03:00）和 timezone（IANA 时区名）。未写年份一律用 2026 年；“到 X 月 Y 日”的 end 写为 YYYY-MM-DDT23:59:59±HH:MM。
- limits 包含 per_user_draws（>=1 整数，只含基础次数，不含额外次数）、per_user_wins（>=0 整数或 null 表示不限）、reset_period（"none" 或 "daily"；只写“每人 N 次”未写“每天”时写 "none"）。
- gameplay_rules 按需填写标准键：group_size, leader_bonus_draws, share_bonus_draws, checkin_days_required, invite_required（用不到就不写）。
- tiers[] 按从高到低排列，不能包含“未中奖”。每档必须有：
  - prize_id（唯一英文标识，如 T1_COUPON_50）
  - probability（0~1 小数，所有档位之和 <= 1.0）
  - stock_total（>= 0 整数）
  - reward: {{"type": "coupon|free_shipping|points|gift|product", "value": number, "currency": "仅coupon和product必填站点币种，其他类型不要写currency", "min_spend": 可选数字}}
  - i18n: 按 locales 给出各语言奖品名 name 和使用说明 how_to_use
- no_prize.i18n.<locale>.text：温和有情绪价值的未中奖安慰文案（绝不能出现“必中/100%中奖”等虚假许诺）。
- copy.<locale>：包含 title, subtitle, cta, rules。
- theme：包含 style, primary, secondary, background, text, rtl（含阿拉伯语 ar 时为 true）, motifs, font_hint。颜色使用 #RRGGBB。需求提到色调或风格时，主色和配色要体现这项要求。
- assumptions：数组中每项 {{"path": "...", "value": "...", "reason": "..."}}，只记录需求里**没有明确说明**、由系统自动补全的必填参数（如 time_window、limits.reset_period、limits.per_user_wins、tiers[*].probability、tiers[*].stock_total、default_locale 等）。**需求中已经明确写出的字段不要写进 assumptions！**

## 输出 JSON 格式要求（只输出合法 JSON 对象，不要 markdown 代码块）
必须包含顶级字段：
- "status": "generated" | "modified" | "reused" | "blocked" | "clarification_required"
- 若为 generated / modified / reused：
  - "config": 完整活动配置对象
- 若为 blocked 或 clarification_required（如概率之和 > 1、同时包含多个站点、关键时间或去年规则缺失等）：
  - "config": null
  - "issues": [{{"path": "相关字段路径", "type": "invalid" 或 "ambiguous", "message": "给运营看的清晰原因"}}]
  - "questions": ["需要向运营追问或确认的具体问题"]（clarification_required 时至少 1 条）
"""


# ------------------------------------------------------------------ 输出整备层
# 模型只负责理解需求与文案；概率、库存、补全声明由下面的确定性规则整备。
PROB_TEMPLATES = {
    "wheel": {1: [0.05], 2: [0.02, 0.20], 3: [0.01, 0.05, 0.20], 4: [0.01, 0.05, 0.20, 0.30]},
    "scratch": {1: [0.03], 2: [0.01, 0.10], 3: [0.01, 0.05, 0.20]},
    "checkin": {1: [0.02], 2: [0.01, 0.30]},
    "group_buy": {1: [0.30]},
    "quiz": {1: [0.05], 2: [0.05, 0.40]},
    "mystery_box": {1: [0.02], 2: [0.01, 0.10], 3: [0.01, 0.05, 0.25]},
    "assist": {1: [0.20]},
    "calendar": {1: [0.05], 2: [0.02, 0.20], 3: [0.01, 0.05, 0.20]},
}
STOCK_TEMPLATE = [20, 150, 800, 3000]
LANG_WORDS = "阿拉伯语|英语|日语|葡萄牙语|西班牙语|法语|德语"
LANG_TAGS = {"阿拉伯语": "ar", "英语": "en", "日语": "ja", "葡萄牙语": "pt",
             "西班牙语": "es", "法语": "fr", "德语": "de"}
CITY_WORDS = "纽约|圣保罗|悉尼|都柏林|东京|伦敦|新加坡|墨西哥城|利雅得"
REQUEST_NUMBER = r"(?P<value>[+\-−负]?\s*[0-9]{1,12}(?:\.[0-9]+)?)"
REQUEST_STOCK_AMOUNT = rf"库存(?:数量)?\s*(?:为|是|设为|设置成|共|[:：])?\s*{REQUEST_NUMBER}\s*[份张个件]"
REQUEST_DRAWS_AMOUNT = rf"每人\s*(?:整场|每天)?\s*(?:最多|限|只能)?\s*(?:可以|可)?\s*(?:参与次数|抽奖次数|抽取次数|参与|抽奖|抽取|抽|次数|玩)?\s*(?:为|是|设为|[:：])?\s*{REQUEST_NUMBER}\s*次"
REQUEST_WINS_AMOUNT = rf"每人\s*(?:整场|每天)?\s*(?:最多中|最多中奖|中奖上限为?)\s*{REQUEST_NUMBER}\s*次"
REQUEST_REWARD_AMOUNT = rf"(?:奖品|奖券|奖项|优惠券|头奖|奖券的)?\s*(?:金额|面额|到手价)\s*(?:为|是|设为|[:：])?\s*{REQUEST_NUMBER}"
HEAD_STOCK_RE = re.compile(rf"(?:头奖|一等奖|第\s*1\s*档)(?:的)?\s*{REQUEST_STOCK_AMOUNT}")
EXPLICIT_LIMITS = (
    (re.compile(REQUEST_STOCK_AMOUNT), "tiers[*].stock_total", "库存", 0, True),
    (re.compile(REQUEST_DRAWS_AMOUNT), "limits.per_user_draws", "每人参与次数", 1, True),
    (re.compile(REQUEST_WINS_AMOUNT), "limits.per_user_wins", "每人中奖次数", 0, True),
    (re.compile(REQUEST_REWARD_AMOUNT), "tiers[*].reward.value", "奖品面额或金额", 0, False),
)
PRIZE_ODDS_RE = re.compile(
    r"(?:(?:特等奖|头奖|[一二三四五六七八九十]等奖|第[一二三四五六七八九十0-9]+档)"
    r"(?:的?中奖(?:率|概率))?|中奖(?:率|概率))\s*(?:设为|改为|为|是|:)?\s*([+-]?\d+(?:\.\d+)?)\s*%"
)
PERCENT_ODDS = r"[+-]?\d+(?:\.\d+)?\s*%"
PRIZE_ODDS_LIST_RE = re.compile(
    rf"(?:各档|[一二三四五六七八九十0-9]+档)?(?:中奖(?:率|概率)|概率)"
    rf"\s*(?:分别)?\s*(?:设置为|调整为|设为|改为|改成|为|是|:)?\s*"
    rf"(?P<odds>{PERCENT_ODDS}(?:\s*[、,/+]\s*{PERCENT_ODDS})+)"
)
GROUP_SIZE_RE = re.compile(r"(?P<size>[0-9]+|[一二两三四五六七八九十])\s*(?:个\s*)?人\s*(?:拼团|成团)")
GAMEPLAY_KEYWORDS = {
    gameplay: re.compile(pattern, re.IGNORECASE)
    for gameplay, pattern in json.loads(
        (Path(__file__).resolve().parents[1] / "data" / "gameplay_keywords.json").read_text(encoding="utf-8")
    ).items()
}
QUIZ_REQUEST_RE = GAMEPLAY_KEYWORDS.pop("quiz_shorthand")


def requested_gameplay(text):
    text = unicodedata.normalize("NFKC", text.strip())
    matches = [(match.start(), gameplay) for gameplay, pattern in GAMEPLAY_KEYWORDS.items()
               if (match := pattern.search(text))]
    if matches:
        return min(matches, key=lambda match: match[0])[1]
    return "quiz" if QUIZ_REQUEST_RE.search(text) else None
GROUP_SIZE_WORDS = {**{word: number for number, word in enumerate("一二三四五六七八九十", 1)}, "两": 2}
THEME_TONE_RE = re.compile(r"(?:主色调|色调|配色|视觉主题|视觉风格)\s*(?:偏|更|要)?\s*(热烈|清新|清爽)")
THEME_COLOR_FIELDS = {"主题色": "primary", "主色调": "primary", "主色": "primary", "辅色": "secondary",
                      "背景色": "background", "文字色": "text"}
NAMED_THEME_COLORS = {"红色": "#B72D23", "橙色": "#AC471B", "黄色": "#F4BD51", "绿色": "#176B58",
                      "蓝色": "#234B88", "紫色": "#643C90", "粉色": "#CB5579", "白色": "#FFFFFF",
                      "黑色": "#111827", "灰色": "#667085", "金色": "#BC8B29"}
THEME_COLOR_RE = re.compile(
    rf"(?P<field>{'|'.join(THEME_COLOR_FIELDS)})\s*(?:采用|设为|使用|用|为|是)?\s*[:：]?\s*"
    rf"(?P<color>#[0-9a-f]{{6}}(?![0-9a-f])|#[0-9a-f]{{3}}(?![0-9a-f])|{'|'.join(NAMED_THEME_COLORS)})",
    re.IGNORECASE,
)
SCHEDULE_DATE_RE = re.compile(
    r"(?<![0-9])(?:(?P<year>[0-9]{4})\s*[-/年]\s*)?(?P<month>[0-9]{1,2})\s*[-/月]\s*"
    r"(?P<day>[0-9]{1,2})(?![0-9])(?:\s*[日号])?"
    r"(?:\s*(?:T|(?P<period>上午|下午|晚上|早上))?\s*(?P<clock>零点|[0-9]{1,2}(?:[:：][0-9]{2}(?:[:：][0-9]{2})?|点(?:[0-9]{1,2}分?)?)))?"
)
SCHEDULE_LINK_RE = re.compile(r"\s*(?:开始|起)?\s*[,，]?\s*(?:直?到|至|[-~～—–])\s*(?:结束于)?\s*")
SCHEDULE_LABEL_LINK_RE = re.compile(r"\s*[,，]\s*(?:活动)?(?:结束|截止)(?:时间)?\s*(?:为|是|[:：])?\s*")
REWARD_MENTION_RE = re.compile(r"优惠券|折扣券|满减券|免邮|包邮|积分|点数|实物|礼品|[0-9]+\s*[^，。；、]{0,12}券")
FALLBACK_PALETTES = {
    "default": {"style": "modern-festive", "primary": "#111827", "secondary": "#D97706", "background": "#FAF7F2", "text": "#111827"},
    "热烈": {"style": "热烈庆典", "primary": "#B72D23", "secondary": "#F4A523", "background": "#FFF3E6", "text": "#361811"},
    "清新": {"style": "清新自然", "primary": "#176B58", "secondary": "#91CBB3", "background": "#EFF9F3", "text": "#18372E"},
}


class GeneratedConfigError(RuntimeError):
    def __init__(self, task_id, errors):
        self.errors = errors
        super().__init__(f"{task_id} 生成配置未通过校验：" + "；".join(error["message"] for error in errors))


def generation_rejection(path: str, message: str, question: str = "") -> Dict[str, Any]:
    return {"status": "clarification_required" if question else "blocked", "config": None,
            "issues": [{"path": path, "type": "ambiguous" if question else "invalid", "message": message}],
            "questions": [question] if question else []}


def probability_request_rejection(input_text: str) -> Optional[Dict[str, Any]]:
    text = unicodedata.normalize("NFKC", input_text)
    groups = [re.findall(PERCENT_ODDS, match["odds"]) for match in PRIZE_ODDS_LIST_RE.finditer(text)]
    groups.append(PRIZE_ODDS_RE.findall(PRIZE_ODDS_LIST_RE.sub(" ", text)))
    for group in groups:
        values = [float(value.rstrip("%")) for value in group]
        total = sum(values)
        if total > 100.0 + 1e-6:
            return generation_rejection("tiers[*].probability", f"各档中奖概率合计 {total:.12g}%，超过 100%。请调整各档概率，使合计不超过 100%。")
        if any(value < 0 for value in values):
            return generation_rejection("tiers[*].probability", "每档中奖概率必须在 0% 至 100% 之间。")
    return None


def _requested_number(match: re.Match) -> str:
    return "".join(match["value"].replace("−", "-").replace("负", "-").split())


def _schedule_datetime(date: re.Match, year: int, end: bool) -> datetime:
    clock = date["clock"]
    if clock is None:
        hour, minute, second = (23, 59, 59) if end else (0, 0, 0)
    elif clock == "零点":
        hour, minute, second = 0, 0, 0
    else:
        hour, minute, second = (list(map(int, re.findall(r"[0-9]+", clock))) + [0, 0])[:3]
        if date["period"] in ("下午", "晚上") and hour < 12:
            hour += 12
    return datetime(year, int(date["month"]), int(date["day"]), hour, minute, second)


def _explicit_schedule(text: str) -> Tuple[Optional[Tuple[datetime, datetime]], Optional[Dict[str, Any]]]:
    dates = list(SCHEDULE_DATE_RE.finditer(text))
    for start, end in zip(dates, dates[1:]):
        link = text[start.end():end.start()]
        follows_labels = (SCHEDULE_LABEL_LINK_RE.fullmatch(link) and
                          re.search(r"(?:开始|起始)(?:时间)?\s*(?:为|是|[:：])?\s*$", text[:start.start()]))
        follows_actions = (re.fullmatch(r"\s*(?:开始|起)\s*[,，]\s*", link) and
                           re.match(r"\s*(?:结束|截止|为止)", text[end.end():]))
        if not (SCHEDULE_LINK_RE.fullmatch(link) or follows_labels or follows_actions):
            continue
        # Require a calendar marker to avoid treating numeric ranges as dates.
        if not (start["year"] or end["year"] or "月" in (start[0] + end[0])):
            continue
        local_year = int(start["year"] or end["year"] or 2026)
        try:
            start_at = _schedule_datetime(start, int(start["year"] or local_year), end=False)
            end_at = _schedule_datetime(end, int(end["year"] or local_year), end=True)
        except ValueError:
            return None, generation_rejection("time_window", "活动排期有无效的日期或时刻，请检查后重试。")
        if start_at >= end_at:
            if start_at.month > end_at.month and not (start["year"] and end["year"]):
                return None, generation_rejection("time_window", "活动排期可能跨年。", "请写明开始和结束日期分别是哪一年。")
            return None, generation_rejection("time_window",
                f"开始时间 {start_at:%Y-%m-%d %H:%M} 必须早于结束时间 {end_at:%Y-%m-%d %H:%M}，请修正排期。")
        return (start_at, end_at), None
    return None, None


def _facts(text: str) -> Dict[str, Any]:
    """判断需求原文明确给出了哪些字段，用于决定是否允许写进 assumptions。"""
    return {
        "draws": bool(re.search(r"每人[^，。；]*?\d+\s*[次个]", text)),
        "wins": bool(re.search(r"最多中\s*\d+\s*次|不限中奖", text)),
        "reset": ("每天" in text) or ("整场" in text),
        "prob": bool(re.search(r"\d+(?:\.\d+)?\s*%", text)),
        "langs": len(re.findall(LANG_WORDS, text)),
        "tz": bool(re.search(CITY_WORDS + r"|\b(?:[A-Za-z_]+/)+[A-Za-z_]+\b", text)),
        "stocks": re.findall(r"(\d+)\s*[张份]", text),
    }


def _prob_series(gameplay: Any, n: int) -> List[float]:
    template = PROB_TEMPLATES.get(str(gameplay)) or {}
    if n in template:
        return template[n]
    if n == 1:
        return [0.05]
    return [round(0.05 + 0.10 * i, 2) for i in range(n)]


def _prize_id(index: int, reward: Dict[str, Any]) -> str:
    """prize_id 统一按档位与权益生成，换站点/币种时不会留下旧币种后缀。"""
    rtype = str(reward.get("type") or "prize")
    value = reward.get("value")
    if rtype == "free_shipping":
        tag = "FREESHIP"
    elif rtype == "gift":
        tag = "GIFT"
    elif isinstance(value, (int, float)):
        tag = f"{rtype.upper()}_{_v(value).replace('.', '_')}"
    else:
        tag = rtype.upper()
    return f"T{index + 1}_{tag}"


def _apply_policy(out: Dict[str, Any], source_prompt: str) -> None:
    """需求没给概率/库存时按玩法模板补全，保留未中奖空间。"""
    tiers = out.get("tiers") or []
    if not tiers:
        return
    facts = _facts(source_prompt)
    if not facts["prob"]:
        for tier, prob in zip(tiers, _prob_series(out.get("gameplay"), len(tiers))):
            tier["probability"] = prob
    if len(facts["stocks"]) != len(tiers):
        for idx, tier in enumerate(tiers):
            tier["stock_total"] = STOCK_TEMPLATE[idx] if idx < len(STOCK_TEMPLATE) else 500


def _v(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return ("%g" % value)
    if value is None:
        return "null"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return str(value)


def _resolve_path(path: str, cfg: Dict[str, Any]) -> Any:
    if path.startswith("tiers[*]"):
        tiers = cfg.get("tiers") or []
        return " / ".join(_v(_resolve_path(path.replace("[*]", f"[{idx}]", 1), cfg)) for idx in range(len(tiers))) or None
    cur: Any = cfg
    for part in path.split("."):
        name, _, rest = part.partition("[")
        if name:
            if not isinstance(cur, dict) or name not in cur:
                return None
            cur = cur[name]
        if rest:
            if not re.fullmatch(r"[0-9]+\]", rest):
                return None
            idx = int(rest.rstrip("]"))
            if not isinstance(cur, list) or idx >= len(cur):
                return None
            cur = cur[idx]
    return cur


def build_assumptions(
    cfg: Dict[str, Any],
    source_prompt: str,
    base_assumptions: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, str]]:
    """重建 assumptions：只声明需求没给的值，value 一律字符串且与配置一致。"""
    if base_assumptions is not None:
        kept: List[Dict[str, str]] = []
        for item in base_assumptions:
            if not isinstance(item, dict):
                continue
            path = str(item.get("path") or "").strip()
            if not path:
                continue
            resolved = _resolve_path(path, cfg)
            if resolved is None and path != "limits.per_user_wins":
                continue
            kept.append({
                "path": path,
                "value": _v(resolved),
                "reason": str(item.get("reason") or "沿用基准配置的补全声明"),
            })
        return kept

    source_prompt = unicodedata.normalize("NFKC", source_prompt)
    facts = _facts(source_prompt)
    limits = cfg.get("limits") or {}
    tw = cfg.get("time_window") or {}
    tiers = cfg.get("tiers") or []
    items: List[Dict[str, str]] = []
    dates = list(SCHEDULE_DATE_RE.finditer(source_prompt))
    schedule = dict(zip(("start", "end"), dates[:2]))
    if len(dates) == 1 and re.search(r"(?:结束|截止|截至|到|至)(?:时间)?\s*(?:为|在|是|[:：])?\s*$", source_prompt[:dates[0].start()]):
        schedule = {"end": dates[0]}
    for field, label in (("start", "开始"), ("end", "结束")):
        date_spec = schedule.get(field)
        if not tw.get(field) or (date_spec and date_spec["year"] and date_spec["clock"]):
            continue
        if not date_spec:
            reason = f"需求未给{label}日期，按活动节点或默认排期补全"
        elif not date_spec["clock"]:
            reason = f"需求未给{label}时刻，按站点当地时间补全"
        else:
            reason = f"需求未给{label}年份，按配置采用的活动年份补全"
        items.append({"path": f"time_window.{field}", "value": _v(tw[field]), "reason": reason})
    if tw.get("timezone") and not facts["tz"]:
        items.append({"path": "time_window.timezone", "value": _v(tw["timezone"]),
                      "reason": "需求未指定时区，按站点默认时区补全"})
    if not facts["draws"]:
        items.append({"path": "limits.per_user_draws", "value": _v(limits.get("per_user_draws")),
                      "reason": "需求未给参与次数，采用活动默认次数"})
    if not facts["wins"]:
        items.append({"path": "limits.per_user_wins", "value": _v(limits.get("per_user_wins")),
                      "reason": "需求未给中奖上限，采用活动默认中奖限制"})
    if not facts["reset"]:
        items.append({"path": "limits.reset_period", "value": _v(limits.get("reset_period")),
                      "reason": "需求未说明次数是否按天重置，按整场累计补全"})
    if facts["langs"] > 1:
        items.append({"path": "default_locale", "value": _v(cfg.get("default_locale")),
                      "reason": "需求列出多种语言但未指定默认语言，按站点主语言补全"})
    if not facts["prob"] and tiers:
        items.append({"path": "tiers[*].probability", "value": _resolve_path("tiers[*].probability", cfg),
                      "reason": "需求未给中奖概率，按头部稀缺的档位模板补全，其余为未中奖"})
    if len(facts["stocks"]) != len(tiers) and tiers:
        items.append({"path": "tiers[*].stock_total", "value": _resolve_path("tiers[*].stock_total", cfg),
                      "reason": "需求未给完整库存，采用各奖档默认库存"})
    if not REWARD_MENTION_RE.search(source_prompt):
        for index, tier in enumerate(tiers):
            if tier.get("reward"):
                items.append({"path": f"tiers[{index}].reward", "value": _v(tier["reward"]),
                              "reason": "需求未指定奖励，采用活动默认奖品"})
    return items


def _keep_omitted_config_fields(base: Any, proposal: Any) -> Any:
    """Keep existing values when a modification omits them, preserving explicit replacements."""
    if isinstance(base, dict) and isinstance(proposal, dict):
        return {**base, **{key: _keep_omitted_config_fields(base.get(key), value) for key, value in proposal.items()}}
    if isinstance(base, list) and isinstance(proposal, list) and len(base) == len(proposal):
        return [
            _keep_omitted_config_fields(before, after)
            if isinstance(before, dict) and isinstance(after, dict) and before.get("prize_id") == after.get("prize_id", before.get("prize_id"))
            else after
            for before, after in zip(base, proposal)
        ]
    return proposal


def _extract_json_from_text(text: str) -> Dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def _fix_iso_offset(iso_str: Any, tz_name: str, is_end: bool = False) -> str:
    """Normalize an ISO timestamp to have the true IANA offset for tz_name."""
    if not isinstance(iso_str, str) or not iso_str.strip():
        date_str = "2026-12-05" if is_end else "2026-11-20"
        time_str = "23:59:59" if is_end else "00:00:00"
        dt_naive = datetime.fromisoformat(f"{date_str}T{time_str}")
        return dt_naive.replace(tzinfo=ZoneInfo(tz_name)).isoformat()
    raw = iso_str.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(raw)
    except ValueError:
        # Handle YYYY-MM-DD
        m = re.match(r"^(\d{4}-\d{2}-\d{2})$", raw)
        if m:
            t = "23:59:59" if is_end else "00:00:00"
            dt = datetime.fromisoformat(f"{m.group(1)}T{t}")
        else:
            return raw
    zone = ZoneInfo(tz_name)
    # Preserve the wall-clock local time chosen by the model and apply true zone offset
    naive = dt.replace(tzinfo=None)
    return naive.replace(tzinfo=zone).isoformat()


def postprocess_config(
    cfg: Dict[str, Any],
    kb: SiteKnowledgeBase,
    source_prompt: str = "",
    base_assumptions: Optional[List[Dict[str, Any]]] = None,
    apply_policy: bool = True,
) -> Dict[str, Any]:
    """Deterministically enforce sites.csv mappings, IANA offsets, currency rules, and locale consistency."""
    out = copy.deepcopy(cfg)
    if source_prompt and not out.get("source_prompt"):
        out["source_prompt"] = source_prompt

    # Normalize region via sites.csv
    raw_region = str(out.get("region") or "").strip()
    site = kb.get_site(raw_region)
    if site:
        out["region"] = site.region

    # Normalize locales & default_locale
    locales = out.get("locales")
    if not isinstance(locales, list) or not locales:
        locales = list(site.locales) if site else ["en"]
    locales = [str(x).strip() for x in locales if str(x).strip()]
    out["locales"] = list(dict.fromkeys(locales))
    stated_langs = sorted((source_prompt.index(w), LANG_TAGS[w]) for w in LANG_TAGS if w in source_prompt)
    if stated_langs:
        out["locales"] = [tag for _, tag in stated_langs]

    default_loc = str(out.get("default_locale") or "").strip()
    if default_loc not in out["locales"]:
        if site and site.main_locale in out["locales"]:
            out["default_locale"] = site.main_locale
        else:
            out["default_locale"] = out["locales"][0]

    # Normalize time_window with true ZoneInfo offset
    tw = out.get("time_window") if isinstance(out.get("time_window"), dict) else {}
    tz_name = str(tw.get("timezone") or (site.default_timezone if site else "UTC")).strip()
    try:
        ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        tz_name = site.default_timezone if site else "UTC"
    tw["timezone"] = tz_name
    if apply_policy:
        bounds, _ = _explicit_schedule(unicodedata.normalize("NFKC", source_prompt))
        if bounds:
            tw["start"], tw["end"] = (bound.isoformat() for bound in bounds)
    tw["start"] = _fix_iso_offset(tw.get("start"), tz_name, is_end=False)
    tw["end"] = _fix_iso_offset(tw.get("end"), tz_name, is_end=True)
    out["time_window"] = tw

    # Normalize limits
    lim = out.get("limits") if isinstance(out.get("limits"), dict) else {}
    if "per_user_wins" not in lim:
        lim["per_user_wins"] = None
    if lim.get("reset_period") not in ("none", "daily"):
        lim["reset_period"] = "none"
    out["limits"] = lim

    # Normalize tiers & currency
    tiers = out.get("tiers") if isinstance(out.get("tiers"), list) else []
    for idx, t in enumerate(tiers):
        if not isinstance(t, dict):
            continue
        if not t.get("prize_id"):
            t["prize_id"] = f"T{idx + 1}_PRIZE"
        rw = t.get("reward") if isinstance(t.get("reward"), dict) else {}
        rtype = rw.get("type", "coupon")
        if rtype in ("coupon", "product"):
            if site:
                rw["currency"] = site.currency
        else:
            rw.pop("currency", None)
        if rtype in ("free_shipping", "gift"):
            rw["value"] = 1
        t["reward"] = rw
        t["prize_id"] = _prize_id(idx, rw)
        # Trim unexpected locale keys in i18n
        if isinstance(t.get("i18n"), dict):
            t["i18n"] = {k: v for k, v in t["i18n"].items() if k in out["locales"]}
    out["tiers"] = tiers

    if isinstance(out.get("copy"), dict):
        out["copy"] = {k: v for k, v in out["copy"].items() if k in out["locales"]}
    if isinstance(out.get("no_prize"), dict) and isinstance(out["no_prize"].get("i18n"), dict):
        out["no_prize"]["i18n"] = {k: v for k, v in out["no_prize"]["i18n"].items() if k in out["locales"]}

    if apply_policy:
        _apply_policy(out, source_prompt)
        normalized_request = unicodedata.normalize("NFKC", source_prompt)
        if tiers and isinstance(tiers[0], dict) and (stock := HEAD_STOCK_RE.search(normalized_request)):
            tiers[0]["stock_total"] = int(_requested_number(stock))
        if draws := re.search(REQUEST_DRAWS_AMOUNT, normalized_request):
            out["limits"]["per_user_draws"] = int(_requested_number(draws))
            if "per_user_draws" in out:
                out["per_user_draws"] = out["limits"]["per_user_draws"]
        specified_colors = {
            THEME_COLOR_FIELDS[match["field"]]: NAMED_THEME_COLORS.get(match["color"], match["color"].upper())
            for match in THEME_COLOR_RE.finditer(normalized_request)
        }
        if specified_colors:
            theme = out["theme"] if isinstance(out.get("theme"), dict) else {}
            out["theme"] = {**theme, **specified_colors}
    if isinstance(out.get("theme"), dict) and "ar" in out["locales"]:
        out["theme"]["rtl"] = True
    out["assumptions"] = build_assumptions(out, source_prompt, base_assumptions)

    if not out.get("activity_id"):
        reg = (out.get("region") or "global").lower()
        gp = (out.get("gameplay") or "game").lower()
        out["activity_id"] = f"{reg}_{gp}_2026"

    return out


def clone_config_to_site(
    base_cfg: Dict[str, Any],
    kb: SiteKnowledgeBase,
    target_region: str,
    target_campaign_name: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    timezone_override: Optional[str] = None,
    locales_override: Optional[List[str]] = None,
    *,
    preserve_rules: bool = False,
) -> Dict[str, Any]:
    """Clone an existing activity config to another site, updating region, currency, timezone, and locales."""
    site = kb.get_site(target_region)
    if not site:
        raise ValueError(f"未知站点：{target_region}")

    cloned = copy.deepcopy(base_cfg)
    cloned["region"] = site.region
    new_locales = locales_override if locales_override else list(site.locales)
    cloned["locales"] = new_locales
    cloned["default_locale"] = site.main_locale if site.main_locale in new_locales else new_locales[0]

    tz_name = timezone_override or site.default_timezone
    tw = cloned.get("time_window") or {}
    if start_date and end_date:
        tw["start"] = kb.format_iso_with_tz(start_date, "00:00:00", tz_name)
        tw["end"] = kb.format_iso_with_tz(end_date, "23:59:59", tz_name)
    else:
        tw["start"] = _fix_iso_offset(tw.get("start"), tz_name, is_end=False)
        tw["end"] = _fix_iso_offset(tw.get("end"), tz_name, is_end=True)
    tw["timezone"] = tz_name
    cloned["time_window"] = tw

    # Update currency and localized tier display names
    for t in cloned.get("tiers") or []:
        rw = t.get("reward") or {}
        source_currency = rw.get("currency")
        if rw.get("type") in ("coupon", "product"):
            rw["currency"] = site.currency
        i18n = {}
        for loc in new_locales:
            existing = (t.get("i18n") or {}).get(loc)
            if preserve_rules and rw.get("type") in ("coupon", "product") and (not existing or source_currency != site.currency):
                value = f"{rw.get('value')} {site.currency}"
                label = "Voucher" if rw["type"] == "coupon" else "Offer"
                i18n[loc] = {"name": f"{value} {label}"}
            elif existing:
                i18n[loc] = existing
            else:
                if rw.get("type") == "coupon":
                    i18n[loc] = {"name": f"{rw.get('value')} {site.currency} Voucher"}
                elif rw.get("type") == "free_shipping":
                    i18n[loc] = {"name": "Free Shipping"}
                elif rw.get("type") == "points":
                    i18n[loc] = {"name": f"{rw.get('value')} Points"}
                else:
                    i18n[loc] = {"name": t.get("prize_id", "Reward")}
        t["i18n"] = i18n

    # Ensure copy and no_prize match target locales
    old_copy = cloned.get("copy") or {}
    fallback_copy = old_copy.get(base_cfg.get("default_locale")) or next(iter(old_copy.values()), {
        "title": target_campaign_name or f"{site.name_zh} Campaign",
        "subtitle": "Join & win limited rewards",
        "cta": "Play Now",
        "rules": "Subject to stock and per-user limits.",
    })
    new_copy = {}
    for loc in new_locales:
        if loc in old_copy:
            new_copy[loc] = copy.deepcopy(old_copy[loc])
        else:
            c = copy.deepcopy(fallback_copy)
            if target_campaign_name:
                c["title"] = f"{site.region} {target_campaign_name}"
            new_copy[loc] = c
    cloned["copy"] = new_copy

    old_np = (cloned.get("no_prize") or {}).get("i18n") or {}
    fallback_np = next(iter(old_np.values()), {"text": "Not this time — explore curated picks or try again!"})
    cloned["no_prize"] = {
        "i18n": {loc: copy.deepcopy(old_np.get(loc, fallback_np)) for loc in new_locales}
    }

    if isinstance(cloned.get("theme"), dict):
        cloned["theme"]["rtl"] = "ar" in new_locales

    gp = cloned.get("gameplay", "promo")
    cloned["activity_id"] = f"{site.region.lower()}_{gp}_2026"
    return postprocess_config(cloned, kb, apply_policy=not preserve_rules)


class AIConfigService:
    """Calls DeepSeek API (or safe offline rule fallback when key is unavailable) to parse Ops prompts."""

    def __init__(self, kb: SiteKnowledgeBase) -> None:
        self.kb = kb

    def is_llm_configured(self, explicit_key: Optional[str] = None) -> bool:
        return bool((explicit_key or os.environ.get("DEEPSEEK_API_KEY") or "").strip())

    def _call_deepseek(
        self,
        user_prompt: str,
        api_key: str,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        system_prompt: Optional[str] = None,
    ) -> Tuple[str, str]:
        resolved_base = (base_url or os.environ.get("DEEPSEEK_BASE_URL") or "https://api.deepseek.com").rstrip("/")
        resolved_model = model or os.environ.get("DEEPSEEK_MODEL") or "deepseek-chat"
        sys_prompt = system_prompt or SYSTEM_PROMPT_TEMPLATE.format(sites_table=self.kb.format_sites_prompt_table())
        payload = {
            "model": resolved_model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        with httpx.Client(timeout=180.0) as client:
            resp = client.post(f"{resolved_base}/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()
        raw_content = data["choices"][0]["message"]["content"]
        return resolved_model, raw_content

    def extract_activity_edit(self, text, context, explicit_key=None):
        from core.activity_edits import EDIT_SYSTEM_PROMPT

        key = (explicit_key or os.environ.get("DEEPSEEK_API_KEY") or "").strip()
        prompt = json.dumps({"activity": context, "request": text}, ensure_ascii=False)
        _, raw = self._call_deepseek(prompt, api_key=key, system_prompt=EDIT_SYSTEM_PROMPT)
        try:
            return _extract_json_from_text(raw)
        except (AttributeError, ValueError):
            return None

    def mentioned_sites(self, text: str) -> List[SiteInfo]:
        text = unicodedata.normalize("NFKC", text)
        sites: Dict[str, SiteInfo] = {}
        aliases = self.kb.alias_to_region
        names = sorted((name for name in aliases if not name.isascii()), key=len, reverse=True)
        codes = sorted((name for name in aliases if name.isascii()), key=len, reverse=True)
        names = "|".join(map(re.escape, names))
        codes = "|".join(map(re.escape, codes))
        mentions = rf"(?:{names})|(?<![A-Za-z0-9_])(?:{codes})(?![A-Za-z0-9_])"
        for match in re.finditer(mentions, text):
            before = text[:match.start()]
            if re.match(rf"\s*(?:当地时间|本地时间|时间|时区|币|风格|商品|{LANG_WORDS}|语|文)", text[match.end():]):
                continue
            if re.search(r"(?:参考|借鉴|对标)\s*$", before):
                continue
            label = match.group()
            if label == "ID" and re.search(r"(?:用户|活动|奖品|商品|请求|配置|\buser|\bactivity|\bproduct|\brequest)\s*$", before, re.I):
                continue
            site = self.kb.sites[aliases[label]]
            sites[site.region] = site
        return list(sites.values())

    def generation_preflight(self, input_text):
        """Reject explicit conflicts before provider output can hide the original request."""
        text = unicodedata.normalize("NFKC", input_text)
        sites = self.mentioned_sites(text)
        if len(sites) > 1:
            names = "、".join(site.name_zh for site in sites)
            return generation_rejection("region", f"一个活动只能配置一个站点。当前需求涉及 {names}。",
                                        f"请选择本次要生成的站点，或将 {names} 拆成独立需求。")
        for pattern, path, label, minimum, integer in EXPLICIT_LIMITS:
            for match in pattern.finditer(text):
                value = _requested_number(match)
                if float(value) < minimum or (integer and "." in value):
                    expected = "整数" if integer else "数字"
                    return generation_rejection(path, f"{label}填写为 {value}，必须是不小于 {minimum} 的{expected}。")
        _, rejection = _explicit_schedule(text)
        if rejection:
            return rejection
        return probability_request_rejection(text)

    def _offline_fallback(
        self,
        input_text: str,
        base_config: Optional[Dict[str, Any]],
        mode: str,
        draft_site: Optional[SiteInfo] = None,
    ) -> Dict[str, Any]:
        """Deterministic fallback parser used only when DEEPSEEK_API_KEY is not configured."""
        text = unicodedata.normalize("NFKC", input_text.strip())

        if mode == "generate" and (rejection := self.generation_preflight(text)):
            return rejection

        # Check ambiguous phrasing ("去年" or unanchored weekday)
        if "去年" in text or ("从周" in text and not re.search(r"\d+\s*月\s*\d+\s*日", text)):
            return {
                "status": "clarification_required",
                "config": None,
                "issues": [
                    {
                        "path": "time_window",
                        "type": "ambiguous",
                        "message": "缺少明确的开始/结束日期或历史活动数据，无法直接推算。",
                    }
                ],
                "questions": [
                    "请明确活动开始与结束的具体日期（按站点当地时间）。",
                    "请补充奖品档位、概率与库存配置。",
                ],
            }

        # Handle modify / reuse in fallback mode
        if mode in ("modify", "reuse") and isinstance(base_config, dict):
            new_cfg = copy.deepcopy(base_config)
            # Detect stock addition e.g. "追加 30 份"
            m_add = re.search(r"追加\s*(\d+)\s*[份张个]", text)
            if m_add and new_cfg.get("tiers"):
                delta = int(m_add.group(1))
                new_cfg["tiers"][0]["stock_total"] += delta
                for a in new_cfg.get("assumptions") or []:
                    if a.get("path") == "tiers[*].stock_total":
                        a["value"] = " / ".join(str(t["stock_total"]) for t in new_cfg["tiers"])
                return {"status": "modified", "config": new_cfg}

            # Detect per_user_draws change e.g. "改为 2 次" or "改成 5 次"
            m_draws = re.search(r"(?:改为|改成|调整为)\s*(\d+)\s*次", text)
            if m_draws:
                new_cfg["limits"]["per_user_draws"] = int(m_draws.group(1))
                return {"status": "modified", "config": new_cfg}

            # Detect cross-site reuse
            for s in self.kb.sites.values():
                short = s.name_zh.rstrip("站")
                if short in text and s.region != base_config.get("region"):
                    cloned = clone_config_to_site(new_cfg, self.kb, s.region)
                    return {"status": "reused", "config": cloned}

            return {"status": "modified", "config": new_cfg}

        # Default generate fallback
        mentioned_sites = self.mentioned_sites(text)
        target_site = mentioned_sites[0] if mentioned_sites else draft_site or self.kb.get_site("GB")
        assert target_site is not None
        gameplay = requested_gameplay(text) or "other"
        draws = 3
        m_d = re.search(REQUEST_DRAWS_AMOUNT, text)
        if m_d:
            draws = int(_requested_number(m_d))
        reset_period = "daily" if "每天" in text else "none"
        start_d, end_d = "2026-11-20", "2026-12-05"
        for k, (sd, ed) in CAMPAIGN_2026_DATES.items():
            if k in text:
                start_d, end_d = sd, ed
                break

        loc = target_site.main_locale
        tone_match = THEME_TONE_RE.search(text)
        tone = tone_match.group(1) if tone_match else "default"
        palette = FALLBACK_PALETTES["清新" if tone == "清爽" else tone]
        cfg = {
            "schema_version": "o4-style-box-1",
            "activity_id": f"{target_site.region.lower()}_{gameplay}_2026",
            "source_prompt": text,
            "gameplay": gameplay,
            "region": target_site.region,
            "locales": list(target_site.locales),
            "default_locale": loc,
            "time_window": {
                "start": self.kb.format_iso_with_tz(start_d, "00:00:00", target_site.default_timezone),
                "end": self.kb.format_iso_with_tz(end_d, "23:59:59", target_site.default_timezone),
                "timezone": target_site.default_timezone,
            },
            "limits": {
                "per_user_draws": draws,
                "per_user_wins": 1 if draws >= 1 else None,
                "reset_period": reset_period,
            },
            "tiers": [
                {
                    "prize_id": "T1_COUPON_50",
                    "probability": 0.01,
                    "stock_total": 50,
                    "reward": {"type": "coupon", "value": 50, "currency": target_site.currency, "min_spend": 120},
                    "i18n": {loc: {"name": f"50 {target_site.currency} Voucher"}},
                },
                {
                    "prize_id": "T2_COUPON_15",
                    "probability": 0.08,
                    "stock_total": 300,
                    "reward": {"type": "coupon", "value": 15, "currency": target_site.currency, "min_spend": 50},
                    "i18n": {loc: {"name": f"15 {target_site.currency} Voucher"}},
                },
                {
                    "prize_id": "T3_FREESHIP",
                    "probability": 0.25,
                    "stock_total": 1000,
                    "reward": {"type": "free_shipping", "value": 1},
                    "i18n": {loc: {"name": "Free Shipping Pass"}},
                },
            ],
            "no_prize": {
                "i18n": {loc: {"text": "Thank you for joining! Explore curated promo picks below."}}
            },
            "copy": {
                loc: {
                    "title": f"{target_site.name_zh} Promo Interactive Event",
                    "subtitle": f"Up to {draws} chances per shopper",
                    "cta": "Play Now",
                    "rules": f"Max {draws} plays ({reset_period}), subject to stock.",
                }
            },
            "theme": {
                **palette,
                "rtl": target_site.main_locale == "ar",
                "motifs": ["promo-ribbon"],
                "font_hint": "Clean sans-serif",
            },
            "assumptions": [
                {"path": "tiers[*].probability", "value": "0.01 / 0.08 / 0.25", "reason": "离线演示模式按阶梯概率默认补全"},
                {"path": "tiers[*].stock_total", "value": "50 / 300 / 1000", "reason": "离线演示模式按档位比例默认补全"},
            ],
            "compliance": {"show_probabilities": True},
        }
        group_size = GROUP_SIZE_RE.search(text) if gameplay == "group_buy" else None
        if group_size:
            size = group_size["size"]
            cfg["gameplay_rules"] = {"group_size": int(size) if size.isdecimal() else GROUP_SIZE_WORDS[size]}
        return {"status": "generated", "config": cfg}

    def run_prompt(
        self,
        *,
        task_id: str,
        input_text: str,
        mode: str = "generate",
        base_config: Optional[Dict[str, Any]] = None,
        base_task: Optional[str] = None,
        api_key: Optional[str] = None,
        allow_fallback: bool = True,
        draft_site: Optional[SiteInfo] = None,
        recorded_call: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Generate, modify, reuse, or block/clarify from a single-sentence Ops prompt."""
        key = (api_key or os.environ.get("DEEPSEEK_API_KEY") or "").strip()
        calls: List[Dict[str, Any]] = []
        used_fallback = False

        if mode in ("modify", "reuse") and base_config is not None:
            full_prompt = (
                f"当前模式：{mode}\n"
                f"基准活动配置 JSON：\n{json.dumps(base_config, ensure_ascii=False, indent=2)}\n\n"
                f"运营一句话修改/复用需求：{input_text}\n"
                "请严格只修改需求涉及的字段，其余字段和未受影响的文案、档位保持原样；"
                "如果受修改影响的参数在 assumptions 里出现，请同步更新其 value。"
            )
        else:
            site_instructions = f"沿用当前草稿的站点 {draft_site.name_zh}（{draft_site.region}）。\n" if draft_site else ""
            gameplay = requested_gameplay(input_text)
            gameplay_instruction = (
                f"需求明确提到了主玩法 {gameplay}，请按该玩法配置。"
                if gameplay else "需求未明确提到测试或导购时，不要默认将玩法设为 quiz。"
            )
            full_prompt = (
                f"当前模式：generate（新建活动）\n"
                f"{site_instructions}"
                f"运营一句话需求：{input_text}\n"
                "请提取需求中明确给出的所有槽位，合理补全缺失参数并记录在 assumptions 中；"
                "若存在不可执行冲突或跨多站点/关键信息歧义，请返回 blocked 或 clarification_required。"
                + gameplay_instruction
            )

        if recorded_call is not None:
            calls.append(copy.deepcopy(recorded_call))
            parsed = _extract_json_from_text(recorded_call["raw_output"])
        elif key:
            called_at = datetime.now(timezone.utc).astimezone().isoformat()
            model_name, raw_output = self._call_deepseek(full_prompt, api_key=key)
            calls.append({
                "called_at": called_at,
                "model": model_name,
                "raw_output": raw_output,
            })
            parsed = _extract_json_from_text(raw_output)
        else:
            if not allow_fallback:
                raise RuntimeError("未配置 DEEPSEEK_API_KEY 环境变量")
            used_fallback = True
            called_at = datetime.now(timezone.utc).astimezone().isoformat()
            parsed = self._offline_fallback(input_text, base_config, mode, draft_site)
            calls.append({
                "called_at": called_at,
                "model": "offline-heuristic-fallback (未配置 DEEPSEEK_API_KEY 时的本地兜底)",
                "raw_output": json.dumps(parsed, ensure_ascii=False),
            })

        status = parsed.get("status")
        raw_cfg = parsed.get("config")
        issues = parsed.get("issues") or []
        questions = parsed.get("questions") or []

        if status in ("blocked", "clarification_required") or raw_cfg is None:
            eval_obj = {
                "task_id": task_id,
                "input_text": input_text,
                "status": status if status in ("blocked", "clarification_required") else "blocked",
                "config": None,
                "issues": issues or [{"path": "$", "type": "invalid", "message": "需求无法生成有效配置"}],
                "questions": questions,
                "manual_edits": [],
                "log_ref": f"ai_log/{task_id}.json",
            }
            validation = {"passed": False, "errors": eval_obj["issues"]}
        else:
            if mode == "modify" and isinstance(base_config, dict) and isinstance(raw_cfg, dict):
                from core.activity_edits import preview_activity_edit

                requested = preview_activity_edit(base_config, input_text, kb=self.kb)
                if requested["status"] == "modified":
                    raw_cfg = requested["config"]
                else:
                    editable = {field: value for field, value in raw_cfg.items() if field not in ("activity_id", "schema_version")}
                    raw_cfg = _keep_omitted_config_fields(base_config, editable)
            processed_cfg = postprocess_config(
                raw_cfg,
                self.kb,
                source_prompt=input_text,
                base_assumptions=((base_config or {}).get("assumptions") or [])
                if mode in ("modify", "reuse") and base_config is not None
                else None,
                apply_policy=(mode == "generate"),
            )
            validation = validate_activity_config(processed_cfg, self.kb)
            if not validation["passed"]:
                raise GeneratedConfigError(task_id, validation["errors"])
            mode_status = {"modify": "modified", "reuse": "reused"}.get(mode, "generated")
            eval_obj = {
                "task_id": task_id,
                "input_text": input_text,
                "status": status if status in ("generated", "modified", "reused") and mode == "generate" else mode_status,
                "config": processed_cfg,
                "manual_edits": [],
                "log_ref": f"ai_log/{task_id}.json",
            }
            if base_task:
                eval_obj["base_task"] = base_task
            if mode in ("modify", "reuse") and base_config is not None:
                eval_obj["changes"] = compute_config_diff(base_config, processed_cfg)

        output_bytes = (json.dumps(eval_obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        ai_log = {
            "task_id": task_id,
            "input_text": input_text,
            "calls": calls,
            "validation": {
                "passed": bool(validation.get("passed", False)),
                "errors": [e.get("message", str(e)) for e in validation.get("errors", [])],
            },
            "output_file": f"eval_outputs/{task_id}.json",
            "output_sha256": hashlib.sha256(output_bytes).hexdigest(),
        }
        if recorded_call is not None:
            ai_log["reprocessed_at"] = datetime.now(timezone.utc).astimezone().isoformat()

        return {
            "used_fallback": used_fallback,
            "eval_output": eval_obj,
            "ai_log": ai_log,
            "validation": validation,
        }
