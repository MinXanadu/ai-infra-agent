"""Explicit offline import of the caller's own ledger. No automatic discovery or live requests."""
import argparse
import datetime as dt
import fcntl
import json
import os
import re
from pathlib import Path

import desk
from forecast_register import ID_PATTERN


def import_history(source, base, bindings):
    root = base.resolve() / "desk"
    if root == source.resolve():
        raise ValueError("Source and destination must differ")
    predictions = desk.rows(source, desk.PREDICTIONS)
    path = source / desk.OUTCOMES
    outcomes = desk.rows(source, desk.OUTCOMES) if path.exists() and path.stat().st_size else []
    witness = desk.first_verifiable_registration(source, predictions)
    index = {p["prediction_id"]: p for p in predictions}
    resolved = {o["prediction_id"]: o for o in outcomes}
    if len(index) != len(predictions) or len(resolved) != len(outcomes):
        raise ValueError("Ambiguous prediction history")
    existing = {p["prediction_id"] for p in desk.rows(root, desk.PREDICTIONS)}
    planned = []
    for key, binding in bindings.items():
        if not ID_PATTERN.fullmatch(key) or key not in index or key in existing:
            raise ValueError("Unknown or duplicate forecast")
        p = index[key]
        if (not witness.get(key) or not desk.timestamp(p["registered_at"]) <=
                desk.timestamp(witness[key]) < desk.timestamp(p["deadline"])):
            raise ValueError("No verified pre-deadline registration")
        if p["kind"] != "binary" or p["operator"] not in desk.OPS:
            raise ValueError("Unsupported prediction")
        domain = desk.text_field(binding, "domain").lower()
        period = desk.text_field(binding, "period")
        if not re.fullmatch("[a-z0-9.-]+", domain) or any(
                p.get(k, v) != v for k, v in (("domain", domain), ("period", period))):
            raise ValueError("Invalid or incompatible source mapping")
        planned.append((root / "imports" / (key + ".json"),
                        dict(prediction=p, first_seen=witness[key], source_hash=desk.digest(p),
                             domain=domain, period=period, outcome=resolved.get(key))))
    for dest, payload in planned:
        if dest.exists():
            if desk.checked(root, dest) != payload:
                raise ValueError("Existing history differs")
        else:
            desk.put(root, dest, payload)
    return len(planned)


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, required=True)
    cli.add_argument("--bindings", type=Path, required=True)
    cli.add_argument("--directory", type=Path, default=Path(__file__).resolve().parents[1] / "local/reports")
    args = cli.parse_args()
    args.directory.mkdir(parents=True, exist_ok=True)
    with (args.directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps({"verified": import_history(args.source, args.directory, desk.get(args.bindings))}))
