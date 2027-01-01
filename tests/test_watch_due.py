from __future__ import annotations

"""Isolated tests for watch_due.py dispatch rules (P2 from the 2026-09-05
runtime audit): daily/event_driven, weekly age, monthly day, quarterly flag,
and malformed-row robustness.  Runs against a temp ledger copy — never the
production watch-ledger."""

import json
import hashlib
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "watch_due.py"

WATCH = {
    "daily": {"watch_id": "W-D", "signal": "s", "check": "c", "trigger_action": "t",
              "frequency": "daily", "status": "open", "last_check": "2026-09-05"},
    "event": {"watch_id": "W-E", "signal": "s", "check": "c", "trigger_action": "t",
              "frequency": "event_driven", "status": "open", "last_check": "2026-09-05"},
    "weekly-fresh": {"watch_id": "W-WF", "signal": "s", "check": "c", "trigger_action": "t",
                     "frequency": "weekly", "status": "open", "last_check": "2026-09-04"},
    "weekly-stale": {"watch_id": "W-WS", "signal": "s", "check": "c", "trigger_action": "t",
                     "frequency": "weekly", "status": "open", "last_check": "2026-08-20"},
    "monthly-day1": {"watch_id": "W-M1", "signal": "s", "check": "c", "trigger_action": "t",
                     "frequency": "monthly", "status": "open", "last_check": "2026-08-31"},
    "monthly-mid": {"watch_id": "W-MM", "signal": "s", "check": "c", "trigger_action": "t",
                    "frequency": "monthly", "status": "open", "last_check": "2026-09-04"},
    "quarterly": {"watch_id": "W-Q", "signal": "s", "check": "c", "trigger_action": "t",
                  "frequency": "quarterly", "status": "open", "last_check": "2026-06-01"},
    "closed": {"watch_id": "W-C", "signal": "s", "check": "c", "trigger_action": "t",
               "frequency": "daily", "status": "triggered", "last_check": "2026-09-05"},
}


def _run(tmp_path: Path, rows: list[dict], *extra: str) -> dict:
    state_dir = tmp_path / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    ledger = state_dir / "watch-ledger.jsonl"
    ledger.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    runner = SCRIPT
    out = subprocess.run(
        [sys.executable, str(runner), "--today", "2026-09-06", *extra],
        capture_output=True, text=True, check=False,
        env={"AI_INFRA_ROOT": str(tmp_path), "PATH": "/usr/bin:/bin", "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def test_daily_and_event_driven_always_due(tmp_path):
    r = _run(tmp_path, list(WATCH.values()))
    due = {w["watch_id"] for w in r["due"]}
    assert {"W-D", "W-E"} <= due


def test_weekly_due_only_when_stale(tmp_path):
    r = _run(tmp_path, list(WATCH.values()))
    due = {w["watch_id"] for w in r["due"]}
    assert "W-WS" in due and "W-WF" not in due


def test_monthly_due_on_day1_or_32d_age(tmp_path):
    r = _run(tmp_path, list(WATCH.values()), )
    due = {w["watch_id"] for w in r["due"]}
    # today=09-06 (not day 1); W-M1 checked 08-31 → age 6d → not due
    assert "W-M1" not in due and "W-MM" not in due


def test_quarterly_requires_flag_and_age(tmp_path):
    r = _run(tmp_path, list(WATCH.values()))
    assert "W-Q" not in {w["watch_id"] for w in r["due"]}
    r2 = _run(tmp_path, list(WATCH.values()), "--quarterly")
    assert "W-Q" in {w["watch_id"] for w in r2["due"]}


def test_closed_watches_are_excluded(tmp_path):
    r = _run(tmp_path, list(WATCH.values()))
    assert "W-C" not in {w["watch_id"] for w in r["due"]}
    assert "W-C" not in {w["watch_id"] for w in r["skip"]}


def test_malformed_last_check_defaults_to_ancient(tmp_path):
    rows = [dict(WATCH["monthly-mid"], last_check="not-a-date")]
    r = _run(tmp_path, rows)
    # invalid date → treated as 2000-01-01 → age huge → monthly due by age
    assert "W-MM" in {w["watch_id"] for w in r["due"]}


def test_missing_ledger_reports_error_without_traceback(tmp_path):
    runner = SCRIPT
    out = subprocess.run(
        [sys.executable, str(runner), "--today", "2026-09-06"],
        capture_output=True, text=True, check=False,
        env={"AI_INFRA_ROOT": str(tmp_path), "PATH": "/usr/bin:/bin"},
    )
    assert out.returncode == 1
    assert "Traceback" not in out.stderr + out.stdout
    payload = json.loads(out.stdout)
    assert payload.get("error")


def test_checked_watch_registers_exact_hash_and_rejects_empty_evidence(tmp_path):
    """A real check can close its watch in a versioned authorized transaction."""
    script = tmp_path / "scripts" / "watch_due.py"
    script.parent.mkdir(parents=True)
    script.write_bytes(SCRIPT.read_bytes())
    (script.parent / "state_store.py").write_bytes((REPO / "scripts" / "state_store.py").read_bytes())
    ledger = tmp_path / "state" / "watch-ledger.jsonl"
    ledger.parent.mkdir()
    ledger.write_text(json.dumps({**WATCH["weekly-stale"], "outcome": "older check"}) + "\n")
    env = {**os.environ, "AI_INFRA_ROOT": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}
    base = [sys.executable, "-B", str(script), "--record-check", "W-WS",
            "--checked-on", "2026-09-06", "--outcome", "no new rule"]
    bad = subprocess.run(base + ["--evidence-ref", " "], env=env, capture_output=True, text=True)
    assert bad.returncode != 0
    assert "2026-08-20" in ledger.read_text()
    ok = subprocess.run(base + ["--evidence-ref", "https://example.org/official"],
                        env=env, capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert json.loads(ledger.read_text())["last_check"] == "2026-09-06"
    assert "https://example.org/official" in ledger.read_text()
    published = [json.loads(x) for x in (tmp_path / "state" / "publish-log.jsonl").read_text().splitlines()]
    row = [r for r in published if r.get("artifact") == "state/watch-ledger.jsonl"][-1]
    assert row["hash"] == "sha256:" + hashlib.sha256(ledger.read_bytes()).hexdigest()
