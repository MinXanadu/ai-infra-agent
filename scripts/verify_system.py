"""Check the offline research workspace without writing data or contacting services."""
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]


def verify(root):
    from research_cycle import run_portfolio, review_history
    from datetime import date

    for rel in ("state/watch-ledger.jsonl", "state/alert-ledger.jsonl",
                "data/jsonl/predictions.jsonl", "data/jsonl/prediction-outcomes.jsonl"):
        for line in (root / rel).read_text(encoding="utf-8").splitlines():
            if line.strip() and not isinstance(json.loads(line), dict):
                raise ValueError("Expected JSON objects in " + rel)
    report = run_portfolio(root)
    for row in report["results"]:
        if row["status"] != "analyzed":
            raise ValueError(f"{row['case_id']} / {row.get('reason')}")
    history = review_history(root, {}, date.today().isoformat())
    versions = {(row["case_id"], row["version"]) for row in history["results"]}
    for row in report["results"]:
        if (row["case_id"], row["version"]) not in versions:
            raise ValueError("Missing archived version for " + row["case_id"])
    return {"integrity": "PASS", "case_count": report["case_count"],
            "input_hash": report["input_hash"], "versions": len(versions)}


if __name__ == "__main__":
    try:
        if sys.version_info < (3, 11):
            raise ValueError("Use Python 3.11 or newer")
        print(json.dumps(verify(ROOT)))
    except (ValueError, OSError, TypeError, KeyError, IndexError, ImportError) as exc:
        print(json.dumps({"integrity": "FAIL", "reason": str(exc)}))
        sys.exit(1)
