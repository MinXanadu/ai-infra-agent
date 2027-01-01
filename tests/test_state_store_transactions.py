import sys
import json
import hashlib
from pathlib import Path
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import state_store as ss


def test_transaction_uses_own_root_and_rolls_back_all_files(tmp_path, monkeypatch):
    root = tmp_path / 'repo'
    (root / 'state').mkdir(parents=True)
    (root / 'data').mkdir()
    (root / 'state/run-manifest.json').write_text('{"output_hashes":{}}')
    (root / 'state/publish-log.jsonl').write_text('')
    (root / 'state/same.txt').write_text('state-original')
    (root / 'data/same.txt').write_text('data-original')
    # Poison globals: an instance root must never acquire the global lock.
    monkeypatch.setattr(ss, 'STATE', tmp_path / 'wrong')
    monkeypatch.setattr(ss, 'LOCK', tmp_path / 'wrong/run.lock')
    store = ss.StateStore('test', root)
    before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file()}
    with pytest.raises(RuntimeError, match='injected'):
        with store.commit(['state/same.txt', 'data/same.txt', 'data/new.txt']) as tx:
            assert (root / 'state/run.lock').exists(), 'lock must use instance root'
            tx.write_text(root / 'state/same.txt', 'changed1')
            tx.write_text(root / 'data/same.txt', 'changed2')
            tx.write_text(root / 'data/new.txt', 'new')
            tx.write_text(root / 'state/publish-log.jsonl', 'broken')
            tx.write_text(root / 'state/run-manifest.json', '{}')
            raise RuntimeError('injected')
    for rel, content in before.items():
        assert (root / rel).read_bytes() == content
    assert not (root / 'data/new.txt').exists()
    assert not (root / 'state/run.lock').exists()
    assert not (tmp_path / 'wrong').exists()


def test_success_publishes_final_manifest_hash(tmp_path):
    (tmp_path / 'state').mkdir()
    manifest = tmp_path / 'state/run-manifest.json'
    manifest.write_text('{"output_hashes":{}}')
    store = ss.StateStore('success', tmp_path)
    with store.commit(['data.txt']):
        store.write_text(tmp_path / 'data.txt', 'real-fixture')
    rows = store.read_jsonl('publish-log.jsonl')
    final = [r for r in rows if r.get('artifact') == 'state/run-manifest.json']
    assert final, 'manifest changes must be version-published too'
    assert final[-1]['hash'] == 'sha256:' + hashlib.sha256(manifest.read_bytes()).hexdigest()


def test_publish_failure_after_ledger_replace_restores_all_original_bytes(tmp_path, monkeypatch):
    """A failed hash publication cannot strand an alert ledger ahead of its witness."""
    state = tmp_path / 'state'
    state.mkdir()
    ledger = state / 'alert-ledger.jsonl'
    ledger.write_text('{"alert_id":"A-OLD"}\n')
    publication = state / 'publish-log.jsonl'
    publication.write_text('')
    manifest = state / 'run-manifest.json'
    manifest.write_text(json.dumps({'output_hashes': {'state/alert-ledger.jsonl': 'old'}}))
    before = {p: p.read_bytes() for p in (ledger, publication, manifest)}
    original_version_log = ss.StateStore._version_log

    def fail_after_metadata(self, touched, snap):
        original_version_log(self, touched, snap)
        raise RuntimeError('injected after metadata publication')

    monkeypatch.setattr(ss.StateStore, '_version_log', fail_after_metadata)
    store = ss.StateStore('alert-fault', tmp_path)
    with pytest.raises(RuntimeError, match='injected after metadata'):
        with store.commit([ledger]) as transaction:
            transaction.write_jsonl(ledger, [{'alert_id': 'A-NEW'}])
    assert {p: p.read_bytes() for p in before} == before
    assert not (state / 'run.lock').exists()


def test_same_second_commits_keep_distinct_snapshots(tmp_path, monkeypatch):
    fixed = ss._now()
    monkeypatch.setattr(ss, '_now', lambda: fixed)
    store = ss.StateStore('repeat', tmp_path)
    (tmp_path / 'item.txt').write_text('first')
    with store.commit(['item.txt']):
        store.write_text(tmp_path / 'item.txt', 'second')
    first = store.snapshot_dir
    with store.commit(['item.txt']):
        store.write_text(tmp_path / 'item.txt', 'third')
    assert store.snapshot_dir != first
    assert (first / 'item.txt').read_text() == 'first'


def test_write_requires_declared_transaction(tmp_path):
    store = ss.StateStore('guard', tmp_path)
    with pytest.raises(PermissionError):
        store.write_text(tmp_path / 'outside.txt', 'no')
    with store.commit(['allowed.txt']):
        with pytest.raises(PermissionError):
            store.write_text(tmp_path / 'undeclared.txt', 'no')


def test_retire_file_is_logged_and_snapshot_backed(tmp_path):
    (tmp_path / 'state').mkdir()
    (tmp_path / 'old.csv').write_text('unvalidated score')
    (tmp_path / 'state/run-manifest.json').write_text(json.dumps({'output_hashes': {'old.csv': 'old'}, 'as_of': 'unchanged'}))
    store = ss.StateStore('retire', tmp_path)
    with store.commit(['old.csv']):
        store.delete('old.csv', reason='unvalidated derived ranking retired')
    assert not (tmp_path / 'old.csv').exists()
    row = next(r for r in store.read_jsonl('publish-log.jsonl') if r['artifact'] == 'old.csv')
    assert row['status'] == 'retired'
    assert row['reason']
    archived = tmp_path / row['archive']
    assert archived.read_text() == 'unvalidated score'
    assert row['hash'] == 'sha256:' + hashlib.sha256(archived.read_bytes()).hexdigest()
    manifest = store.read_json('run-manifest.json')
    assert 'old.csv' not in manifest['output_hashes']
    assert manifest['as_of'] == 'unchanged'


@pytest.mark.parametrize('target', ['undeclared.txt', 'state/seen.jsonl', '../outside.txt'])
def test_retire_refuses_undeclared_or_core_targets(tmp_path, target):
    (tmp_path / 'state').mkdir()
    (tmp_path / 'state/seen.jsonl').write_text('history')
    store = ss.StateStore('guard', tmp_path)
    with store.commit(['allowed.txt', 'state/seen.jsonl']):
        with pytest.raises(PermissionError):
            store.delete(target, reason='not allowed')
    assert (tmp_path / 'state/seen.jsonl').read_text() == 'history'


def test_retire_rolls_back_deleted_file_on_failure(tmp_path):
    (tmp_path / 'old.txt').write_text('original')
    store = ss.StateStore('rollback', tmp_path)
    with pytest.raises(RuntimeError):
        with store.commit(['old.txt']):
            store.delete('old.txt', reason='retire')
            raise RuntimeError('injected')
    assert (tmp_path / 'old.txt').read_text() == 'original'
    assert not (tmp_path / 'state/publish-log.jsonl').exists()


def test_external_target_rejected_before_lock(tmp_path):
    root = tmp_path / 'repo'
    root.mkdir()
    outside = tmp_path / 'outside.txt'
    store = ss.StateStore('guard', root)
    with pytest.raises(ValueError):
        with store.commit([outside]):
            pass
    assert not (root / 'state/run.lock').exists()
