"""Ops state store: drafts, preview-confirm publish, field diff, versions, rollback, and snapshots."""

from __future__ import annotations

import copy
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from core.draw_engine import DrawEngine
from core.site_kb import SiteKnowledgeBase
from core.validator import validate_activity_config


def compute_config_diff(before: Any, after: Any, prefix: str = "") -> List[Dict[str, Any]]:
    """Compute flat field-level diff list using dot + [index] paths compatible with PATH_RE."""
    changes: List[Dict[str, Any]] = []
    if type(before) is not type(after):
        if isinstance(before, (int, float)) and isinstance(after, (int, float)) and not isinstance(before, bool) and not isinstance(after, bool):
            if float(before) == float(after):
                return []
        if prefix:
            changes.append({"path": prefix, "before": before, "after": after})
        return changes

    if isinstance(before, dict):
        keys = list(dict.fromkeys(list(before.keys()) + list(after.keys())))
        for k in keys:
            # Skip noisy metadata keys in operational diff when unchanged in semantics
            if k in ("assumptions", "ai") and not prefix:
                continue
            path = f"{prefix}.{k}" if prefix else k
            if k not in before:
                changes.append({"path": path, "before": None, "after": after[k]})
            elif k not in after:
                changes.append({"path": path, "before": before[k], "after": None})
            else:
                changes.extend(compute_config_diff(before[k], after[k], path))
        return changes

    if isinstance(before, list):
        max_len = max(len(before), len(after))
        for i in range(max_len):
            path = f"{prefix}[{i}]"
            if i >= len(before):
                changes.append({"path": path, "before": None, "after": after[i]})
            elif i >= len(after):
                changes.append({"path": path, "before": before[i], "after": None})
            else:
                changes.extend(compute_config_diff(before[i], after[i], path))
        return changes

    if before != after and prefix:
        changes.append({"path": prefix, "before": before, "after": after})
    return changes


def build_rule_summary(cfg: Dict[str, Any], kb: Optional[SiteKnowledgeBase] = None) -> str:
    """Generate an unambiguous human-readable rule summary directly from validated config fields."""
    if not isinstance(cfg, dict):
        return "暂无活动配置。"
    region = cfg.get("region", "-")
    site = kb.get_site(region) if kb else None
    site_label = f"{site.name_zh} ({site.region})" if site else region
    gameplay = cfg.get("gameplay", "-")
    tw = cfg.get("time_window") or {}
    lim = cfg.get("limits") or {}
    pud = cfg.get("per_user_draws", lim.get("per_user_draws", "-"))
    puw = cfg.get("per_user_wins", lim.get("per_user_wins"))
    rp = lim.get("reset_period", "none")
    rp_text = "每天零点重置" if rp == "daily" else "整场活动累计"
    win_text = f"最多中奖 {puw} 次" if puw is not None else "不限中奖次数"

    tiers = cfg.get("tiers") or []
    total_prob = sum(float(t.get("probability", 0)) for t in tiers if isinstance(t, dict))
    tier_lines = []
    for idx, t in enumerate(tiers, 1):
        rw = t.get("reward") or {}
        rtype = rw.get("type", "-")
        val = rw.get("value", "-")
        cur = rw.get("currency", "")
        if rtype == "coupon":
            desc = f"{val} {cur} 优惠券" + (f"（满 {rw['min_spend']} {cur} 可用）" if rw.get("min_spend") else "")
        elif rtype == "product":
            desc = f"活动价 {val} {cur} 购指定商品"
        elif rtype == "free_shipping":
            desc = "免邮券 1 次"
        elif rtype == "points":
            desc = f"{val} 积分"
        else:
            desc = f"实物礼品（{t.get('prize_id')}）"
        pct = float(t.get("probability", 0)) * 100
        tier_lines.append(f"  {idx}. [{t.get('prize_id')}] {desc}：概率 {pct:.2f}%，总库存 {t.get('stock_total')} 份")

    rules = cfg.get("gameplay_rules") or {}
    extra_parts = []
    if rules.get("share_bonus_draws"):
        extra_parts.append(f"分享结果额外增加 {rules['share_bonus_draws']} 次机会（单独计数）")
    if rules.get("leader_bonus_draws"):
        extra_parts.append(f"团长额外增加 {rules['leader_bonus_draws']} 次机会")
    if rules.get("group_size"):
        extra_parts.append(f"{rules['group_size']} 人成团")
    if rules.get("checkin_days_required"):
        extra_parts.append(f"需连续签到 {rules['checkin_days_required']} 天")
    if rules.get("invite_required"):
        extra_parts.append(f"需邀请 {rules['invite_required']} 位好友助力")
    extra_text = "；".join(extra_parts) if extra_parts else "无额外附加规则"

    locales = ", ".join(cfg.get("locales") or [])
    default_loc = cfg.get("default_locale", "-")
    lines = [
        f"【活动概览】活动编号 {cfg.get('activity_id', '-')}，面向 {site_label}，玩法类型 {gameplay}，支持语言 [{locales}]（默认 {default_loc}）。",
        f"【开放时间】{tw.get('start', '-')} 至 {tw.get('end', '-')}（时区 {tw.get('timezone', '-')}）。",
        f"【参与限制】每人基础 {pud} 次机会（{rp_text}），{win_text}；{extra_text}。",
        f"【奖品档位】共 {len(tiers)} 档（综合中奖率 {total_prob * 100:.2f}%，未中奖概率 {max(0.0, 1 - total_prob) * 100:.2f}%）：",
        *tier_lines,
        "【公平声明】中奖结果严格由服务端按公示概率和剩余库存实时原子扣减决定，库存耗尽后不回落其他档位。",
    ]
    return "\n".join(lines)


class OpsStore:
    """Manages configuration drafts, active version history, rollback, and snapshots."""

    def __init__(self, engine: DrawEngine, kb: SiteKnowledgeBase, initial_config: Dict[str, Any]) -> None:
        self._lock = threading.RLock()
        self.engine = engine
        self.kb = kb
        self.drafts: Dict[str, Dict[str, Any]] = {}
        self.versions: List[Dict[str, Any]] = [
            {
                "version": 1,
                "published_at": datetime.now(timezone.utc).isoformat(),
                "mode": "init",
                "note": "初始默认上线配置",
                "source_prompt": initial_config.get("source_prompt", ""),
                "config": copy.deepcopy(initial_config),
                "rule_summary": build_rule_summary(initial_config, kb),
            }
        ]
        self.last_snapshots: Optional[Dict[str, Any]] = None

    def current_config(self) -> Dict[str, Any]:
        with self._lock:
            return copy.deepcopy(self.engine._raw_config)

    def create_draft(
        self,
        *,
        status: str,
        mode: str,
        input_text: str,
        config: Optional[Dict[str, Any]],
        ai_log: Dict[str, Any],
        issues: Optional[List[Dict[str, Any]]] = None,
        questions: Optional[List[str]] = None,
        changes: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            base_cfg = self.current_config()
            validation = (
                validate_activity_config(config, self.kb)
                if isinstance(config, dict)
                else {"passed": False, "errors": issues or [{"path": "$", "message": "未生成配置"}], "warnings": []}
            )
            computed_changes = changes if changes is not None else (
                compute_config_diff(base_cfg, config) if (mode in ("modify", "reuse", "hot_update", "clone") and isinstance(config, dict)) else []
            )
            rule_summary = build_rule_summary(config, self.kb) if isinstance(config, dict) else ""
            draft_id = "draft_" + uuid.uuid4().hex[:10]
            draft = {
                "draft_id": draft_id,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "status": status,
                "mode": mode,
                "input_text": input_text,
                "config": copy.deepcopy(config) if config is not None else None,
                "validation": validation,
                "assumptions": (config.get("assumptions") or []) if isinstance(config, dict) else [],
                "changes": computed_changes,
                "issues": issues or [],
                "questions": questions or [],
                "rule_summary": rule_summary,
                "ai_log": ai_log,
                "confirmed": False,
            }
            self.drafts[draft_id] = draft
            return copy.deepcopy(draft)

    def confirm_draft(
        self,
        *,
        draft_id: Optional[str] = None,
        override_config: Optional[Dict[str, Any]] = None,
        apply_mode: str = "hot_update",
        note: str = "运营预览确认发布",
    ) -> Dict[str, Any]:
        with self._lock:
            draft = self.drafts.get(draft_id) if draft_id else None
            if draft_id and not draft:
                raise KeyError("找不到对应的预览草稿")

            cfg = copy.deepcopy(override_config if override_config is not None else (draft["config"] if draft else None))
            if not isinstance(cfg, dict):
                raise ValueError("草稿没有可发布的有效配置（可能已被拦截或需要澄清）")

            validation = validate_activity_config(cfg, self.kb)
            if not validation["passed"]:
                raise ValueError("配置校验未通过：" + "；".join(e["message"] for e in validation["errors"]))

            before_stats = {
                "taken_at": datetime.now(timezone.utc).isoformat(),
                "stats": self.engine.stats(),
            }
            if apply_mode == "reset":
                self.engine.reset(cfg, force_reset_period_none=False)
            else:
                self.engine.hot_update(cfg)
            after_stats = {
                "taken_at": datetime.now(timezone.utc).isoformat(),
                "stats": self.engine.stats(),
            }

            if draft:
                draft["confirmed"] = True
                draft["config"] = copy.deepcopy(cfg)
                draft["validation"] = validation
                draft["rule_summary"] = build_rule_summary(cfg, self.kb)

            ver_num = self.versions[-1]["version"] + 1
            ver_entry = {
                "version": ver_num,
                "published_at": datetime.now(timezone.utc).isoformat(),
                "mode": apply_mode,
                "note": note,
                "source_prompt": cfg.get("source_prompt", ""),
                "config": copy.deepcopy(cfg),
                "rule_summary": build_rule_summary(cfg, self.kb),
            }
            self.versions.append(ver_entry)
            self.last_snapshots = {"before": before_stats, "after": after_stats, "mode": apply_mode}
            return {
                "ok": True,
                "version": ver_num,
                "apply_mode": apply_mode,
                "rule_summary": ver_entry["rule_summary"],
                "snapshots": self.last_snapshots,
            }

    def rollback(self, target_version: int) -> Dict[str, Any]:
        with self._lock:
            found = next((v for v in self.versions if v["version"] == target_version), None)
            if not found:
                raise KeyError(f"版本 v{target_version} 不存在")
            target_cfg = copy.deepcopy(found["config"])
            before_stats = {
                "taken_at": datetime.now(timezone.utc).isoformat(),
                "stats": self.engine.stats(),
            }
            self.engine.hot_update(target_cfg)
            after_stats = {
                "taken_at": datetime.now(timezone.utc).isoformat(),
                "stats": self.engine.stats(),
            }
            ver_num = self.versions[-1]["version"] + 1
            ver_entry = {
                "version": ver_num,
                "published_at": datetime.now(timezone.utc).isoformat(),
                "mode": "rollback",
                "note": f"回滚至 v{target_version}",
                "source_prompt": target_cfg.get("source_prompt", ""),
                "config": copy.deepcopy(target_cfg),
                "rule_summary": build_rule_summary(target_cfg, self.kb),
            }
            self.versions.append(ver_entry)
            self.last_snapshots = {"before": before_stats, "after": after_stats, "mode": "rollback"}
            return {
                "ok": True,
                "rolled_back_to": target_version,
                "new_version": ver_num,
                "config": target_cfg,
                "rule_summary": ver_entry["rule_summary"],
                "snapshots": self.last_snapshots,
            }

    def list_versions(self) -> List[Dict[str, Any]]:
        with self._lock:
            return [
                {
                    "version": v["version"],
                    "published_at": v["published_at"],
                    "mode": v["mode"],
                    "note": v["note"],
                    "activity_id": v["config"].get("activity_id"),
                    "region": v["config"].get("region"),
                    "gameplay": v["config"].get("gameplay"),
                    "rule_summary": v["rule_summary"],
                }
                for v in reversed(self.versions)
            ]
