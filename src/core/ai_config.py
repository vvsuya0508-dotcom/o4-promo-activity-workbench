"""DeepSeek-powered one-sentence configuration engine with deterministic site/time guardrails."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx

from core.ops_store import compute_config_diff
from core.site_kb import CAMPAIGN_2026_DATES, STANDARD_GAMEPLAYS, SiteInfo, SiteKnowledgeBase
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
- gameplay 优先使用 8 个标准值之一：wheel | scratch | checkin | group_buy | quiz | mystery_box | calendar | assist。组合玩法写用户拿结果前的主要动作（如“签到后抽奖”写 checkin，“拼团开奖”写 group_buy，“导购测试后抽奖”写 quiz，“好友助力后抽奖”写 assist）。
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
- theme：包含 style, primary, secondary, background, text, rtl（含阿拉伯语 ar 时为 true）, motifs, font_hint。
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


def _facts(text: str) -> Dict[str, Any]:
    """判断需求原文明确给出了哪些字段，用于决定是否允许写进 assumptions。"""
    return {
        "draws": bool(re.search(r"每人[^，。；]*?\d+\s*[次个]", text)),
        "wins": bool(re.search(r"最多中\s*\d+\s*次|不限中奖", text)),
        "reset": ("每天" in text) or ("整场" in text),
        "prob": bool(re.search(r"\d+(?:\.\d+)?\s*%", text)),
        "langs": len(re.findall(LANG_WORDS, text)),
        "tz": bool(re.search(CITY_WORDS, text)),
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
    return str(value)


def _resolve_path(path: str, cfg: Dict[str, Any]) -> Any:
    for wild, key in (("tiers[*].probability", "probability"), ("tiers[*].stock_total", "stock_total")):
        if path == wild:
            tiers = cfg.get("tiers") or []
            if not tiers:
                return None
            return " / ".join(_v(t.get(key)) for t in tiers)
    cur: Any = cfg
    for part in path.split("."):
        name, _, rest = part.partition("[")
        if name:
            if not isinstance(cur, dict) or name not in cur:
                return None
            cur = cur[name]
        if rest:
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
    if base_assumptions:
        kept: List[Dict[str, str]] = []
        for item in base_assumptions:
            if not isinstance(item, dict):
                continue
            path = str(item.get("path") or "").strip()
            if not path:
                continue
            resolved = _resolve_path(path, cfg)
            if resolved is None:
                continue
            kept.append({
                "path": path,
                "value": _v(resolved),
                "reason": str(item.get("reason") or "沿用基准配置的补全声明"),
            })
        return kept

    facts = _facts(source_prompt)
    limits = cfg.get("limits") or {}
    tw = cfg.get("time_window") or {}
    tiers = cfg.get("tiers") or []
    items: List[Dict[str, str]] = []
    if tw.get("start"):
        items.append({"path": "time_window.start", "value": _v(tw["start"]),
                      "reason": "需求只给日期，开始时刻按当地零点补全"})
    if tw.get("end"):
        items.append({"path": "time_window.end", "value": _v(tw["end"]),
                      "reason": "需求只给日期，结束时刻按当地 23:59:59 补全"})
    if tw.get("timezone") and not facts["tz"]:
        items.append({"path": "time_window.timezone", "value": _v(tw["timezone"]),
                      "reason": "需求未指定时区，按站点默认时区补全"})
    if not facts["draws"]:
        items.append({"path": "limits.per_user_draws", "value": _v(limits.get("per_user_draws")),
                      "reason": "需求未给参与次数，按单用户 1 次补全"})
    if not facts["wins"]:
        items.append({"path": "limits.per_user_wins", "value": _v(limits.get("per_user_wins")),
                      "reason": "需求未给中奖上限，按单用户最多中 1 次补全"})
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
                      "reason": "需求未给库存，按各档概率与预计参与规模估算"})
    return items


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

    # RTL hint for Arabic
    if isinstance(out.get("theme"), dict) and "ar" in out["locales"]:
        out["theme"]["rtl"] = True

    if apply_policy:
        _apply_policy(out, source_prompt)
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

    def _offline_fallback(
        self,
        input_text: str,
        base_config: Optional[Dict[str, Any]],
        mode: str,
    ) -> Dict[str, Any]:
        """Deterministic fallback parser used only when DEEPSEEK_API_KEY is not configured."""
        text = input_text.strip()

        # Check obvious invalid probabilities > 100% (like X01)
        pcts = [float(m) for m in re.findall(r"(\d+(?:\.\d+)?)\s*%", text)]
        if pcts and sum(pcts) > 100.0 + 1e-6:
            return {
                "status": "blocked",
                "config": None,
                "issues": [
                    {
                        "path": "tiers[*].probability",
                        "type": "invalid",
                        "message": f"各档中奖概率之和为 {sum(pcts):.1f}%（超过 100%），无法生效，请调整概率使总和 ≤ 100%。",
                    }
                ],
                "questions": [],
            }

        # Check multi-site mentions in a single prompt (like X02), ignoring language names like 西班牙语
        mentioned_sites: List[SiteInfo] = []
        for s in self.kb.sites.values():
            short = s.name_zh.rstrip("站")
            matched_zh = bool(re.search(rf"{re.escape(short)}(?!语|文)", text))
            matched_code = bool(re.search(rf"\b{re.escape(s.region)}\b", text.upper()))
            if matched_zh or matched_code:
                if s not in mentioned_sites:
                    mentioned_sites.append(s)
        if len(mentioned_sites) >= 2 and mode == "generate":
            names = "、".join(s.name_zh for s in mentioned_sites)
            return {
                "status": "clarification_required",
                "config": None,
                "issues": [
                    {
                        "path": "region",
                        "type": "ambiguous",
                        "message": f"需求同时涉及多个站点（{names}），按规范一个活动配置只对应一个站点（币种、时区、语言不同）。",
                    }
                ],
                "questions": [
                    f"是否拆分为 {len(mentioned_sites)} 个独立活动（分别为 {names} 创建）？请确认各站奖品币种与当地时区。",
                ],
            }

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
        target_site = mentioned_sites[0] if mentioned_sites else self.kb.get_site("GB")
        assert target_site is not None
        gameplay = "quiz"
        for gp_key, gp_zh in STANDARD_GAMEPLAYS.items():
            if gp_zh in text:
                gameplay = gp_key
                break
        draws = 3
        m_d = re.search(r"每人(?:整场|每天)?(?:限)?\s*(\d+)\s*次", text)
        if m_d:
            draws = int(m_d.group(1))
        reset_period = "daily" if "每天" in text else "none"
        start_d, end_d = "2026-11-20", "2026-12-05"
        for k, (sd, ed) in CAMPAIGN_2026_DATES.items():
            if k in text:
                start_d, end_d = sd, ed
                break

        loc = target_site.main_locale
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
                "style": "modern-festive",
                "primary": "#111827",
                "secondary": "#D97706",
                "background": "#FAF7F2",
                "text": "#111827",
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
            full_prompt = (
                f"当前模式：generate（新建活动）\n"
                f"运营一句话需求：{input_text}\n"
                "请提取需求中明确给出的所有槽位，合理补全缺失参数并记录在 assumptions 中；"
                "若存在不可执行冲突或跨多站点/关键信息歧义，请返回 blocked 或 clarification_required。"
            )

        if key:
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
            parsed = self._offline_fallback(input_text, base_config, mode)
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
            processed_cfg = postprocess_config(
                raw_cfg,
                self.kb,
                source_prompt=input_text,
                base_assumptions=(base_config or {}).get("assumptions")
                if mode in ("modify", "reuse") and base_config is not None
                else None,
                apply_policy=(mode == "generate"),
            )
            validation = validate_activity_config(processed_cfg, self.kb)
            if not validation["passed"]:
                raise RuntimeError(
                    f"{task_id} 生成配置未通过校验："
                    + "；".join(str(e.get("message", e)) for e in validation["errors"])
                )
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

        return {
            "used_fallback": used_fallback,
            "eval_output": eval_obj,
            "ai_log": ai_log,
            "validation": validation,
        }
