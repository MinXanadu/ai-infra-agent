# -*- coding: utf-8 -*-
"""Central state-store access layer for the AI-infrastructure-intelligence repo.

Why this exists (2026-09-05 cursor-state / writer-isolation fix):
  * Before this module, every writer script re-implemented its own
    lock + snapshot + atomic-write dance, and one-shot historical
    scripts (bootstrap / repair / register / close_out / event-replay)
    could be re-run accidentally with full write authority.  Cron
    prompts forbade it, but prompts are policy, not code.
  * G5 passed while three cursors said ``degraded=true`` with zero
    failures and no success watermark — the checker only validated
    field shapes, not state-machine semantics.

Contract (see AGENTS.md "安全执行"):
  * Runtime scripts import ``run`` from this module and get write
    access through it.
  * One-shot historical scripts must import ``one_shot`` instead; it
    raises ``OneShotRefused`` unless the operator explicitly sets
    AI_INFRA_ONESHOT_APPROVE=<absolute script path>, which is meant
    for deliberate, supervised migrations only — never cron.

All writes go through :func:`StateStore.commit`, which: takes
``state/run.lock`` (O_CREAT|O_EXCL), snapshots every target under
``state/snapshots/<ts>-<label>/``, writes via temp-file + fsync +
os.replace, appends a versioned publish-log row, and updates the
manifest's tracked hashes.  On exception it restores snapshots and
re-raises; on lock contention it raises ``LockHeld`` with the
holder's recorded pid/operation.

Read-only helpers (``read_json``, ``read_jsonl``) never lock.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import shutil
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterable, Iterator

ROOT = Path(os.environ.get("AI_INFRA_ROOT", Path(__file__).resolve().parents[1]))
PRODUCTION_ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "state"
LOCK = STATE / "run.lock"
LOCK_STALE_SECONDS = 4 * 3600  # AGENTS.md: >4h alone is NOT sufficient to steal

# Scripts allowed to write as part of routine operation.  Everything
# else under scripts/ is treated as one-shot historical by default.
RUNTIME_WRITERS = frozenset({
    "watch_due.py",
    "alert_machine.py",
    "forecast_register.py",        # reviewed predictions/outcomes with minted timestamps
    "check_runtime_metadata.py",  # --repair path only
    "research_cycle.py",          # versioned analysis runtime; explicit --apply
    # NOTE: cursor_recovery_probe_20260905.py was whitelisted for its one
    # supervised run on 2026-09-05 and REMOVED afterwards: it embeds a
    # frozen timestamp, so a rerun would fabricate probe evidence.  Any
    # future recovery probe must be a new dated script + whitelist edit.
    # Same for recovered_source_gap_adjudication_20260905.py (single run,
    # then quarantined to scripts/oneshot/).
})

SEVEN_STATE_FILES = (
    "run-manifest.json",
    "source-cursors.json",
    "seen.jsonl",
    "alert-ledger.jsonl",
    "watch-ledger.jsonl",
    "gaps.jsonl",
    "publish-log.jsonl",
)


class LockHeld(RuntimeError):
    """run.lock exists and its holder looks alive."""

    def __init__(self, info: dict[str, Any]) -> None:
        super().__init__(f"state/run.lock held by {info}")
        self.info = info


class OneShotRefused(PermissionError):
    """A one-shot historical script tried to run without explicit approval."""


def _now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).replace(microsecond=0)


def _calling_script() -> str:
    """Best-effort name of the script importing/using this module."""
    main = sys.modules.get("__main__")
    candidate = getattr(main, "__file__", None) or (sys.argv[0] if sys.argv else "")
    return Path(candidate).name if candidate else "<unknown>"


class StateStore:
    """Lock-guarded, snapshot-backed writer for the seven state files."""

    def __init__(self, label: str, root: Path | None = None) -> None:
        self.root = Path(root or ROOT).resolve()
        self.state = self.root / "state"
        self.label = label
        self.snapshot_dir: Path | None = None
        self._active_targets: set[Path] | None = None
        self._deleted: dict[Path, str] = {}

    # ---------- reads (never lock) ----------

    def read_json(self, rel: str) -> Any:
        return json.loads((self.state / rel).read_text(encoding="utf-8"))

    def read_jsonl(self, rel: str) -> list[dict[str, Any]]:
        rows = []
        for line in (self.state / rel).read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
        return rows

    # ---------- lock ----------

    @contextmanager
    def _lock(self) -> Iterator[None]:
        lock = self.state / "run.lock"
        self.state.mkdir(parents=True, exist_ok=True)
        if lock.exists():
            info = self._lock_info()
            raise LockHeld(info)
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        try:
            os.write(fd, json.dumps({
                "pid": os.getpid(),
                "operation": self.label,
                "script": _calling_script(),
                "started": _now().isoformat(),
            }).encode()
            )
            yield
        finally:
            os.close(fd)
            lock.unlink(missing_ok=True)

    def _lock_info(self) -> dict[str, Any]:
        lock = self.state / "run.lock"
        try:
            return json.loads(lock.read_text(encoding="utf-8"))
        except Exception:
            return {"unparseable": str(lock)}

    # ---------- atomic writes ----------

    @staticmethod
    def _atomic_bytes(path: Path, data: bytes) -> None:
        tmp = path.with_name(path.name + f".tmp.{os.getpid()}")
        with tmp.open("wb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)

    def write_bytes(self, path: Path, data: bytes) -> None:
        path = Path(path)
        path = (path if path.is_absolute() else self.root / path).resolve()
        if self._active_targets is None or path not in self._active_targets:
            raise PermissionError("write requires an active transaction and declared target")
        self._atomic_bytes(path, data)

    def delete(self, path: Path | str, *, reason: str) -> None:
        """Retire a declared file; retain its exact bytes in the transaction snapshot."""
        path = Path(path)
        path = (path if path.is_absolute() else self.root / path).resolve()
        if self._active_targets is None or path not in self._active_targets:
            raise PermissionError("delete requires an active transaction and declared target")
        if path.parent == self.state and path.name in SEVEN_STATE_FILES:
            raise PermissionError("core state cannot be deleted")
        if not reason.strip() or not (self.snapshot_dir / path.relative_to(self.root)).is_file():
            raise ValueError("deletion requires reason and pre-existing snapshot")
        path.unlink()
        self._deleted[path] = reason

    def write_text(self, path: Path, text: str) -> None:
        self.write_bytes(path, text.encode("utf-8"))

    def write_jsonl(self, path: Path, rows: Iterable[dict[str, Any]]) -> None:
        text = "".join(json.dumps(r, ensure_ascii=False, separators=(",", ":")) + "\n" for r in rows)
        self.write_text(path, text)

    # ---------- one commit to rule them all ----------

    @contextmanager
    def commit(self, targets: Iterable[Path | str]) -> Iterator["StateStore"]:
        """Lock, snapshot targets, yield self for writes, then version-log.

        targets may be repo-relative strings or Paths (absolute, or
        relative to repo root).  On exception, snapshots are restored.
        """
        # Factories are conventions; direct construction must not let an
        # accidental one-shot script write the installed production tree.
        if self.root == PRODUCTION_ROOT:
            _assert_writer_mode()
        resolved: list[Path] = []
        for t in targets:
            p = Path(t)
            if not p.is_absolute():
                p = self.root / p
            p = p.resolve()
            p.relative_to(self.root)  # reject escaping paths and symlinks before taking the lock
            if p == self.root or p == self.state / "run.lock" or p.is_dir():
                raise ValueError("invalid transaction target")
            resolved.append(p)
        # Metadata writes are part of the same rollback scope.
        all_targets = list(dict.fromkeys(resolved + [self.state / "publish-log.jsonl",
                                                      self.state / "run-manifest.json"]))
        with self._lock():
            stamp = _now().isoformat().replace(":", "-")
            snap = self.state / "snapshots" / f"{stamp}-{self.label}-{uuid.uuid4().hex}"
            snap.mkdir(parents=True, exist_ok=False)
            self.snapshot_dir = snap
            backed: list[tuple[Path, Path]] = []
            absent = [p for p in all_targets if not p.exists()]
            try:
                for p in all_targets:
                    if p.is_file():
                        dst = snap / p.relative_to(self.root)
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(p, dst)
                        backed.append((p, dst))
                self._active_targets = set(all_targets)
                self._deleted = {}
                yield self
                self._version_log(resolved, snap)
            except BaseException:
                for p, dst in backed:
                    if dst.is_file():
                        self._atomic_bytes(p, dst.read_bytes())
                for p in absent:
                    p.unlink(missing_ok=True)
                raise
            finally:
                self._active_targets = None
                self._deleted = {}

    def _version_log(self, touched: list[Path], snap: Path) -> None:
        """Append versioned publish-log rows + refresh manifest hashes."""
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        pubs_path = self.state / "publish-log.jsonl"
        pubs = self.read_jsonl("publish-log.jsonl") if pubs_path.is_file() else []
        latest_v: dict[str, int] = {}
        for row in pubs:
            rel = row.get("artifact") or row.get("target") or row.get("report")
            if rel:
                latest_v[rel] = max(latest_v.get(rel, 0), int(row.get("version", 1)))
        for p, reason in self._deleted.items():
            archived = snap / p.relative_to(self.root)
            rel = str(p.relative_to(self.root))
            pubs.append({
                "version": latest_v.get(rel, 0) + 1, "ts": now,
                "type": "state-retire", "status": "retired", "artifact": rel,
                "archive": str(archived.relative_to(self.root)),
                "hash": "sha256:" + hashlib.sha256(archived.read_bytes()).hexdigest(),
                "reason": reason, "scope": "private", "revision": self.label,
            })
        for p in dict.fromkeys(touched):
            if p in (pubs_path, self.state / "run-manifest.json") or not p.is_file():
                continue
            rel = str(p.relative_to(self.root))
            digest = "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()
            pubs.append({
                "version": latest_v.get(rel, 0) + 1,
                "ts": now,
                "type": "state-commit",
                "status": "published_local",
                "artifact": rel,
                "hash": digest,
                "scope": "private",
                "revision": self.label,
            })
        # manifest: tracked-hash refresh for state files under output_hashes
        mp = self.state / "run-manifest.json"
        if mp.is_file():
            m = json.loads(mp.read_text(encoding="utf-8"))
            changed = False
            for p in self._deleted:
                m.get("output_hashes", {}).pop(str(p.relative_to(self.root)), None)
                changed = True
            for p in touched:
                rel = str(p.relative_to(self.root))
                if rel in m.get("output_hashes", {}) and p.is_file():
                    m["output_hashes"][rel] = "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()[:16]
                    changed = True
            snaps = m.setdefault("snapshots", [])
            rel_snap = str(snap.relative_to(self.root))
            if rel_snap not in snaps:
                snaps.append(rel_snap)
                changed = True
            if changed:
                self.write_text(mp, json.dumps(m, ensure_ascii=False, indent=2) + "\n")
            pubs.append({
                "version": latest_v.get("state/run-manifest.json", 0) + 1,
                "ts": now, "type": "state-commit", "status": "published_local",
                "artifact": "state/run-manifest.json",
                "hash": "sha256:" + hashlib.sha256(mp.read_bytes()).hexdigest(),
                "scope": "private", "revision": self.label,
            })
        self.write_jsonl(pubs_path, pubs)


# ---------- entry guards ----------

def _assert_writer_mode() -> str:
    script = _calling_script()
    main = sys.modules.get("__main__")
    candidate = getattr(main, "__file__", None) or (sys.argv[0] if sys.argv else "")
    caller = Path(candidate).resolve() if candidate and candidate != "<unknown>" else None
    if script in RUNTIME_WRITERS and caller == (PRODUCTION_ROOT / "scripts" / script):
        return script
    approved = os.environ.get("AI_INFRA_ONESHOT_APPROVE", "")
    if approved and Path(approved).is_absolute() and caller == Path(approved).resolve():
        return script
    raise OneShotRefused(
        f"{script!r} is not in RUNTIME_WRITERS. Historical one-shot scripts "
        "must not run in routine operation. For a deliberate supervised "
        "migration set AI_INFRA_ONESHOT_APPROVE=/abs/path/to/script.py and "
        "re-run from an interactive session (never cron)."
    )


def run(label: str, root: Path | None = None) -> StateStore:
    """Writer factory for runtime scripts. Refuses unknown callers."""
    _assert_writer_mode()
    return StateStore(label, root)


def one_shot(label: str, root: Path | None = None) -> StateStore:
    """Writer factory for historical one-shot scripts.

    Requires the explicit approval env var, so 'accidentally rerun the
    bootstrap' fails fast instead of silently writing production state.
    """
    script = _calling_script()
    approved = os.environ.get("AI_INFRA_ONESHOT_APPROVE", "")
    main = sys.modules.get("__main__")
    candidate = getattr(main, "__file__", None) or (sys.argv[0] if sys.argv else "")
    if not (approved and Path(approved).is_absolute() and candidate and Path(candidate).resolve() == Path(approved).resolve()):
        raise OneShotRefused(
            f"{script!r} is a one-shot historical script. Running it against "
            "production state requires explicit approval: set "
            "AI_INFRA_ONESHOT_APPROVE=/abs/path/to/script.py in a supervised "
            "interactive session. Do not put this in cron."
        )
    return StateStore(label, root)
