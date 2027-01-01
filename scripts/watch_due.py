# -*- coding: utf-8 -*-
"""G5: watch dispatch — compute which watches are DUE today.

Usage:
  /usr/bin/python3 scripts/watch_due.py [--today YYYY-MM-DD] [--quarterly]

Reads state/watch-ledger.jsonl (open watches only).
Rules:
  event_driven / daily  -> always due (cheap check folded into monitor scans)
  weekly                -> due if last_check >= 6 days
  monthly               -> due if today.day == 1 OR last_check >= 32 days
  quarterly             -> due ONLY with --quarterly flag, if last_check >= 88 days
Output: single JSON line {"due": [{watch_id, signal, check, trigger_action}...],
                           "skip": [{watch_id, reason}...], "as_of": date}
Exit 0 always (absence of a ledger is an error printed in JSON, exit 1).
"""
import csv, json, sys, datetime, os
import argparse
from pathlib import Path

ROOT = os.environ.get("AI_INFRA_ROOT", str(Path(__file__).resolve().parents[1]))
WL = f"{ROOT}/state/watch-ledger.jsonl"

if "--record-check" in sys.argv:
    parser = argparse.ArgumentParser(description="Register a completed, cited watch check")
    parser.add_argument("--record-check", required=True, metavar="WATCH_ID")
    parser.add_argument("--checked-on", required=True, metavar="YYYY-MM-DD")
    parser.add_argument("--evidence-ref", required=True, help="source URL or archived evidence ID")
    parser.add_argument("--outcome", required=True, help="what was actually checked and found")
    options = parser.parse_args()
    try:
        day = datetime.date.fromisoformat(options.checked_on)
        if day > datetime.date.today():
            raise ValueError("future check date is not allowed")
        if not options.evidence_ref.strip() or not options.outcome.strip():
            raise ValueError("a nonempty evidence reference and outcome are required")
        from state_store import run
        with run("watch-check").commit([Path(WL)]) as store:
            rows = store.read_jsonl("watch-ledger.jsonl")
            matches = [w for w in rows if w.get("watch_id") == options.record_check]
            if len(matches) != 1 or matches[0].get("status") != "open":
                raise ValueError("watch must exist exactly once and be open")
            old = matches[0]
            if old.get("last_check") and day < datetime.date.fromisoformat(old["last_check"]):
                raise ValueError("check date cannot precede last_check")
            updated = dict(old)
            updated["last_check"] = day.isoformat()
            note = f"{day.isoformat()}核验 ({options.evidence_ref.strip()}): {options.outcome.strip()}"
            updated["outcome"] = ((old.get("outcome") or "") + " | " + note).strip(" |")
            store.write_jsonl(Path(WL), [updated if row is old else row for row in rows])
        print(json.dumps({"ok": True, "watch_id": options.record_check,
                          "last_check": day.isoformat()}, ensure_ascii=False))
        sys.exit(0)
    except (ValueError, OSError, PermissionError) as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False))
        sys.exit(2)

today = datetime.date.today()
quarterly = False
args = sys.argv[1:]
i = 0
while i < len(args):
    if args[i] == "--today":
        today = datetime.date.fromisoformat(args[i + 1]); i += 2
    elif args[i] == "--quarterly":
        quarterly = True; i += 1
    else:
        i += 1

if not os.path.exists(WL):
    print(json.dumps({"error": f"missing {WL}", "due": [], "skip": [], "as_of": str(today)}))
    sys.exit(1)

due, skip = [], []
for line in open(WL, encoding="utf-8"):
    line = line.strip()
    if not line:
        continue
    w = json.loads(line)
    if w.get("status") != "open":
        continue
    freq = w.get("frequency", "monthly")
    try:
        lc = datetime.date.fromisoformat(w.get("last_check") or "2000-01-01")
    except ValueError:
        lc = datetime.date(2000, 1, 1)
    age = (today - lc).days
    is_due = False
    reason = ""
    if freq in ("event_driven", "daily"):
        is_due, reason = True, "event_driven/daily"
    elif freq == "weekly":
        is_due, reason = (age >= 6), f"age {age}d (weekly)"
    elif freq == "monthly":
        is_due = (today.day == 1) or (age >= 32)
        reason = f"day={today.day} age {age}d (monthly)"
    elif freq == "quarterly":
        is_due = quarterly and age >= 88
        reason = f"quarterly flag={quarterly} age {age}d"
    item = {"watch_id": w["watch_id"], "signal": w["signal"],
            "check": w["check"], "trigger_action": w["trigger_action"]}
    (due if is_due else skip).append({**item, "reason": reason} if not is_due
                                     else item)

print(json.dumps({"as_of": str(today), "due": due, "skip": skip}, ensure_ascii=False))
