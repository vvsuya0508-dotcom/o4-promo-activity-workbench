"""Knowledge base loader for sites.csv, catalog.csv, 2026 campaign calendar, and style matching."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

# 2026 commercial campaign dates from config_schema.md 1.5.5
CAMPAIGN_2026_DATES = {
    "双 11": ("2026-11-11", "2026-11-11"),
    "双11": ("2026-11-11", "2026-11-11"),
    "黑五": ("2026-11-27", "2026-11-30"),
    "黑色星期五": ("2026-11-27", "2026-11-30"),
    "网一": ("2026-11-30", "2026-11-30"),
    "双 12": ("2026-12-12", "2026-12-12"),
    "双12": ("2026-12-12", "2026-12-12"),
    "年末大促": ("2026-11-20", "2026-12-05"),
    "新年倒计时": ("2026-12-26", "2026-12-31"),
    "年中清仓": ("2026-06-15", "2026-06-21"),
    "周年庆": ("2026-12-01", "2026-12-07"),
    "会员日": ("2026-12-08", "2026-12-10"),
    "返校季": ("2026-08-10", "2026-08-20"),
}

STANDARD_GAMEPLAYS = {
    "wheel": "转盘",
    "scratch": "刮刮卡",
    "checkin": "签到",
    "group_buy": "拼团",
    "quiz": "测试导购",
    "mystery_box": "盲盒",
    "calendar": "倒数日历",
    "assist": "好友助力",
}


@dataclass(frozen=True)
class SiteInfo:
    region: str
    name_zh: str
    currency: str
    main_locale: str
    locales: List[str]
    default_timezone: str
    multi_timezone: bool
    aliases: List[str]


class SiteKnowledgeBase:
    """In-memory index of regional sites and fictional product catalog."""

    def __init__(self, data_dir: str = DATA_DIR) -> None:
        self.data_dir = data_dir
        self.sites: Dict[str, SiteInfo] = {}
        self.alias_to_region: Dict[str, str] = {}
        self.catalog: List[Dict[str, Any]] = []
        self._load_sites()
        self._load_catalog()

    def _load_sites(self) -> None:
        path = os.path.join(self.data_dir, "sites.csv")
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                region = row["region"].strip().upper()
                aliases = [a.strip().upper() for a in (row.get("aliases") or "").split("|") if a.strip()]
                locales = [x.strip() for x in (row.get("locales") or "").split("|") if x.strip()]
                info = SiteInfo(
                    region=region,
                    name_zh=row["name_zh"].strip(),
                    currency=row["currency"].strip().upper(),
                    main_locale=row["main_locale"].strip(),
                    locales=locales,
                    default_timezone=row["default_timezone"].strip(),
                    multi_timezone=row.get("multi_timezone", "").strip().lower() == "true",
                    aliases=aliases,
                )
                self.sites[region] = info
                self.alias_to_region[region] = region
                self.alias_to_region[info.name_zh] = region
                self.alias_to_region[info.name_zh.rstrip("站")] = region
                for alias in aliases:
                    self.alias_to_region[alias] = region
        # Extra common Chinese names referenced in prompts
        self.alias_to_region.setdefault("中东", "MENA")
        self.alias_to_region.setdefault("中东站", "MENA")
        self.alias_to_region.setdefault("中东与北非", "MENA")
        self.alias_to_region.setdefault("沙特", "SA")
        self.alias_to_region.setdefault("沙特站", "SA")
        self.alias_to_region.setdefault("印尼", "ID")
        self.alias_to_region.setdefault("印尼站", "ID")
        self.alias_to_region.setdefault("阿联酋", "AE")

    def _load_catalog(self) -> None:
        path = os.path.join(self.data_dir, "catalog.csv")
        with open(path, encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                tags = [t.strip() for t in (row.get("tags") or "").split("|") if t.strip()]
                self.catalog.append({
                    "item_id": row["item_id"].strip(),
                    "name_zh": row["name_zh"].strip(),
                    "name_en": row["name_en"].strip(),
                    "category": row["category"].strip(),
                    "price_usd": float(row["price_usd"]),
                    "orig_price_usd": float(row["orig_price_usd"]),
                    "color": row["color"].strip(),
                    "image_placeholder": row["image_placeholder"].strip(),
                    "tags": tags,
                    "rating": float(row["rating"]),
                })

    def get_site(self, region_or_name: str) -> Optional[SiteInfo]:
        if not region_or_name:
            return None
        key = region_or_name.strip()
        canonical = self.alias_to_region.get(key) or self.alias_to_region.get(key.upper())
        return self.sites.get(canonical) if canonical else None

    def format_sites_prompt_table(self) -> str:
        lines = ["region | 中文名 | currency | main_locale | locales | default_timezone | multi_timezone | aliases"]
        for s in self.sites.values():
            lines.append(
                f"{s.region} | {s.name_zh} | {s.currency} | {s.main_locale} | "
                f"{'|'.join(s.locales)} | {s.default_timezone} | {str(s.multi_timezone).lower()} | {'|'.join(s.aliases)}"
            )
        return "\n".join(lines)

    def format_iso_with_tz(self, date_str: str, time_str: str, tz_name: str) -> str:
        """Compute exact RFC-3339 timestamp with true IANA UTC offset (DST-aware)."""
        dt_naive = datetime.fromisoformat(f"{date_str}T{time_str}")
        dt_aware = dt_naive.replace(tzinfo=ZoneInfo(tz_name))
        return dt_aware.isoformat()

    def match_catalog_items(
        self,
        occasion: str = "party",
        palette: str = "neutral",
        vibe: str = "chic",
        limit: int = 3,
    ) -> List[Dict[str, Any]]:
        """Score and select real catalog.csv items tailored to the user's quiz selections."""
        occasion_tags = {
            "party": {"派对", "节日", "约会", "氛围", "夜晚", "质感"},
            "work": {"通勤", "商务休闲", "显瘦", "百搭", "收纳", "书房"},
            "cozy": {"居家", "舒适", "秋冬", "客厅", "卧室", "焕新"},
            "travel": {"度假", "出行", "海边", "便携", "户外", "运动"},
        }.get(occasion, {"百搭", "大促爆款"})

        palette_colors = {
            "neutral": {"燕麦色", "象牙白", "浅灰", "黑色"},
            "rich": {"酒红", "墨绿", "藏青"},
            "pastel": {"浅粉", "薰衣草紫", "雾霾蓝"},
            "warm": {"焦糖", "芥末黄"},
        }.get(palette, set())

        vibe_categories = {
            "apparel": {"女装", "男装", "鞋履", "箱包配饰"},
            "home": {"家纺", "家居收纳", "厨房餐具", "家居装饰"},
            "active": {"运动户外", "鞋履", "箱包配饰"},
            "gift": {"箱包配饰", "家居装饰", "家纺", "女装"},
        }.get(vibe, set())

        scored = []
        for item in self.catalog:
            score = item["rating"] * 0.5
            tag_set = set(item["tags"])
            score += len(tag_set & occasion_tags) * 3.0
            if item["color"] in palette_colors:
                score += 2.5
            if item["category"] in vibe_categories:
                score += 2.0
            if item["price_usd"] < item["orig_price_usd"]:
                score += 0.8
            scored.append((score, item))

        scored.sort(key=lambda pair: (-pair[0], pair[1]["item_id"]))
        picked: List[Dict[str, Any]] = []
        used_cats = set()
        # Prefer category variety first, then highest score
        for _, item in scored:
            if item["category"] not in used_cats:
                picked.append(item)
                used_cats.add(item["category"])
            if len(picked) >= limit:
                return picked
        for _, item in scored:
            if item not in picked:
                picked.append(item)
            if len(picked) >= limit:
                break
        return picked
