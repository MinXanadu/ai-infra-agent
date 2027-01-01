"""Isolated operational forecast registration tests; never write production state."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def stage(tmp_path):
    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "forecast_register.py").write_bytes((ROOT / "scripts/forecast_register.py").read_bytes())
    (scripts / "state_store.py").write_bytes((ROOT / "scripts/state_store.py").read_bytes())
    data = tmp_path / "data/jsonl"
    data.mkdir(parents=True)
    for name in ("predictions.jsonl", "prediction-outcomes.jsonl"):
        (data / name).write_text("")
    (tmp_path / "state").mkdir()
    return scripts / "forecast_register.py"


def run(tmp_path, script, mode, payload):
    inp = tmp_path / "input.json"
    inp.write_text(json.dumps(payload, ensure_ascii=False))
    return subprocess.run([sys.executable, "-B", str(script), mode, str(inp)],
                          env={**os.environ, "AI_INFRA_ROOT": str(tmp_path),
                               "PYTHONDONTWRITEBYTECODE": "1"},
                          capture_output=True, text=True)


def latest_hash(tmp_path, name):
    target = tmp_path / "data/jsonl" / name
    rows = [json.loads(x) for x in (tmp_path / "state/publish-log.jsonl").read_text().splitlines()]
    publication = [r for r in rows if r.get("artifact") == f"data/jsonl/{name}"][-1]
    assert publication["hash"] == "sha256:" + hashlib.sha256(target.read_bytes()).hexdigest()


def test_register_mints_time_and_publishes_hash(tmp_path):
    script = stage(tmp_path)
    now = dt.datetime.now(dt.timezone.utc)
    payload = {
        "prediction_id": "P-TEST-01", "kind": "binary", "entity": "Example",
        "question": "Will an official announcement occur?", "metric": "announcement",
        "unit": "boolean", "operator": ">=", "threshold": 1,
        "deadline": (now + dt.timedelta(days=1)).isoformat(),
        "probability": 0.7, "baseline_probability": 0.5,
        "baseline_method": "constant base rate", "probability_origin": "analyst subjective",
        "evidence": ["https://example.org/official"],
        "resolution_policy": "official statement only", "falsifier": "no statement",
    }
    bad = run(tmp_path, script, "--register", {**payload, "registered_at": "2020-01-01T00:00:00+00:00"})
    assert bad.returncode != 0
    assert not (tmp_path / "data/jsonl/predictions.jsonl").read_text()
    good = run(tmp_path, script, "--register", payload)
    assert good.returncode == 0, good.stdout + good.stderr
    row = json.loads((tmp_path / "data/jsonl/predictions.jsonl").read_text())
    assert dt.datetime.fromisoformat(row["registered_at"]) >= now
    latest_hash(tmp_path, "predictions.jsonl")
    duplicate = run(tmp_path, script, "--register", payload)
    assert duplicate.returncode != 0
    assert len((tmp_path / "data/jsonl/predictions.jsonl").read_text().splitlines()) == 1


def test_resolve_requires_expired_deadline_and_evidence(tmp_path):
    script = stage(tmp_path)
    now = dt.datetime.now(dt.timezone.utc)
    original = {"prediction_id": "P-TEST-OLD", "deadline": (now - dt.timedelta(days=1)).isoformat(),
                "registered_at": (now - dt.timedelta(days=3)).isoformat()}
    (tmp_path / "data/jsonl/predictions.jsonl").write_text(json.dumps(original) + "\n")
    outcome = {"prediction_id": "P-TEST-OLD", "outcome": True,
               "evidence": ["https://example.org/result"]}
    bad = run(tmp_path, script, "--resolve", {**outcome, "evidence": []})
    assert bad.returncode != 0
    assert not (tmp_path / "data/jsonl/prediction-outcomes.jsonl").read_text()
    good = run(tmp_path, script, "--resolve", outcome)
    assert good.returncode == 0, good.stdout + good.stderr
    row = json.loads((tmp_path / "data/jsonl/prediction-outcomes.jsonl").read_text())
    assert row["outcome"] is True and dt.datetime.fromisoformat(row["resolved_at"]) >= now
    latest_hash(tmp_path, "prediction-outcomes.jsonl")
