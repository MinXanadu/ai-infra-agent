import importlib.util
from pathlib import Path
import pytest

MODULE = Path(__file__).resolve().parents[1] / 'scripts/forecast_review.py'

def load():
    assert MODULE.exists(), 'forecast review feature is missing'
    spec = importlib.util.spec_from_file_location('forecast_review', MODULE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_binary_outcome_scores_against_fixed_baseline():
    p = {'prediction_id':'test', 'kind':'binary', 'probability':0.7,
         'baseline_probability':0.5,'registered_at':'2026-09-06T00:00:00+00:00',
         'deadline':'2026-10-01T00:00:00+00:00'}
    o = {'prediction_id':'test','outcome':True,'resolved_at':'2026-10-02T00:00:00+00:00',
         'evidence':['official source archive']}
    r = load().review(p, o, '2026-10-03T00:00:00+00:00', '2026-09-06T00:05:00+00:00')
    assert r['status'] == 'resolved'
    assert r['brier'] == pytest.approx(0.09)
    assert r['baseline_brier'] == pytest.approx(0.25)


@pytest.mark.parametrize('change,expected', [
    ('no_outcome','pending'), ('overdue','awaiting_evidence'),
    ('early','blocked'), ('no_evidence','blocked'), ('unknown','awaiting_evidence'),
    ('wrong_id','blocked'), ('bad_probability','blocked'), ('late_registration','blocked'),
    ('naive_date','blocked'), ('future_outcome','blocked'), ('numeric_outcome','blocked'),
    ('interval','blocked'), ('nan','blocked')])
def test_does_not_manufacture_a_score(change, expected):
    p = {'prediction_id':'test', 'kind':'binary', 'probability':0.7,
         'baseline_probability':0.5,'registered_at':'2026-09-06T00:00:00+00:00',
         'deadline':'2026-10-01T00:00:00+00:00'}
    o = {'prediction_id':'test','outcome':True,'resolved_at':'2026-10-02T00:00:00+00:00',
         'evidence':['official source archive']}
    now = '2026-10-03T00:00:00+00:00'
    if change == 'no_outcome': o = None; now = '2026-09-07T00:00:00+00:00'
    if change == 'overdue': o = None
    if change == 'early': o['resolved_at'] = '2026-09-20T00:00:00+00:00'
    if change == 'no_evidence': o['evidence'] = []
    if change == 'unknown': o['outcome'] = None
    if change == 'wrong_id': o['prediction_id'] = 'wrong'
    if change == 'bad_probability': p['probability'] = 1.2
    if change == 'late_registration': p['registered_at'] = '2026-10-02T00:00:00+00:00'
    if change == 'naive_date': p['registered_at'] = '2026-09-06'
    if change == 'future_outcome': o['resolved_at'] = '2026-12-01T00:00:00+00:00'
    if change == 'numeric_outcome': o['outcome'] = 1
    if change == 'interval': p['kind'] = 'interval'
    if change == 'nan': p['probability'] = float('nan')
    r = load().review(p, o, now)
    assert r['status'] == expected
    assert r['brier'] is None


def test_cli_reads_pending_forecast_and_refuses_duplicate_ids(tmp_path):
    import json, subprocess, sys
    root = tmp_path
    d = root / 'data/jsonl'
    d.mkdir(parents=True)
    p = {'prediction_id':'test', 'kind':'binary','probability':0.7,
         'baseline_probability':0.5,'registered_at':'2026-09-06T00:00:00+00:00',
         'deadline':'2026-10-01T00:00:00+00:00'}
    path = d/'predictions.jsonl'
    path.write_text(json.dumps(p)+'\n')
    (d/'prediction-outcomes.jsonl').write_text('')
    cmd = [sys.executable,str(MODULE),'--root',str(root),'--as-of','2026-09-07T00:00:00+00:00']
    run = subprocess.run(cmd,capture_output=True,text=True)
    assert run.returncode == 0
    assert run.stdout.strip(), 'CLI review output is missing'
    report = json.loads(run.stdout)
    assert report['results'][0]['status'] == 'pending'
    assert report['resolved_count'] == 0
    path.write_text((json.dumps(p)+'\n')*2)
    run = subprocess.run(cmd,capture_output=True,text=True)
    assert run.returncode != 0


def test_cli_blocks_score_without_a_predeadline_byte_matched_publication(tmp_path):
    import hashlib, json, subprocess, sys
    root = tmp_path
    (root/'data/jsonl').mkdir(parents=True)
    (root/'state').mkdir()
    prediction = {'prediction_id':'test','kind':'binary','probability':1.0,
                  'baseline_probability':0.5,'registered_at':'2026-09-01T00:00:00+00:00',
                  'deadline':'2026-09-10T00:00:00+00:00'}
    outcome = {'prediction_id':'test','outcome':True,'resolved_at':'2026-09-11T00:00:00+00:00',
               'evidence':['official archive']}
    raw = json.dumps(prediction)+'\n'
    (root/'data/jsonl/predictions.jsonl').write_text(raw)
    (root/'data/jsonl/prediction-outcomes.jsonl').write_text(json.dumps(outcome)+'\n')
    entry = {'artifact':'data/jsonl/predictions.jsonl',
             'hash':'sha256:'+hashlib.sha256(raw.encode()).hexdigest(),
             'ts':'2026-09-12T00:00:00+00:00'}
    ledger = root/'state/publish-log.jsonl'
    ledger.write_text(json.dumps(entry)+'\n')
    cmd = [sys.executable,str(MODULE),'--root',str(root),'--as-of','2026-09-23T00:00:00+00:00']
    late = subprocess.run(cmd,capture_output=True,text=True)
    assert late.returncode == 1
    assert json.loads(late.stdout)['results'][0]['status'] == 'blocked'
    entry['ts'] = '2026-09-06T00:00:00+00:00'
    ledger.write_text(json.dumps(entry)+'\n')
    early = subprocess.run(cmd,capture_output=True,text=True)
    assert early.returncode == 0
    assert json.loads(early.stdout)['results'][0]['status'] == 'resolved'


def test_changed_probability_needs_its_own_predeadline_publication(tmp_path):
    import hashlib, json
    mod = load()
    old = {'prediction_id':'test','kind':'binary','probability':0.1,
           'baseline_probability':0.5,'registered_at':'2026-09-01T00:00:00+00:00',
           'deadline':'2026-09-10T00:00:00+00:00'}
    current = {**old,'probability':1.0}
    root = tmp_path
    (root/'data/jsonl').mkdir(parents=True)
    (root/'state/snapshots/next/data/jsonl').mkdir(parents=True)
    earlier = json.dumps(old)+'\n'
    newer = json.dumps(current)+'\n'
    (root/'state/snapshots/next/data/jsonl/predictions.jsonl').write_text(earlier)
    (root/'data/jsonl/predictions.jsonl').write_text(newer)
    rows = [{'artifact':'data/jsonl/predictions.jsonl','hash':'sha256:'+hashlib.sha256(raw.encode()).hexdigest(), 'ts':ts}
            for raw,ts in [(earlier,'2026-09-06T00:00:00+00:00'), (newer,'2026-09-12T00:00:00+00:00')]]
    (root/'state/publish-log.jsonl').write_text(''.join(json.dumps(x)+'\n' for x in rows))
    first_seen = mod.first_verifiable_registration(root, [current])
    assert first_seen['test'] == '2026-09-12T00:00:00+00:00'
