"""Concurrent draw checks against a fresh, local-only activity service."""

import argparse
import asyncio
import json
import math
import os
import socket
import subprocess
import sys
import tempfile
import time
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx


SRC = Path(__file__).resolve().parents[1]
CATALOG = "/api/ops/catalog"
TEST_PRIZE = "T1_LOAD_TEST"


@contextmanager
def isolated_service():
    with socket.socket() as reservation:
        reservation.bind(("127.0.0.1", 0))
        port = reservation.getsockname()[1]
    base = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory() as directory:
        env = os.environ.copy()
        for name in ("DEEPSEEK_API_KEY", "O4_RESET_TOKEN", "O4_CONFIG_PATH"):
            env.pop(name, None)
        env.update(PORT=str(port), O4_ACTIVITY_STORE=str(Path(directory) / "load-test.sqlite3"))
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        with (Path(directory) / "service.log").open("w+", encoding="utf-8") as log:
            server = subprocess.Popen([sys.executable, "main.py"], cwd=SRC, env=env, creationflags=flags,
                                      stdout=log, stderr=subprocess.STDOUT)
            try:
                with httpx.Client(base_url=base, timeout=10, trust_env=False) as client:
                    for _ in range(80):
                        if server.poll() is not None:
                            break
                        try:
                            ready = client.get("/health", timeout=0.25).is_success
                        except httpx.TransportError:
                            ready = False
                        if ready:
                            yield base, client
                            return
                        time.sleep(0.1)
                    log.seek(0)
                    raise RuntimeError("Isolated service did not start.\n" + log.read())
            finally:
                if server.poll() is None:
                    server.terminate()
                    try:
                        server.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait()


def make_activity(client, name, draws, stock):
    config = json.loads((SRC / "data/default_config.json").read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    config.update(activity_id=name, assumptions=[], gameplay_rules={})
    config["time_window"] = {
        "start": (now - timedelta(hours=1)).isoformat(),
        "end": (now + timedelta(hours=3)).isoformat(),
        "timezone": "Etc/UTC",
    }
    config["limits"].update(per_user_draws=draws, per_user_wins=1, reset_period="none")
    config["tiers"] = [{"prize_id": TEST_PRIZE, "probability": 1.0, "stock_total": stock,
                        "reward": {"type": "coupon", "value": 10, "currency": "GBP"}}]
    draft = client.post(CATALOG, json={"name": name, "config": config}).raise_for_status().json()
    key = draft["id"]
    client.post(f"{CATALOG}/{key}/status", json={"action": "publish", "revision": draft["revision"]}).raise_for_status()
    return key


async def send_burst(base, key, requests):
    gate = asyncio.Event()
    limits = httpx.Limits(max_connections=len(requests), max_keepalive_connections=len(requests))
    async with httpx.AsyncClient(base_url=base, limits=limits, timeout=15, trust_env=False) as client:
        async def draw(user, request_id):
            await gate.wait()
            started = time.perf_counter()
            try:
                response = await client.post(f"/api/play/{key}/draw", json={"user_id": user, "request_id": request_id})
                return response.status_code, response.json(), (time.perf_counter() - started) * 1000
            except (httpx.TransportError, ValueError):
                return 0, {}, (time.perf_counter() - started) * 1000

        tasks = [asyncio.create_task(draw(user, req)) for user, req in requests]
        await asyncio.sleep(0)
        gate.set()
        return await asyncio.gather(*tasks)


def run_scenario(base, client, name, requests, draws, stock, expected):
    key = make_activity(client, name, draws, stock)
    results = asyncio.run(send_burst(base, key, requests))
    final = client.get(f"{CATALOG}/{key}").raise_for_status().json()
    codes = Counter(code for code, _, _ in results)
    timings = sorted(ms for _, _, ms in results)
    persisted = (final["total_draws"], final["unique_users"], final["issued"])
    accepted = {request: body for request, (code, body, _) in zip(requests, results, strict=True) if code == 200}
    consistent = (len(accepted), len({user for user, _ in accepted}),
                  sum(body.get("prize_id") == TEST_PRIZE for body in accepted.values())) == persisted
    identical_replies = all(code != 200 or body == accepted[request]
                            for request, (code, body, _) in zip(requests, results, strict=True))
    limits_enforced = all(code != 429 or body.get("error") == "no_chances_left" for code, body, _ in results)
    expected_ok, expected_limited, expected_totals = expected
    passed = (codes[200] == expected_ok and codes[429] == expected_limited and sum(codes.values()) == expected_ok + expected_limited
              and persisted == expected_totals and consistent and identical_replies and limits_enforced)
    return {"scenario": name, "requests": len(requests), "http": dict(sorted(codes.items())),
            "p95_ms": round(timings[math.ceil(len(timings) * 0.95) - 1], 1), "max_ms": round(timings[-1], 1),
            "draws": persisted[0], "users": persisted[1], "issued": persisted[2], "stock": stock, "passed": passed}


def run_suite(base, client, levels):
    reports = []
    for count in levels:
        requests = [(f"load-user-{index}", f"request-{index}") for index in range(count)]
        report = run_scenario(base, client, f"stock_{count}", requests, draws=1, stock=17,
                              expected=(count, 0, (count, count, min(count, 17))))
        reports.append(report)
        print(json.dumps(report), flush=True)
    for name, requests, expected in (
        ("same_user_multiple_clicks", [("same-user", f"request-{index}") for index in range(64)], (3, 61, (3, 1, 1))),
        ("same_request_retries", [("same-user", "same-request")] * 64, (64, 0, (1, 1, 1))),
    ):
        report = run_scenario(base, client, name, requests, draws=3, stock=17, expected=expected)
        reports.append(report)
        print(json.dumps(report), flush=True)
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--users", nargs="+", type=int, default=[64, 128, 256, 512], help="Burst sizes for separate activities")
    parser.add_argument("--out", type=Path, help="Optional JSON evidence path")
    args = parser.parse_args()
    if any(count < 1 for count in args.users):
        parser.error("each burst size must be positive")
    with isolated_service() as (base, client):
        reports = run_suite(base, client, args.users)
    summary = {"passed": all(report["passed"] for report in reports), "reports": reports}
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
