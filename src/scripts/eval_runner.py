"""Batch runner for 06_需求评测集/inputs.json producing eval_outputs/, ai_log/, and optional snapshots."""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from core.ai_config import AIConfigService  # noqa: E402
from core.draw_engine import DrawEngine  # noqa: E402
from core.ops_store import OpsStore  # noqa: E402
from core.site_kb import SiteKnowledgeBase  # noqa: E402


def write_json(path: str, obj: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description="Run O4 eval inputs through AIConfigService")
    ap.add_argument("--inputs", required=True, help="Path to 06_需求评测集/inputs.json")
    ap.add_argument("--out-dir", required=True, help="Output directory (creates eval_outputs/, ai_log/, stats_snapshots/)")
    ap.add_argument("--allow-fallback", action="store_true", help="Allow offline fallback when DEEPSEEK_API_KEY is unset")
    ap.add_argument("--with-snapshots", action="store_true", help="Generate stats_snapshots for in_progress M tasks")
    args = ap.parse_args()

    with open(args.inputs, encoding="utf-8-sig") as f:
        rows = json.load(f)

    kb = SiteKnowledgeBase(os.path.join(APP_DIR, "data"))
    ai = AIConfigService(kb)
    outputs_by_id = {}

    # Run G and X first, then M (which depend on G)
    ordered = [r for r in rows if not r["task_id"].startswith("M")] + [r for r in rows if r["task_id"].startswith("M")]
    for row in ordered:
        tid = row["task_id"]
        text = row["input_text"]
        mode = "generate"
        base_cfg = None
        base_tid = None
        if tid.startswith("M"):
            base_tid = row["base_task"]
            base_cfg = (outputs_by_id.get(base_tid) or {}).get("config")
            mode = "reuse" if ("复制" in text or "复用" in text) else "modify"

        print(f"Running {tid} ({mode})...")
        existing = os.path.join(args.out_dir, "eval_outputs", f"{tid}.json")
        if os.path.exists(existing):
            # 断点续跑：已生成的任务直接复用，避免重复调用模型
            with open(existing, encoding="utf-8") as f:
                outputs_by_id[tid] = json.load(f)
            print(f"  skip {tid} (already generated)")
            continue
        res = ai.run_prompt(
            task_id=tid,
            input_text=text,
            mode=mode,
            base_config=base_cfg,
            base_task=base_tid,
            allow_fallback=args.allow_fallback,
        )
        eval_out = res["eval_output"]
        ai_log = res["ai_log"]
        outputs_by_id[tid] = eval_out

        write_json(os.path.join(args.out_dir, "eval_outputs", f"{tid}.json"), eval_out)
        write_json(os.path.join(args.out_dir, "ai_log", f"{tid}.json"), ai_log)

        if args.with_snapshots and row.get("in_progress") and isinstance(base_cfg, dict) and isinstance(eval_out.get("config"), dict):
            tz_name = base_cfg["time_window"]["timezone"]
            now_local = datetime.now(ZoneInfo(tz_name))
            base_live = copy.deepcopy(base_cfg)
            base_live["time_window"] = {
                "start": (now_local - timedelta(hours=1)).replace(microsecond=0).isoformat(),
                "end": (now_local + timedelta(hours=6)).replace(microsecond=0).isoformat(),
                "timezone": tz_name,
            }
            eng = DrawEngine(base_live)
            store = OpsStore(eng, kb, base_live)
            for idx in range(120):
                eng.draw(f"snapshot_user_{idx:03d}")
            before_snap = {"task_id": tid, "taken_at": datetime.now(timezone.utc).astimezone().isoformat(), "stats": eng.stats()}
            next_live = copy.deepcopy(eval_out["config"])
            next_live["time_window"] = base_live["time_window"]
            store.confirm_draft(override_config=next_live, apply_mode="hot_update", note=f"Snapshot run {tid}")
            after_snap = {"task_id": tid, "taken_at": datetime.now(timezone.utc).astimezone().isoformat(), "stats": eng.stats()}
            write_json(os.path.join(args.out_dir, "stats_snapshots", f"{tid}_before.json"), before_snap)
            write_json(os.path.join(args.out_dir, "stats_snapshots", f"{tid}_after.json"), after_snap)

    print("Done! Outputs written to", args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
