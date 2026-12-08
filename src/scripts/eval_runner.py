"""Batch runner for 06_需求评测集/inputs.json producing eval_outputs/, ai_log/, and optional snapshots."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import sys
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

from core.ai_config import AIConfigService  # noqa: E402
from core.site_kb import SiteKnowledgeBase  # noqa: E402


def write_json(path: str, obj: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(obj, ensure_ascii=False, indent=2) + "\n")


def read_output(out_dir: str, task_id: str) -> dict:
    with open(os.path.join(out_dir, "eval_outputs", f"{task_id}.json"), encoding="utf-8") as f:
        return json.load(f)


def record_snapshots(rows: list, out_dir: str) -> None:
    from fastapi.testclient import TestClient
    from main import app

    def response_json(response):
        response.raise_for_status()
        return response.json()

    with TestClient(app) as client:
        for row in rows:
            if not row.get("in_progress"):
                continue
            task = row["task_id"]
            base = read_output(out_dir, row["base_task"]).get("config")
            updated = read_output(out_dir, task).get("config")
            if not isinstance(base, dict) or not isinstance(updated, dict):
                raise ValueError(f"{task}: valid base and modified configurations are required for snapshots")
            zone = ZoneInfo(base["time_window"]["timezone"])
            now = datetime.now(zone).replace(microsecond=0)
            window = {"start": (now - timedelta(hours=1)).isoformat(),
                      "end": (now + timedelta(hours=6)).isoformat(), "timezone": zone.key}
            response_json(client.post("/api/ops/confirm", json={
                "config": {**base, "time_window": window}, "apply_mode": "reset",
            }))
            for index in range(120):
                response_json(client.post("/api/draw", json={"user_id": f"snapshot_user_{index:03d}"}))
            before = response_json(client.get("/api/stats"))
            before_at = datetime.now(zone).isoformat()
            response_json(client.post("/api/ops/confirm", json={
                "config": {**updated, "time_window": window}, "apply_mode": "hot_update",
            }))
            after = response_json(client.get("/api/stats"))
            after_at = datetime.now(zone).isoformat()
            counters = ("total_draws", "unique_users")
            issued = lambda stats: {tier["prize_id"]: tier["issued"] for tier in stats["tiers"]}
            if (before["total_draws"] < 100 or any(before[key] != after[key] for key in counters)
                    or issued(before) != issued(after)):
                raise ValueError(f"{task}: hot update changed issued counts or participation totals")
            for label, stats, taken_at in (("before", before, before_at), ("after", after, after_at)):
                write_json(os.path.join(out_dir, "stats_snapshots", f"{task}_{label}.json"),
                           {"task_id": task, "taken_at": taken_at, "stats": stats})
            print(f"  {task} snapshots verified after {before['total_draws']} successful draws")


def main() -> int:
    ap = argparse.ArgumentParser(description="Run O4 eval inputs through AIConfigService")
    ap.add_argument("--inputs", required=True, help="Path to 06_需求评测集/inputs.json")
    ap.add_argument("--out-dir", required=True, help="Output directory (creates eval_outputs/, ai_log/, stats_snapshots/)")
    ap.add_argument("--allow-fallback", action="store_true", help="Allow offline fallback when DEEPSEEK_API_KEY is unset")
    ap.add_argument("--with-snapshots", action="store_true", help="Generate stats_snapshots for in_progress M tasks")
    ap.add_argument("--snapshots-only", action="store_true", help="Read existing eval_outputs and rerun snapshots")
    ap.add_argument("--workers", type=int, choices=range(1, 5), default=1, help="Concurrent independent evaluations")
    ap.add_argument("--replay-logs", metavar="DIR", help="Apply current program rules to genuine recorded model responses")
    args = ap.parse_args()

    with open(args.inputs, encoding="utf-8-sig") as f:
        rows = json.load(f)

    if args.snapshots_only:
        record_snapshots(rows, args.out_dir)
        return 0

    kb = SiteKnowledgeBase(os.path.join(APP_DIR, "data"))
    ai = AIConfigService(kb)
    outputs_by_id = {}

    def run_row(row):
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
            output = read_output(args.out_dir, tid)
            print(f"  skip {tid} (already generated)")
            return tid, output
        recorded_call = None
        if args.replay_logs:
            with open(os.path.join(args.replay_logs, f"{tid}.json"), encoding="utf-8") as f:
                recorded = json.load(f)
            calls = recorded.get("calls", [])
            if recorded.get("task_id") != tid or recorded.get("input_text") != text or len(calls) != 1:
                raise ValueError(f"{tid}: recorded log does not match the input or expected call count")
            recorded_call = calls[0]
        res = ai.run_prompt(
            task_id=tid,
            input_text=text,
            mode=mode,
            base_config=base_cfg,
            base_task=base_tid,
            allow_fallback=args.allow_fallback,
            recorded_call=recorded_call,
        )
        eval_out = res["eval_output"]
        ai_log = res["ai_log"]
        write_json(os.path.join(args.out_dir, "ai_log", f"{tid}.json"), ai_log)
        write_json(os.path.join(args.out_dir, "eval_outputs", f"{tid}.json"), eval_out)
        print(f"  {tid}: {eval_out['status']}")
        return tid, eval_out

    with ThreadPoolExecutor(max_workers=args.workers) as workers:
        for dependent in (False, True):
            batch = [row for row in rows if bool(row.get("base_task")) == dependent]
            outputs_by_id.update(workers.map(run_row, batch))

    if args.with_snapshots:
        record_snapshots(rows, args.out_dir)

    print("Done! Outputs written to", args.out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
