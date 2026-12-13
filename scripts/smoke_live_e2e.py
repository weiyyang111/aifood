#!/usr/bin/env python3
"""Live HTTP end-to-end smoke test spawning a real Uvicorn server against local SQLite DB."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

import httpx

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
HOST = "127.0.0.1"
PORT = 8019
BASE_URL = f"http://{HOST}:{PORT}"


def _wait_for_health(client: httpx.Client, timeout_sec: float = 20.0) -> None:
    deadline = time.monotonic() + timeout_sec
    last_err = ""
    while time.monotonic() < deadline:
        try:
            r = client.get(f"{BASE_URL}/health")
            if r.status_code == 200 and r.json().get("code") == 0:
                return
        except Exception as exc:
            last_err = str(exc)
        time.sleep(0.3)
    raise RuntimeError(f"Uvicorn server failed to become healthy within {timeout_sec}s: {last_err}")


def _assert_ok(resp: httpx.Response, label: str) -> dict:
    if resp.status_code != 200:
        raise AssertionError(f"{label} HTTP {resp.status_code}: {resp.text}")
    if "X-Request-ID" not in resp.headers:
        raise AssertionError(f"{label} missing X-Request-ID header")
    body = resp.json()
    if body.get("code") != 0:
        raise AssertionError(f"{label} unexpected business code: {body}")
    return body["data"]


def run_smoke() -> int:
    # Ensure local SQLite DB is seeded before spawning server
    subprocess.run(
        [sys.executable, "-m", "app.scripts.seed_kb"],
        cwd=str(BACKEND_DIR),
        check=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    env = os.environ.copy()
    env["LLM_API_KEY"] = ""
    env["LLM_BASE_URL"] = ""
    env["REDIS_REQUIRED"] = "false"

    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            HOST,
            "--port",
            str(PORT),
            "--log-level",
            "warning",
        ],
        cwd=str(BACKEND_DIR),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    try:
        with httpx.Client(timeout=10.0) as client:
            _wait_for_health(client)
            t0 = time.perf_counter()

            # 1. Auth login
            login_data = _assert_ok(
                client.post(f"{BASE_URL}/api/v1/auth/wx-login", json={"code": f"smoke_{uuid4().hex[:8]}"}),
                "wx-login",
            )
            headers = {"Authorization": f"Bearer {login_data['access_token']}"}

            # 2. Preferences update
            _assert_ok(
                client.put(
                    f"{BASE_URL}/api/v1/users/me/preferences",
                    json={"default_servings": 3, "default_stove_count": 2, "allergen_tags": ["peanut"]},
                    headers=headers,
                ),
                "update-preferences",
            )

            # 3. Ingredient suggest & detail
            sug = _assert_ok(client.get(f"{BASE_URL}/api/v1/ingredients/suggest?q=xhs"), "suggest-xhs")
            xhs_id = sug["items"][0]["id"]
            _assert_ok(client.get(f"{BASE_URL}/api/v1/ingredients/{xhs_id}"), "ingredient-detail")

            # Gather common ingredients for recommendation
            quick_ids = [item["id"] for item in sug["quick_pills"][:5]]
            if not quick_ids:
                quick_ids = [xhs_id]

            # 4. Recommend by ingredients (3 plans)
            rec_data = _assert_ok(
                client.post(
                    f"{BASE_URL}/api/v1/meals/recommend-by-ingredients",
                    json={"ingredient_ids": quick_ids, "servings": 3, "stove_count": 2},
                    headers=headers,
                ),
                "recommend-by-ingredients",
            )
            if len(rec_data["plans"]) != 3:
                raise AssertionError(f"Expected 3 plans, got {len(rec_data['plans'])}")
            plan_id = rec_data["meal_plan_id"]
            chosen_recipe_ids = [r["recipe_id"] for r in rec_data["plans"][0]["recipes"]]

            # 5. Cooking schedule (dual-stove parallel timeline)
            sch_data = _assert_ok(
                client.post(
                    f"{BASE_URL}/api/v1/meals/{plan_id}/cooking-schedule",
                    json={
                        "plan_key": "direct_make",
                        "recipe_ids": chosen_recipe_ids,
                        "appliances": {"stove_count": 2, "has_rice_cooker": True, "cook_rice": True},
                    },
                    headers=headers,
                ),
                "cooking-schedule",
            )
            if not sch_data["timeline_steps"]:
                raise AssertionError("Empty timeline_steps")

            # 6. Recipe detail & Q&A
            first_rid = chosen_recipe_ids[0]
            _assert_ok(client.get(f"{BASE_URL}/api/v1/recipes/{first_rid}?servings=4"), "recipe-detail")
            _assert_ok(
                client.post(f"{BASE_URL}/api/v1/recipes/{first_rid}/ask", json={"action": "how_better"}, headers=headers),
                "recipe-ask",
            )

            # 7. Science articles (42 approved visible)
            sci_list = _assert_ok(client.get(f"{BASE_URL}/api/v1/science/articles?page_size=100"), "science-list")
            if sci_list["total"] != 42:
                raise AssertionError(f"Expected 42 approved articles, got {sci_list['total']}")

            # 8. Toolbox formulas & substitutions
            fm = _assert_ok(client.get(f"{BASE_URL}/api/v1/tools/formulas"), "tools-formulas")
            if len(fm["items"]) != 15:
                raise AssertionError(f"Expected 15 formulas, got {len(fm['items'])}")
            _assert_ok(client.get(f"{BASE_URL}/api/v1/tools/substitutions?q=料酒"), "tools-subs")

            # 9. Feedback & analytics
            _assert_ok(
                client.post(
                    f"{BASE_URL}/api/v1/feedbacks",
                    json={"meal_plan_id": plan_id, "recipe_id": first_rid, "rating_tag": "loved", "actual_minutes": 18},
                    headers=headers,
                ),
                "feedback-create",
            )
            _assert_ok(
                client.post(
                    f"{BASE_URL}/api/v1/analytics/events",
                    json={"events": [{"session_id": "smoke_sess", "event_name": "smoke_e2e_ok", "event_props": {}}]},
                    headers=headers,
                ),
                "analytics-batch",
            )

            elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
            print(f"[SMOKE PASS] Full 12-step live HTTP E2E flow passed against Uvicorn on {BASE_URL} in {elapsed_ms} ms.")
            return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(run_smoke())
