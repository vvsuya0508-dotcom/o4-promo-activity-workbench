"""Persistent, single-process management of independently playable activities."""

from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from core.ai_config import build_assumptions, clone_config_to_site
from core.draw_engine import DrawEngine, parse_runtime_config
from core.ops_store import build_rule_summary, compute_config_diff
from core.validator import validate_activity_config


def now():
    return datetime.now(timezone.utc).isoformat()


def local_timestamp(value, zone):
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is not None:
            return parsed.astimezone(zone).isoformat()
        local = parsed.replace(tzinfo=zone)
        if local.astimezone(timezone.utc).astimezone(zone).replace(tzinfo=None) != parsed:
            raise ValueError()
        return local.isoformat()
    except (TypeError, ValueError, OverflowError):
        raise ValueError("活动时间无效，请输入目标时区实际存在的本地时间") from None


def normalize_audience(audience):
    if not isinstance(audience, dict):
        raise ValueError("请选择活动人群")
    mode = audience.get("mode")
    if mode == "all":
        return {"mode": mode}
    if mode == "percent":
        percent = audience.get("percent")
        if type(percent) is int and 1 <= percent <= 100:
            return {"mode": mode, "percent": percent}
        raise ValueError("人群比例须为 1 到 100 的整数")
    if mode == "users":
        users = audience.get("users")
        if isinstance(users, list) and 1 <= len(users) <= 500 and all(
            isinstance(user, str) and 1 <= len(user.strip()) <= 128 for user in users
        ):
            return {"mode": mode, "users": list(dict.fromkeys(user.strip() for user in users))}
        raise ValueError("请填写 1 到 500 个有效用户 ID，每个 ID 最多 128 字符")
    raise ValueError("请选择活动人群")


def eligible(key, user, audience):
    mode = audience["mode"]
    if mode == "all":
        return True
    if mode == "users":
        return user in audience["users"]
    digest = hashlib.sha256((key + "\0" + user).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % 10000 < audience["percent"] * 100


def audience_delta(before, after):
    if not before or not after or before["mode"] != "users" or after["mode"] != "users":
        return None
    old, new = set(before["users"]), set(after["users"])
    return {"added": len(new - old), "removed": len(old - new)} if old != new else None


def same_audience(before, after):
    if before and after and before["mode"] == after["mode"] == "users":
        return audience_delta(before, after) is None
    return before == after


def window_status(window):
    instant = datetime.now(timezone.utc)
    if instant < datetime.fromisoformat(window["start"]):
        return "scheduled"
    if instant >= datetime.fromisoformat(window["end"]):
        return "ended"
    return "live"


def preferred_title(config):
    copies = config.get("copy")
    localized = copies.get(config.get("default_locale")) if isinstance(copies, dict) else None
    title = localized.get("title") if isinstance(localized, dict) else None
    return title[:100] if isinstance(title, str) and title.strip() else config["activity_id"][:100]


class ActivityCatalog:
    def __init__(self, path, kb, initial_config):
        if path != ":memory:":
            Path(path).expanduser().parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(Path(path).expanduser()) if path != ":memory:" else path,
                                  check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS activities (id TEXT PRIMARY KEY, data TEXT NOT NULL)")
        self.kb = kb
        self.lock = threading.RLock()
        self.records = {key: json.loads(data) for key, data in self.db.execute("SELECT id, data FROM activities")}
        self.engines = {}
        if not self.records and kb.get_site(initial_config.get("region")) and validate_activity_config(initial_config, kb)["passed"]:
            seed = self.save({"name": preferred_title(initial_config), "config": initial_config, "audience": {"mode": "all"}})
            self.change_status(seed["id"], "publish", seed["revision"], allow_ended=True)

    def _write(self, record):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO activities VALUES (?, ?)",
                            (record["id"], json.dumps(record, ensure_ascii=False, allow_nan=False)))
        self.records[record["id"]] = record

    def _engine(self, record):
        key = record["id"]
        if key not in self.engines:
            self.engines[key] = DrawEngine.from_checkpoint(record["active_config"], record["runtime"])
        return self.engines[key]

    def _record(self, key):
        if not isinstance(key, str):
            raise ValueError("活动 ID 不合法")
        if key not in self.records:
            raise KeyError("活动不存在")
        return self.records[key]

    @staticmethod
    def _status(record):
        if record["active_config"] is None:
            return "draft"
        if not record["enabled"]:
            return "offline"
        return window_status(record["active_config"]["time_window"])

    @staticmethod
    def _empty_stats(config):
        return {"activity_id": config["activity_id"], "total_draws": 0, "unique_users": 0, "tiers": [
            {"prize_id": tier["prize_id"], "stock_total": tier["stock_total"], "issued": 0}
            for tier in config["tiers"]
        ]}

    def _stats(self, record):
        return self._engine(record).stats() if record["active_config"] else self._empty_stats(record["config"])

    @staticmethod
    def _pending(record):
        active = record["active_config"]
        return bool(active and (active != record["config"] or
                                not same_audience(record["active_audience"], record["audience"])))

    def _summary(self, record):
        active = record["active_config"]
        config = active or record["config"]
        metrics = self._stats(record)
        latest = record["audit"][0] if record["audit"] else None
        return {
            "id": record["id"], "name": record["name"], "region": config["region"],
            "gameplay": config["gameplay"], "activity_id": config["activity_id"], "time_window": config["time_window"],
            "status": self._status(record), "enabled": record["enabled"], "version": record["version"],
            "revision": record["revision"], "updated_at": record["updated_at"],
            "pending": self._pending(record),
            "audience": self._audience_summary(record["active_audience"] if active else record["audience"]),
            "planned_time": record["config"]["time_window"],
            "planned_audience": self._audience_summary(record["audience"]),
            "total_draws": metrics["total_draws"], "unique_users": metrics["unique_users"],
            "issued": sum(tier["issued"] for tier in metrics["tiers"]),
            "last_action": {"type": latest["type"], "at": latest["at"]} if latest else None,
        }

    @staticmethod
    def _audience_summary(audience):
        return {"mode": audience["mode"], "percent": audience.get("percent"), "size": len(audience.get("users", []))}

    def _site_in_name(self, name):
        return next((site for site in self.kb.sites.values()
                     if name.startswith(site.name_zh) or name.endswith(f" · {site.name_zh}")), None)

    def _site_name_issue(self, name, region):
        named_site = self._site_in_name(name)
        actual_site = self.kb.get_site(region)
        if named_site and actual_site and named_site.region != actual_site.region:
            return {"path": "name", "message": f"活动名称写的是{named_site.name_zh}，实际配置为{actual_site.name_zh}（{region}）。请更正名称，或通过跨站点复用创建目标站点活动。"}
        return None

    def _release_review(self, record, before, allow_ended=False):
        config = record["config"]
        status = window_status(config["time_window"])
        issues = validate_activity_config(config, self.kb)["errors"]
        if issue := self._site_name_issue(record["name"], config["region"]):
            issues.insert(0, issue)
        if status == "ended" and not allow_ended:
            issues.append({"path": "time_window.end", "message": "活动时间已结束，请修改结束时间后再上线"})
        stocks = {tier["prize_id"]: (index, tier["stock_total"]) for index, tier in enumerate(config["tiers"])}
        for tier in before["tiers"]:
            prize = tier["prize_id"]
            issued = tier["issued"]
            if not issued:
                continue
            if prize not in stocks:
                issues.append({"path": "tiers", "message": f"档位 {prize} 已发 {issued} 份，请保留该档位"})
                continue
            index, stock = stocks[prize]
            if stock < issued:
                issues.append({
                    "path": f"tiers[{index}].stock_total",
                    "message": f"档位 {prize} 已发 {issued} 份，草稿库存为 {stock} 份，请补足库存",
                })
        return {
            "status": status, "issues": issues,
            "audience_delta": audience_delta(record["active_audience"], record["audience"]),
        }

    def list(self):
        with self.lock:
            return [self._summary(record) for record in
                    sorted(self.records.values(), key=lambda item: item["updated_at"], reverse=True)]

    def detail(self, key):
        with self.lock:
            record = self._record(key)
            config = record["config"]
            active = record["active_config"]
            stats = self._stats(record)
            audit = [{**{k: v for k, v in entry.items() if k != "snapshot"},
                      "snapshot_available": entry["type"] in ("publish", "restore") and
                      ("snapshot" in entry or entry["version"] == record["version"])} for entry in record["audit"]]
            return copy.deepcopy({
                **self._summary(record), "config": config, "active_config": active,
                "audience_settings": record["audience"],
                "stats": stats, "audit": audit,
                "release_review": self._release_review(record, stats),
                "rule_summary": build_rule_summary(config, self.kb),
                "active_summary": build_rule_summary(active, self.kb) if active else None,
                "changes": compute_config_diff(active, config) if active else [],
            })

    @staticmethod
    def _check_revision(record, revision):
        if type(revision) is not int or revision != record["revision"]:
            raise ValueError("活动已被更新，请刷新详情后重试")

    def prepare(self, data, key=None):
        with self.lock:
            record = self._record(key) if key else None
            config = copy.deepcopy(data.get("config"))
            if not isinstance(config, dict):
                raise ValueError("请先生成活动草稿，或填写有效的 JSON 配置")
            region = config.get("region")
            site = self.kb.get_site(region) if isinstance(region, str) else None
            if not site:
                raise ValueError("活动站点不在站点知识库中")
            config["region"] = site.region
            if record:
                if site.region != record["config"]["region"]:
                    raise ValueError("已保存活动的站点固定，请通过跨站点复用创建新活动")
                config["activity_id"] = record["config"]["activity_id"]
            name = data.get("name")
            if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
                raise ValueError("请输入 1 到 100 字的活动名称")
            audience = normalize_audience(data.get("audience", {"mode": "all"}))
            window = data.get("time_window")
            if window is not None:
                if not isinstance(window, dict) or not isinstance(window.get("timezone"), str):
                    raise ValueError("请设置开始时间、结束时间和时区")
                try:
                    zone = ZoneInfo(window["timezone"].strip())
                except (ValueError, ZoneInfoNotFoundError):
                    raise ValueError("请输入有效的 IANA 时区，例如 Europe/London") from None
                config["time_window"] = {
                    "start": local_timestamp(window.get("start"), zone),
                    "end": local_timestamp(window.get("end"), zone),
                    "timezone": zone.key,
                }
            validation = validate_activity_config(config, self.kb)
            if issue := self._site_name_issue(name.strip(), config["region"]):
                validation["errors"].insert(0, issue)
                validation["passed"] = False
            if validation["passed"]:
                try:
                    if isinstance(config.get("assumptions"), list):
                        config["assumptions"] = build_assumptions(config, "", config["assumptions"])
                    parse_runtime_config(config, force_reset_period_none=False)
                    json.dumps(config, allow_nan=False)
                except (TypeError, ValueError, OverflowError) as exc:
                    validation["errors"].append({"path": "$", "message": str(exc)})
                    validation["passed"] = False
            base = record and (record["active_config"] or record["config"])
            return {
                "name": name.strip(), "config": config, "audience": audience, "validation": validation,
                "rule_summary": build_rule_summary(config, self.kb) if validation["passed"] else "",
                "changes": compute_config_diff(base, config) if base else [],
            }

    def save(self, data):
        with self.lock:
            key = data.get("id")
            if key is not None and not isinstance(key, str):
                raise ValueError("活动 ID 不合法")
            original = self._record(key) if key else None
            if original:
                self._check_revision(original, data.get("revision"))
            prepared = self.prepare(data, key)
            if not prepared["validation"]["passed"]:
                raise ValueError("；".join(f"{issue['path']}：{issue['message']}" for issue in prepared["validation"]["errors"]))
            record = dict(original) if original else {
                "id": uuid.uuid4().hex[:16], "active_config": None, "active_audience": None,
                "enabled": False, "version": 0, "revision": 0, "audit": [], "runtime": None,
            }
            record.update(name=prepared["name"], config=prepared["config"], audience=prepared["audience"],
                          revision=record["revision"] + 1, updated_at=now())
            self._write(record)
            return self.detail(record["id"])

    def delete_draft(self, key, revision):
        with self.lock:
            record = self._record(key)
            self._check_revision(record, revision)
            if record["version"] or record["active_config"] is not None:
                raise ValueError("该活动有发布历史，请通过下线停止参与。")
            with self.db:
                self.db.execute("DELETE FROM activities WHERE id = ?", (key,))
            del self.records[key]

    def prepare_edit(self, key, revision, config):
        with self.lock:
            record = self._record(key)
            self._check_revision(record, revision)
            draft = self.prepare({"name": record["name"], "config": config, "audience": record["audience"]}, key)
            draft["changes"] = compute_config_diff(record["config"], draft["config"])
            if draft["validation"]["passed"]:
                draft["release_review"] = self._release_review({**record, "config": draft["config"]}, self._stats(record))
            return draft

    @staticmethod
    def _snapshot(record):
        return copy.deepcopy({"config": record["active_config"], "audience": record["active_audience"]})

    def _restore_plan(self, record, version, stats):
        if type(version) is not int or not 1 <= version < record["version"]:
            raise ValueError("请选择早于当前生效版本的历史版本")
        entry = next((entry for entry in record["audit"] if entry["version"] == version and
                      entry["type"] in ("publish", "restore")), None)
        if not entry or "snapshot" not in entry:
            raise ValueError("该历史记录缺少完整配置，无法恢复")
        draft = self.prepare({"name": record["name"], **entry["snapshot"]}, record["id"])
        candidate = {**record, "config": draft["config"], "audience": draft["audience"]}
        review = self._release_review(candidate, stats) if draft["validation"]["passed"] else {
            "status": self._status(record), "issues": list(draft["validation"]["errors"]), "audience_delta": None,
        }
        if self._pending(record):
            review["issues"].append({"path": "draft", "message": "该活动有待生效草稿，请先处理草稿"})
        if not self._pending(candidate):
            review["issues"].append({"path": "version", "message": "历史配置与当前生效配置相同，无需恢复"})
        if not record["enabled"]:
            review["status"] = "offline"
        return draft, review

    def preview_restore(self, key, version):
        with self.lock:
            record = self._record(key)
            draft, review = self._restore_plan(record, version, self._stats(record))
            return copy.deepcopy({**self._summary(record), "target_version": version, "changes": draft["changes"],
                                  "planned_time": draft["config"]["time_window"],
                                  "planned_audience": self._audience_summary(draft["audience"]),
                                  "release_review": review})

    def change_status(self, key, action, revision, allow_ended=False, *, target_version=None):
        with self.lock:
            current = self._record(key)
            self._check_revision(current, revision)
            record = dict(current)
            original_engine = self._engine(current) if current["active_config"] else None
            before = self._stats(current)
            engine = original_engine
            if action == "offline":
                if not record["enabled"]:
                    raise ValueError("当前活动已下线")
                record["enabled"] = False
            elif action in ("publish", "restore"):
                restoring = action == "restore"
                if restoring:
                    draft, review = self._restore_plan(current, target_version, before)
                    record.update(config=draft["config"], audience=draft["audience"])
                else:
                    if record["enabled"] and not self._pending(record):
                        raise ValueError("活动已上线，可先保存配置变更")
                    review = self._release_review(record, before, allow_ended)
                config = copy.deepcopy(record["config"])
                issues = review["issues"]
                if issues:
                    raise ValueError("；".join(issue["message"] for issue in issues))
                if original_engine:
                    engine = DrawEngine.from_checkpoint(current["active_config"], original_engine.checkpoint())
                    engine.hot_update(config, keep_retries=True)
                else:
                    engine = DrawEngine(config)
                record.update(active_config=config, active_audience=copy.deepcopy(record["audience"]),
                              enabled=current["enabled"] if restoring else True,
                              version=record["version"] + 1, runtime=engine.checkpoint())
            else:
                raise ValueError("请选择上线或下线")
            after = engine.stats()
            timestamp = now()
            entry = {
                "id": uuid.uuid4().hex[:12], "type": action, "at": timestamp, "version": record["version"],
                "before": before, "after": after, "status_before": self._status(current),
                "status_after": self._status(record),
                "changes": compute_config_diff(current["active_config"], record["active_config"]) if current["active_config"] else [],
                "audience_before": self._audience_summary(current["active_audience"]) if current["active_audience"] else None,
                "audience_after": self._audience_summary(record["active_audience"]),
                "audience_delta": audience_delta(current["active_audience"], record["active_audience"]),
            }
            history = record["audit"]
            if action in ("publish", "restore"):
                # Earlier releases only kept differences. Preserve the known active configuration before advancing.
                history = [{**old, "snapshot": self._snapshot(current)} if old["version"] == current["version"] and
                           old["type"] in ("publish", "restore") and "snapshot" not in old else old for old in history]
                entry["snapshot"] = self._snapshot(record)
            if action == "restore":
                entry["restored_from"] = target_version
            record.update(audit=[entry, *history], revision=record["revision"] + 1, updated_at=timestamp)
            self._write(record)
            self.engines[key] = engine
            return self.detail(key)

    def template(self, key, target):
        with self.lock:
            record = self._record(key)
            config = record["config"]
            site = self.kb.get_site(target) if target else None
            name = " ".join(record["name"].split())
            if site and site.region == config["region"]:
                base = record["active_config"] or config
                count = base.get("per_user_draws", (base.get("limits") or {}).get("per_user_draws"))
                return "\n".join([f"活动名称：{name[:84]} · 新节点", "消费者标题：", f"每人次数：{count}",
                                  "开始时间：", "结束时间："])
            source_site = self._site_in_name(name) or self.kb.get_site(config["region"])
            if site and source_site:
                name = name.removeprefix(source_site.name_zh).removesuffix(f" · {source_site.name_zh}")
                name = name.strip(" ·:：-—")
            name = f"{site.name_zh} · {name or '活动草稿'}" if site else f"{name[:84]} · 新站点"
            count = config.get("per_user_draws", (config.get("limits") or {}).get("per_user_draws"))
            window = config["time_window"]
            start = datetime.fromisoformat(window["start"]).replace(tzinfo=None).isoformat(sep=" ")
            end = datetime.fromisoformat(window["end"]).replace(tzinfo=None).isoformat(sep=" ")
            return "\n".join([f"活动名称：{name[:100]}", f"每人次数：{count}", f"开始时间：{start}", f"结束时间：{end}"])

    def clone(self, key, target, template):
        with self.lock:
            record = self._record(key)
            base = record["config"]
            site = self.kb.get_site(target)
            if not site:
                raise ValueError("请选择有效的目标站点")
            same_site = site.region == base["region"]
            fields = {}
            for line in template.splitlines():
                if line.strip():
                    label, separator, value = line.strip().partition("：")
                    if not separator:
                        label, separator, value = line.strip().partition(":")
                    if not separator or label.strip() in fields:
                        raise ValueError("请保留模板字段名，每行填写一项")
                    fields[label.strip()] = value.strip()
            required = ["活动名称", "每人次数", "开始时间", "结束时间"]
            if same_site:
                required.insert(1, "消费者标题")
            if set(fields) != set(required):
                raise ValueError("模板须包含以下字段：" + "、".join(required))
            if same_site:
                for label in required:
                    if not fields[label]:
                        raise ValueError(f"请填写{label}")
            try:
                count = int(fields["每人次数"])
            except ValueError:
                raise ValueError("每人次数须填写整数") from None
            if same_site:
                base = record["active_config"] or base
                config = copy.deepcopy(base)
                config["activity_id"] = f"{site.region.lower()}_{base['gameplay']}_{uuid.uuid4().hex[:12]}"
                locale = config["default_locale"]
                if not isinstance(config.get("copy"), dict):
                    config["copy"] = {}
                if not isinstance(config["copy"].get(locale), dict):
                    config["copy"][locale] = {}
                config["copy"][locale]["title"] = fields["消费者标题"]
                zone = base["time_window"]["timezone"]
                audience = record["active_audience"] or record["audience"]
            else:
                config = clone_config_to_site(base, self.kb, site.region, target_campaign_name=fields["活动名称"],
                                              preserve_rules=True)
                config["assumptions"] = [
                    {"path": "time_window.timezone", "value": site.default_timezone, "reason": "采用目标站点时区"},
                    {"path": "default_locale", "value": config["default_locale"], "reason": "采用目标站点的默认语言"},
                ]
                zone = site.default_timezone
                audience = {"mode": "all"}
            if not same_site or "per_user_draws" not in config:
                config["limits"]["per_user_draws"] = count
            if "per_user_draws" in config:
                config["per_user_draws"] = count
            proposal = self.prepare({"name": fields["活动名称"], "config": config, "audience": audience,
                                     "time_window": {"timezone": zone,
                                                     "start": fields["开始时间"], "end": fields["结束时间"]}})
            proposal["changes"] = compute_config_diff(base, proposal["config"])
            return proposal

    def public(self, key, user=None):
        with self.lock:
            record = self._record(key)
            if not record["active_config"]:
                raise KeyError("活动尚未上线")
            engine = self._engine(record)
            data = engine.get_public_activity() if user is None else engine.user_state(user)
            phase = self._status(record)
            if phase == "offline":
                data["activity_status"] = "offline"
            elif phase == "ended":
                data["activity_status"] = "ended"
            elif user and phase == "live" and not eligible(key, user, record["active_audience"]):
                data["activity_status"] = "ineligible"
            return data

    def participate(self, key, user, request_id=None, share=False):
        with self.lock:
            record = self._record(key)
            if not record["active_config"]:
                raise KeyError("活动尚未上线")
            engine = self._engine(record)
            if self._status(record) != "live":
                return 403, {"error": "activity_not_open", "message": "活动当前未开放"}
            if not eligible(key, user, record["active_audience"]):
                return 403, {"error": "audience_restricted", "message": "当前用户不在活动人群内"}
            if share:
                status, result = 200, engine.grant_share_bonus(user)
            else:
                status, result = engine.draw(user, request_id, scope_retry=True)
            if status == 200 and (not share or result["granted"]):
                try:
                    self._write(dict(record, runtime=engine.checkpoint()))
                except Exception:
                    self.engines.pop(key, None)
                    raise
            return status, result

