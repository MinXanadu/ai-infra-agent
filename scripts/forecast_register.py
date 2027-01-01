#!/usr/bin/env python3
"""Authorized, versioned registration of binary forecasts and their outcomes.

The CLI mints registration/adjudication timestamps itself; source truth still
requires analyst verification. Never create or resolve forecasts from this
script merely because a deadline passed or a search returned no result.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
from pathlib import Path

from state_store import run

ROOT = Path(os.environ.get("AI_INFRA_ROOT", Path(__file__).resolve().parents[1]))
PREDICTIONS = Path("data/jsonl/predictions.jsonl")
OUTCOMES = Path("data/jsonl/prediction-outcomes.jsonl")
ID_PATTERN = re.compile(r"^P-[A-Z0-9][A-Z0-9-]{2,}$")


def timestamp(text: str) -> dt.datetime:
    value = dt.datetime.fromisoformat(text)
    if value.tzinfo is None:
        raise ValueError("a timezone-aware deadline is required")
    return value


def nonempty_list(row: dict, key: str) -> None:
    value = row.get(key)
    if not isinstance(value, list) or not value or any(not isinstance(v, str) or not v.strip() for v in value):
        raise ValueError(f"nonempty {key} references required")


def prepare_prediction(row: dict, now: dt.datetime) -> dict:
    if "registered_at" in row or "outcome" in row or "resolved_at" in row:
        raise ValueError("registration timestamp and outcome may not be provided by the caller")
    key = row.get("prediction_id")
    if not isinstance(key, str) or not ID_PATTERN.fullmatch(key):
        raise ValueError("invalid prediction_id")
    if row.get("kind") != "binary":
        raise ValueError("only binary predictions supported")
    for field in ("entity", "question", "metric", "unit", "baseline_method",
                  "probability_origin", "resolution_policy", "falsifier"):
        if not isinstance(row.get(field), str) or not row[field].strip():
            raise ValueError(f"nonempty {field} is required")
    if row.get("operator") not in (">=", "<=", ">", "<", "=="):
        raise ValueError("invalid operator")
    if type(row.get("threshold")) not in (int, float) or not math.isfinite(row["threshold"]):
        raise ValueError("numeric threshold required")
    for field in ("probability", "baseline_probability"):
        value = row.get(field)
        if type(value) not in (int, float) or not math.isfinite(value) or not 0 <= value <= 1:
            raise ValueError(f"invalid {field}")
    nonempty_list(row, "evidence")
    if timestamp(row["deadline"]) <= now:
        raise ValueError("deadline must be after registration")
    return {**row, "registered_at": now.isoformat(), "status": "registered",
            "outcome": None, "revision_of": row.get("revision_of")}


def prepare_outcome(row: dict, predictions: list[dict], outcomes: list[dict], now: dt.datetime) -> dict:
    if "resolved_at" in row:
        raise ValueError("resolution timestamp may not be provided by the caller")
    key = row.get("prediction_id")
    if type(row.get("outcome")) is not bool:
        raise ValueError("the outcome must be explicitly True or False; absence is unknown")
    nonempty_list(row, "evidence")
    if key in {r.get("prediction_id") for r in outcomes}:
        raise ValueError("outcome already registered; retain original adjudication")
    matches = [p for p in predictions if p.get("prediction_id") == key]
    if len(matches) != 1:
        raise ValueError("prediction must exist exactly once")
    if timestamp(matches[0]["deadline"]) > now:
        raise ValueError("premature resolution")
    return {**row, "resolved_at": now.isoformat()}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--register", type=Path, help="analyst-adjudicated prediction JSON")
    choice.add_argument("--resolve", type=Path, help="verified outcome JSON")
    args = parser.parse_args()
    try:
        payload = json.loads((args.register or args.resolve).read_text(encoding="utf-8"))
        if not isinstance(payload, dict):
            raise ValueError("input must be a JSON object")
        now = dt.datetime.now(dt.timezone.utc)
        if args.register:
            prepared = prepare_prediction(payload, now)
            target = PREDICTIONS
            label = "forecast-register"
        else:
            target = OUTCOMES
            label = "forecast-resolve"
        with run(label).commit([target]) as store:
            predictions = [json.loads(x) for x in (ROOT / PREDICTIONS).read_text().splitlines() if x.strip()]
            outcomes = [json.loads(x) for x in (ROOT / OUTCOMES).read_text().splitlines() if x.strip()]
            if args.register:
                if prepared["prediction_id"] in {p.get("prediction_id") for p in predictions}:
                    raise ValueError("duplicate prediction_id")
                if prepared.get("revision_of") and prepared["revision_of"] not in {p.get("prediction_id") for p in predictions}:
                    raise ValueError("revision_of must point to an existing prediction")
                rows = predictions + [prepared]
            else:
                prepared = prepare_outcome(payload, predictions, outcomes, now)
                rows = outcomes + [prepared]
            store.write_jsonl(target, rows)
        print(json.dumps({"ok": True, "prediction_id": prepared["prediction_id"],
                          "artifact": str(target)}, ensure_ascii=False))
        return 0
    except (ValueError, KeyError, OSError, TypeError, PermissionError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
