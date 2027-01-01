# -*- coding: utf-8 -*-
"""G5: alert state machine for the append ledger.

States: candidate -> confirmed | refuted | escalated | downgraded | retracted
Severity: yellow | orange | red  (yellow never pushes; accumulates into weekly)

Usage:
  append:  alert_machine.py append --severity orange --title "BIS HBM rule" \
             --entity US-BIS --paths P1 --evidence "federal register url" \
             --gate "official_primary" [--alert_id A-2026-09-05-01]
  transition: alert_machine.py transition --alert_id A-... --to confirmed \
             [--note "..."]
  show:    alert_machine.py show [--alert_id A-...]

An outer transaction that already owns a JSON state/run.lock may pass its
random token as --lock-token; without that explicit capability, an existing
lock is always rejected.

Rules enforced:
  - alert_id unique & auto-generated (A-YYYY-MM-DD-NN) if omitted
  - new orange/red rows require both non-empty evidence and a gate in
    {official_primary, two_independent}; rejected items stay outside the ledger
  - promotion to escalated enforces the red evidence gate (and red->downgraded
    enforces the resulting orange gate); refute/retract corrections remain
    available for legacy rows even when their gate data is missing
  - the supplied gate is an explicit caller assertion; this script does not
    inspect or fabricate independent-source verification
  - transition graph: candidate->{confirmed,refuted,escalated,downgraded,retracted},
    confirmed->{downgraded,retracted,escalated},
    escalated->{retracted,downgraded}, refuted/retracted->{}
  - append adds a JSONL record; transition atomically rewrites the ledger while
    preserving every record and its history (no logical deletion)
  - mutating commands acquire state/run.lock for the whole read/modify/write
    transaction; an existing lock is rejected unless --lock-token matches the
    token in that lock's JSON payload. A reused caller lock is never deleted.
  - --dry-run validates without writing the ledger or lock
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import secrets
import stat
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path


ROOT = os.environ.get("ALERT_MACHINE_ROOT") or os.environ.get("AI_INFRA_ROOT") or str(Path(__file__).resolve().parents[1])
LEDGER = os.path.join(ROOT, "state", "alert-ledger.jsonl")
LOCK = os.path.join(ROOT, "state", "run.lock")
TRANSITIONS = {
    "candidate": {"confirmed", "refuted", "escalated", "downgraded", "retracted"},
    "confirmed": {"downgraded", "retracted", "escalated"},
    "escalated": {"retracted", "downgraded"},
    "refuted": set(),
    "retracted": set(),
    "downgraded": set(),
}
GATES = {"official_primary", "two_independent"}


class LockError(RuntimeError):
    """Raised when this command cannot safely enter the ledger transaction."""


class _LockHandle:
    def __init__(self, *, path: Path, owned: bool, token: str, contents: str):
        self.path = path
        self.owned = owned
        self.token = token
        self.contents = contents


def _now():
    return datetime.datetime.now().astimezone().replace(microsecond=0).isoformat()


def _has_nonempty_evidence(evidence):
    if isinstance(evidence, str):
        return bool(evidence.strip())
    return bool(evidence)


def _evidence_gate_is_valid(severity, evidence, gate):
    """Validate the gate without judging source independence."""
    if severity not in ("orange", "red"):
        return True
    return gate in GATES and _has_nonempty_evidence(evidence)


def load():
    if not os.path.exists(LEDGER):
        return []
    with open(LEDGER, encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def _fsync_directory(directory: Path):
    flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    fd = os.open(os.fspath(directory), flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _lock_payload():
    return {
        "run_id": f"alert-machine-{os.getpid()}-{secrets.token_hex(8)}",
        "timestamp": _now(),
        "token": secrets.token_urlsafe(32),
    }


def _read_lock_payload(path: Path):
    try:
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
    except FileNotFoundError as exc:
        raise LockError("state/run.lock is absent; --lock-token cannot be used") from exc
    except (OSError, json.JSONDecodeError) as exc:
        raise LockError("state/run.lock exists but is not a valid lock JSON payload") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("token"), str):
        raise LockError("state/run.lock exists but has no valid token")
    return payload


def _acquire_lock(lock_token=None):
    path = Path(LOCK)
    path.parent.mkdir(parents=True, exist_ok=True)

    if lock_token is not None:
        payload = _read_lock_payload(path)
        if not lock_token or payload["token"] != lock_token:
            raise LockError("state/run.lock is held by another run; lock token mismatch")
        try:
            contents = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise LockError("state/run.lock changed while acquiring nested lock") from exc
        return _LockHandle(
            path=path,
            owned=False,
            token=lock_token,
            contents=contents,
        )

    payload = _lock_payload()
    contents = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
    try:
        fd = os.open(
            os.fspath(path),
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o644,
        )
    except FileExistsError as exc:
        raise LockError(
            "state/run.lock already exists; refusing write (pass --lock-token "
            "only when the caller owns that exact lock)"
        ) from exc

    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(contents)
            handle.flush()
            os.fsync(handle.fileno())
        _fsync_directory(path.parent)
    except BaseException:
        try:
            path.unlink()
            _fsync_directory(path.parent)
        except OSError:
            pass
        raise
    return _LockHandle(path=path, owned=True, token=payload["token"], contents=contents)


def _assert_lock_held(handle: _LockHandle):
    if not handle.path.exists():
        raise LockError("state/run.lock disappeared before the ledger write")
    try:
        contents = handle.path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LockError("state/run.lock changed before the ledger write") from exc
    if contents != handle.contents:
        raise LockError("state/run.lock changed before the ledger write")
    try:
        payload = json.loads(contents)
    except json.JSONDecodeError as exc:
        raise LockError("state/run.lock changed before the ledger write") from exc
    if not isinstance(payload, dict) or payload.get("token") != handle.token:
        raise LockError("state/run.lock changed before the ledger write")


def _release_lock(handle: _LockHandle):
    if not handle.owned:
        return
    try:
        current = handle.path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return
    if current != handle.contents:
        raise LockError("state/run.lock changed; refusing to remove another run's lock")
    handle.path.unlink()
    _fsync_directory(handle.path.parent)


@contextmanager
def _write_transaction(lock_token=None):
    handle = _acquire_lock(lock_token)
    try:
        yield handle
    finally:
        _release_lock(handle)


def _atomic_write_ledger(rows):
    target = Path(LEDGER)
    target.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(
        json.dumps(row, ensure_ascii=False) + "\n"
        for row in rows
    )
    mode = stat.S_IMODE(target.stat().st_mode) if target.exists() else 0o644
    fd, temporary_name = tempfile.mkstemp(
        prefix=f".{target.name}.",
        suffix=".tmp",
        dir=os.fspath(target.parent),
    )
    temporary = Path(temporary_name)
    try:
        os.chmod(temporary, mode)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(os.fspath(temporary), os.fspath(target))
        _fsync_directory(target.parent)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _reject(message):
    print(json.dumps({"ok": False, "error": message}, ensure_ascii=False))
    raise SystemExit(2)


def _build_parser():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    append = sub.add_parser("append")
    append.add_argument("--severity", required=True, choices=["yellow", "orange", "red"])
    append.add_argument("--title", required=True)
    append.add_argument("--entity", default="")
    append.add_argument("--paths", default="")
    append.add_argument("--evidence", default="")
    append.add_argument("--gate", default="")
    append.add_argument("--alert_id", default=None)
    append.add_argument(
        "--event-key",
        default=None,
        help="stable semantic idempotency key (entity|action|metric or similar); "
        "appending twice with the same key for a live event is rejected",
    )
    append.add_argument(
        "--lock-token",
        default=None,
        help="reuse the exact token from a caller-owned JSON state/run.lock",
    )
    append.add_argument("--dry-run", action="store_true")

    transition = sub.add_parser("transition")
    transition.add_argument("--alert_id", required=True)
    transition.add_argument("--to", required=True)
    transition.add_argument("--note", default="")
    transition.add_argument(
        "--lock-token",
        default=None,
        help="reuse the exact token from a caller-owned JSON state/run.lock",
    )
    transition.add_argument("--dry-run", action="store_true")

    show = sub.add_parser("show")
    show.add_argument("--alert_id", default=None)
    return ap


def _append(args, rows, lock_handle=None, store=None):
    if not _evidence_gate_is_valid(args.severity, args.evidence, args.gate):
        _reject(
            f"{args.severity} requires non-empty evidence and gate in "
            f"{sorted(GATES)}; insufficient evidence -> keep in unconfirmed pool as yellow"
        )

    ids = {row["alert_id"] for row in rows}
    aid = args.alert_id
    if aid is None:
        prefix = f"A-{datetime.date.today().isoformat()}"
        nn = 1 + sum(1 for row in rows if row["alert_id"].startswith(prefix))
        aid = f"{prefix}-{nn:02d}"
    if aid in ids:
        _reject(f"duplicate alert_id {aid}")

    # Semantic idempotency (2026-09-05, runtime-audit P2): a stable
    # --event-key must not fire twice while the first alert is still in a
    # live state (candidate/confirmed/escalated).  Terminal states
    # (refuted/retracted) release the key, so the same underlying event may
    # legitimately re-open after a correction.
    if getattr(args, "event_key", None):
        live_states = {"candidate", "confirmed", "escalated"}
        clash = next(
            (
                row for row in rows
                if row.get("event_key") == args.event_key
                and row.get("state") in live_states
            ),
            None,
        )
        if clash is not None:
            _reject(
                f"duplicate event_key {args.event_key!r} already live as "
                f"{clash['alert_id']} ({clash['state']}); update the existing "
                "alert instead of appending a new one"
            )

    timestamp = _now()
    row = {
        "alert_id": aid,
        "severity": args.severity,
        "title": args.title,
        "entity": args.entity,
        "paths": args.paths,
        "evidence": args.evidence,
        "gate": args.gate,
        "state": "candidate",
        "opened": timestamp,
        "history": [{"ts": timestamp, "from": None, "to": "candidate", "note": ""}],
    }
    if getattr(args, "event_key", None):
        row["event_key"] = args.event_key
    if args.dry_run:
        print(json.dumps({"ok": True, "dry_run": True, "row": row}, ensure_ascii=False))
        return
    if store is not None:
        store.write_jsonl(Path(LEDGER), rows + [row])
    elif lock_handle is None:
        raise RuntimeError("mutating append requires a lock")
    else:
        _assert_lock_held(lock_handle)
        _atomic_write_ledger(rows + [row])
    return {"ok": True, "appended": aid}


def _transition(args, rows, lock_handle=None, store=None):
    cur = next((row for row in rows if row["alert_id"] == args.alert_id), None)
    if cur is None:
        _reject(f"unknown alert_id {args.alert_id}")
    if args.to not in TRANSITIONS.get(cur["state"], set()):
        _reject(f"illegal transition {cur['state']} -> {args.to}")

    if args.to == "escalated" and not _evidence_gate_is_valid(
        "red", cur.get("evidence", ""), cur.get("gate", "")
    ):
        _reject(
            f"red requires non-empty evidence and gate in {sorted(GATES)}"
        )
    if args.to == "downgraded" and cur["severity"] == "red":
        if not _evidence_gate_is_valid(
            "orange", cur.get("evidence", ""), cur.get("gate", "")
        ):
            _reject(
                f"orange requires non-empty evidence and gate in {sorted(GATES)}"
            )

    if args.dry_run:
        print(json.dumps({
            "ok": True,
            "dry_run": True,
            "would_transition": f"{cur['state']}->{args.to}",
        }))
        return
    if lock_handle is None and store is None:
        raise RuntimeError("mutating transition requires a lock")

    timestamp = _now()
    out = []
    for row in rows:
        if row["alert_id"] != args.alert_id:
            out.append(row)
            continue
        updated = dict(row)
        updated["history"] = list(row.get("history", []))
        updated["history"].append({
            "ts": timestamp,
            "from": row["state"],
            "to": args.to,
            "note": args.note,
        })
        updated["state"] = args.to
        if args.to == "escalated" and updated["severity"] != "red":
            updated["severity"] = "red"
        if args.to == "downgraded" and updated["severity"] == "red":
            updated["severity"] = "orange"
        out.append(updated)

    if store is not None:
        store.write_jsonl(Path(LEDGER), out)
    else:
        _assert_lock_held(lock_handle)
        _atomic_write_ledger(out)
    return {
        "ok": True,
        "transitioned": args.alert_id,
        "to": args.to,
    }


def main():
    args = _build_parser().parse_args()

    if args.cmd == "show":
        rows = load()
        for row in rows:
            if args.alert_id in (None, row["alert_id"]):
                print(json.dumps(row, ensure_ascii=False))
        return

    if args.dry_run:
        rows = load()
        if args.cmd == "append":
            _append(args, rows)
        else:
            _transition(args, rows)
        return

    from state_store import LockHeld, run
    try:
        if args.lock_token:
            # Caller-owned outer transaction: it must declare this ledger in its
            # StateStore targets and publish the hash when it commits.
            with _write_transaction(args.lock_token) as lock_handle:
                rows = load()
                if args.cmd == "append":
                    result = _append(args, rows, lock_handle)
                else:
                    result = _transition(args, rows, lock_handle)
        else:
            with run("alert-machine").commit([Path(LEDGER)]) as store:
                rows = load()
                if args.cmd == "append":
                    result = _append(args, rows, store=store)
                else:
                    result = _transition(args, rows, store=store)
    except (LockError, LockHeld) as exc:
        _reject(str(exc))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
