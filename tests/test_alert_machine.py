from __future__ import annotations

import json
import hashlib
import os
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "scripts" / "alert_machine.py"


def _stage_script(tmp_path: Path) -> tuple[Path, Path]:
    """Copy the CLI; callers must route it to this isolated root via env."""
    staged = tmp_path / "scripts" / "alert_machine.py"
    staged.parent.mkdir(parents=True, exist_ok=True)
    staged.write_bytes(SCRIPT.read_bytes())
    (staged.parent / "state_store.py").write_bytes((REPO_ROOT / "scripts" / "state_store.py").read_bytes())
    ledger = tmp_path / "state" / "alert-ledger.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text("", encoding="utf-8")
    return tmp_path, staged


def _run(repo: Path, script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["ALERT_MACHINE_ROOT"] = str(repo)
    env["AI_INFRA_ROOT"] = str(repo)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return subprocess.run(
        [sys.executable, "-B", str(script), *args],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_ai_infra_root_alone_routes_alert_reads_to_isolated_root(tmp_path: Path):
    repo, script = _stage_script(tmp_path)
    env = {**os.environ, 'AI_INFRA_ROOT': str(repo), 'PYTHONDONTWRITEBYTECODE': '1'}
    env.pop('ALERT_MACHINE_ROOT', None)
    result = subprocess.run([sys.executable, '-B', str(script), 'show'],
                            env=env, cwd=repo, capture_output=True, text=True)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout == ''  # empty isolated ledger; production has many rows


def test_alert_mutations_publish_exact_ledger_hash_in_one_transaction(tmp_path: Path):
    """A cron append/transition must not leave a stale publication witness."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    publication = repo / "state" / "publish-log.jsonl"
    for operation in (
        ("append", "--severity", "yellow", "--title", "isolated test",
         "--alert_id", "A-TEST-PUBLISHED"),
        ("transition", "--alert_id", "A-TEST-PUBLISHED", "--to", "confirmed"),
    ):
        result = _run(repo, script, *operation)
        assert result.returncode == 0, result.stdout + result.stderr
        rows = [json.loads(line) for line in publication.read_text().splitlines()]
        latest = [row for row in rows if row.get("artifact") == "state/alert-ledger.jsonl"][-1]
        assert latest["hash"] == "sha256:" + hashlib.sha256(ledger.read_bytes()).hexdigest()
        assert not (repo / "state" / "run.lock").exists()
    assert latest["version"] == 2


def test_red_append_requires_nonempty_evidence(tmp_path: Path):
    """A gate alone cannot write a red alert with blank evidence."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    before = ledger.read_bytes()

    result = _run(
        repo,
        script,
        "append",
        "--severity",
        "red",
        "--title",
        "missing evidence",
        "--gate",
        "official_primary",
        "--evidence",
        "   ",
    )

    assert result.returncode != 0, result.stdout + result.stderr
    response = json.loads(result.stdout)
    assert response["ok"] is False
    assert ledger.read_bytes() == before
    assert not (repo / "state" / "run.lock").exists()


def test_escalation_to_red_requires_evidence_gate(tmp_path: Path):
    """A yellow alert cannot escalate to red without its evidence gate."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"

    appended = _run(
        repo,
        script,
        "append",
        "--severity",
        "yellow",
        "--title",
        "unverified event",
        "--alert_id",
        "A-TEST-ESCALATION",
    )
    assert appended.returncode == 0, appended.stdout + appended.stderr
    before = ledger.read_bytes()

    result = _run(
        repo,
        script,
        "transition",
        "--alert_id",
        "A-TEST-ESCALATION",
        "--to",
        "escalated",
    )

    assert result.returncode != 0, result.stdout + result.stderr
    response = json.loads(result.stdout)
    assert response["ok"] is False
    assert ledger.read_bytes() == before
    row = json.loads(ledger.read_text(encoding="utf-8").splitlines()[0])
    assert row["severity"] == "yellow"
    assert row["state"] == "candidate"
    assert not (repo / "state" / "run.lock").exists()


def test_existing_run_lock_rejects_write_without_token(tmp_path: Path):
    """A writer must not steal an existing run lock."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    lock = repo / "state" / "run.lock"
    lock_contents = (
        '{"run_id":"outer-run","timestamp":"2026-09-05T00:00:00+08:00",'
        '"token":"outer-token"}\n'
    )
    lock.write_text(lock_contents, encoding="utf-8")
    before = ledger.read_bytes()

    result = _run(
        repo,
        script,
        "append",
        "--severity",
        "yellow",
        "--title",
        "locked write",
        "--alert_id",
        "A-TEST-LOCKED",
    )

    assert result.returncode != 0, result.stdout + result.stderr
    response = json.loads(result.stdout)
    assert response["ok"] is False
    assert "run.lock" in response["error"]
    assert ledger.read_bytes() == before
    assert lock.read_text(encoding="utf-8") == lock_contents


def test_nested_lock_token_reuses_and_preserves_outer_lock(tmp_path: Path):
    """A matching token lets an outer transaction call the writer safely."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    lock = repo / "state" / "run.lock"
    lock_contents = (
        '{"run_id":"outer-run","timestamp":"2026-09-05T00:00:00+08:00",'
        '"token":"outer-token"}\n'
    )
    lock.write_text(lock_contents, encoding="utf-8")

    result = _run(
        repo,
        script,
        "append",
        "--severity",
        "yellow",
        "--title",
        "nested write",
        "--alert_id",
        "A-TEST-NESTED",
        "--lock-token",
        "outer-token",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["ok"] is True
    assert lock.read_text(encoding="utf-8") == lock_contents
    row = json.loads(ledger.read_text(encoding="utf-8").splitlines()[0])
    assert row["alert_id"] == "A-TEST-NESTED"


def test_lock_token_mismatch_rejects_without_touching_state(tmp_path: Path):
    """A token is an exact capability, not a run-id or pid hint."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    lock = repo / "state" / "run.lock"
    lock_contents = (
        '{"run_id":"outer-run","timestamp":"2026-09-05T00:00:00+08:00",'
        '"token":"outer-token"}\n'
    )
    lock.write_text(lock_contents, encoding="utf-8")
    before = ledger.read_bytes()

    result = _run(
        repo,
        script,
        "append",
        "--severity",
        "yellow",
        "--title",
        "wrong token",
        "--alert_id",
        "A-TEST-WRONG-TOKEN",
        "--lock-token",
        "not-the-token",
    )

    assert result.returncode != 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["ok"] is False
    assert "mismatch" in json.loads(result.stdout)["error"]
    assert ledger.read_bytes() == before
    assert lock.read_text(encoding="utf-8") == lock_contents


def test_orange_append_requires_nonempty_evidence(tmp_path: Path):
    """Orange has the same non-empty evidence gate as red."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    before = ledger.read_bytes()

    result = _run(
        repo,
        script,
        "append",
        "--severity",
        "orange",
        "--title",
        "blank evidence",
        "--gate",
        "two_independent",
        "--evidence",
        "\t  ",
    )

    assert result.returncode != 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["ok"] is False
    assert ledger.read_bytes() == before
    assert not (repo / "state" / "run.lock").exists()


def test_escalation_with_gate_preserves_history_and_releases_lock(tmp_path: Path):
    """A gated escalation updates severity and retains the existing history."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"

    appended = _run(
        repo,
        script,
        "append",
        "--severity",
        "yellow",
        "--title",
        "supported event",
        "--evidence",
        "official notice",
        "--gate",
        "official_primary",
        "--alert_id",
        "A-TEST-GATED-ESCALATION",
    )
    assert appended.returncode == 0, appended.stdout + appended.stderr
    before_row = json.loads(ledger.read_text(encoding="utf-8").splitlines()[0])

    result = _run(
        repo,
        script,
        "transition",
        "--alert_id",
        "A-TEST-GATED-ESCALATION",
        "--to",
        "escalated",
        "--note",
        "gate satisfied",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    after_row = json.loads(ledger.read_text(encoding="utf-8").splitlines()[0])
    assert after_row["severity"] == "red"
    assert after_row["state"] == "escalated"
    assert after_row["evidence"] == before_row["evidence"]
    assert after_row["gate"] == before_row["gate"]
    assert len(after_row["history"]) == 2
    assert after_row["history"][0] == before_row["history"][0]
    assert after_row["history"][1]["to"] == "escalated"
    assert not (repo / "state" / "run.lock").exists()


def test_dry_run_does_not_write_ledger_or_lock(tmp_path: Path):
    """Dry-run remains read-only, including lock-file state."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    before = ledger.read_bytes()

    result = _run(
        repo,
        script,
        "append",
        "--severity",
        "red",
        "--title",
        "dry run",
        "--evidence",
        "official notice",
        "--gate",
        "official_primary",
        "--alert_id",
        "A-TEST-DRY-RUN",
        "--dry-run",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    response = json.loads(result.stdout)
    assert response["ok"] is True
    assert response["dry_run"] is True
    assert ledger.read_bytes() == before
    assert not (repo / "state" / "run.lock").exists()


def test_transition_rejects_existing_run_lock_without_token(tmp_path: Path):
    """Transition uses the same lock contract as append."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    lock = repo / "state" / "run.lock"

    appended = _run(
        repo,
        script,
        "append",
        "--severity",
        "yellow",
        "--title",
        "transition lock",
        "--alert_id",
        "A-TEST-TRANSITION-LOCK",
    )
    assert appended.returncode == 0, appended.stdout + appended.stderr
    before = ledger.read_bytes()
    lock_contents = (
        '{"run_id":"outer-run","timestamp":"2026-09-05T00:00:00+08:00",'
        '"token":"outer-token"}\n'
    )
    lock.write_text(lock_contents, encoding="utf-8")

    result = _run(
        repo,
        script,
        "transition",
        "--alert_id",
        "A-TEST-TRANSITION-LOCK",
        "--to",
        "confirmed",
    )

    assert result.returncode != 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["ok"] is False
    assert ledger.read_bytes() == before
    assert lock.read_text(encoding="utf-8") == lock_contents


def test_append_preserves_existing_rows_and_leaves_no_temp_file(tmp_path: Path):
    """Atomic append retains all prior rows and cleans its temporary path."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    first = _run(
        repo,
        script,
        "append",
        "--severity",
        "yellow",
        "--title",
        "first",
        "--alert_id",
        "A-TEST-FIRST",
    )
    assert first.returncode == 0, first.stdout + first.stderr

    second = _run(
        repo,
        script,
        "append",
        "--severity",
        "orange",
        "--title",
        "second",
        "--evidence",
        "independent report",
        "--gate",
        "two_independent",
        "--alert_id",
        "A-TEST-SECOND",
    )

    assert second.returncode == 0, second.stdout + second.stderr
    rows = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    assert [row["alert_id"] for row in rows] == ["A-TEST-FIRST", "A-TEST-SECOND"]
    assert rows[1]["severity"] == "orange"
    assert not list(ledger.parent.glob("*.tmp"))


def test_legacy_red_can_be_retracted_without_evidence_gate(tmp_path: Path):
    """A correction path may retract a legacy red row with missing gate data."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    row = {
        "alert_id": "A-TEST-LEGACY-RED",
        "severity": "red",
        "title": "legacy red",
        "entity": "US-BIS",
        "paths": "P1",
        "evidence": "",
        "gate": "",
        "state": "candidate",
        "opened": "2026-09-05T00:00:00+08:00",
        "history": [{
            "ts": "2026-09-05T00:00:00+08:00",
            "from": None,
            "to": "candidate",
            "note": "legacy",
        }],
    }
    ledger.write_text(json.dumps(row) + "\n", encoding="utf-8")

    result = _run(
        repo,
        script,
        "transition",
        "--alert_id",
        "A-TEST-LEGACY-RED",
        "--to",
        "retracted",
        "--note",
        "evidence gate correction",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    updated = json.loads(ledger.read_text(encoding="utf-8").splitlines()[0])
    assert updated["severity"] == "red"
    assert updated["state"] == "retracted"
    assert updated["history"][-1]["to"] == "retracted"


def test_legacy_red_can_be_refuted_without_evidence_gate(tmp_path: Path):
    """A correction path may refute a legacy red row with missing gate data."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    row = {
        "alert_id": "A-TEST-LEGACY-RED-REFUTED",
        "severity": "red",
        "title": "legacy red refuted",
        "entity": "US-BIS",
        "paths": "P1",
        "evidence": "",
        "gate": "",
        "state": "candidate",
        "opened": "2026-09-05T00:00:00+08:00",
        "history": [{
            "ts": "2026-09-05T00:00:00+08:00",
            "from": None,
            "to": "candidate",
            "note": "legacy",
        }],
    }
    ledger.write_text(json.dumps(row) + "\n", encoding="utf-8")

    result = _run(
        repo,
        script,
        "transition",
        "--alert_id",
        "A-TEST-LEGACY-RED-REFUTED",
        "--to",
        "refuted",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    updated = json.loads(ledger.read_text(encoding="utf-8").splitlines()[0])
    assert updated["state"] == "refuted"
    assert updated["history"][-1]["to"] == "refuted"


def test_escalated_can_be_retracted(tmp_path: Path):
    """Escalated alerts remain retractable for later corrections."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    row = {
        "alert_id": "A-TEST-ESCALATED-RETRACT",
        "severity": "red",
        "title": "escalated correction",
        "entity": "US-BIS",
        "paths": "P1",
        "evidence": "",
        "gate": "",
        "state": "escalated",
        "opened": "2026-09-05T00:00:00+08:00",
        "history": [{
            "ts": "2026-09-05T00:00:00+08:00",
            "from": "candidate",
            "to": "escalated",
            "note": "legacy",
        }],
    }
    ledger.write_text(json.dumps(row) + "\n", encoding="utf-8")

    result = _run(
        repo,
        script,
        "transition",
        "--alert_id",
        "A-TEST-ESCALATED-RETRACT",
        "--to",
        "retracted",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    updated = json.loads(ledger.read_text(encoding="utf-8").splitlines()[0])
    assert updated["state"] == "retracted"
    assert updated["history"][-1]["to"] == "retracted"


def test_escalated_can_be_downgraded(tmp_path: Path):
    """Escalated alerts can be downgraded while retaining their evidence."""
    repo, script = _stage_script(tmp_path)
    ledger = repo / "state" / "alert-ledger.jsonl"
    row = {
        "alert_id": "A-TEST-ESCALATED-DOWNGRADE",
        "severity": "red",
        "title": "escalated downgrade",
        "entity": "US-BIS",
        "paths": "P1",
        "evidence": "official notice",
        "gate": "official_primary",
        "state": "escalated",
        "opened": "2026-09-05T00:00:00+08:00",
        "history": [{
            "ts": "2026-09-05T00:00:00+08:00",
            "from": "candidate",
            "to": "escalated",
            "note": "legacy",
        }],
    }
    ledger.write_text(json.dumps(row) + "\n", encoding="utf-8")

    result = _run(
        repo,
        script,
        "transition",
        "--alert_id",
        "A-TEST-ESCALATED-DOWNGRADE",
        "--to",
        "downgraded",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    updated = json.loads(ledger.read_text(encoding="utf-8").splitlines()[0])
    assert updated["severity"] == "orange"
    assert updated["state"] == "downgraded"
    assert updated["evidence"] == "official notice"
    assert updated["gate"] == "official_primary"


def test_duplicate_event_key_for_live_alert_is_rejected(tmp_path: Path):
    """Semantic idempotency: same --event-key cannot fire twice while live."""
    repo, script = _stage_script(tmp_path)
    first = _run(
        repo, script, "append", "--severity", "yellow", "--title", "evt one",
        "--entity", "L3-SAMSUNG", "--event-key", "samsung|hbm_share|q2_2026",
    )
    assert first.returncode == 0, first.stdout + first.stderr

    dup = _run(
        repo, script, "append", "--severity", "orange", "--title", "evt one again",
        "--entity", "L3-SAMSUNG", "--event-key", "samsung|hbm_share|q2_2026",
        "--evidence", "https://example.test/x", "--gate", "official_primary",
    )
    assert dup.returncode != 0
    assert "duplicate event_key" in dup.stdout


def test_event_key_released_by_terminal_state(tmp_path: Path):
    """After refute/retract the same event may legitimately re-open."""
    repo, script = _stage_script(tmp_path)
    first = _run(
        repo, script, "append", "--severity", "yellow", "--title", "evt",
        "--entity", "US-BIS", "--event-key", "bis|entity_list_37",
    )
    assert first.returncode == 0, first.stdout
    aid = json.loads(first.stdout)["appended"]

    retracted = _run(
        repo, script, "transition", "--alert_id", aid, "--to", "retracted",
        "--note", "correction",
    )
    assert retracted.returncode == 0, retracted.stdout

    reopened = _run(
        repo, script, "append", "--severity", "yellow", "--title", "evt (corrected)",
        "--entity", "US-BIS", "--event-key", "bis|entity_list_37",
    )
    assert reopened.returncode == 0, reopened.stdout + reopened.stderr
