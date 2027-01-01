import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from test_research_cycle import case
from research_cycle import run_case, render


def test_evidence_assessment_rejects_unregistered_source(tmp_path):
    c = case(tmp_path)
    c['evidence_assessment'] = [{
        'claim': 'Named site is in operation according to operator',
        'status': 'company_reported', 'evidence': ['unknown'],
        'implication': 'Not an independently measured accepted MW',
        'alternative': 'Only part of the site is live',
        'falsifier': 'Customer acceptance identifies no production load',
        'next_query': 'Utility and customer acceptance records',
    }]
    r = run_case(c, tmp_path)
    assert r['status'] == 'blocked_evidence'
    assert 'assessment evidence' in r['reason']


def test_assessment_reaches_reader_and_cron_without_fake_numeric_calibration(tmp_path, capsys, monkeypatch):
    from research_cycle import register_case, run_portfolio
    import research_tick
    c = case(tmp_path)
    assessment = {'claim': 'Operator reports first racks live', 'status': 'company_reported',
                  'evidence': ['s1'], 'implication': 'Site mechanism now has a real milestone',
                  'alternative': 'Partial racks only', 'falsifier': 'Customer retracts operation',
                  'next_query': 'Obtain accepted IT MW'}
    c['evidence_assessment'] = [assessment]
    register_case(c, tmp_path)
    report = run_portfolio(tmp_path, apply=True)
    assert report['results'][0].get('evidence_assessment') == [assessment]
    assert assessment['claim'] in render(report)
    monkeypatch.setattr(sys, 'argv', ['research_tick', '--root', str(tmp_path)])
    research_tick.main()
    import json
    output = json.loads(capsys.readouterr().out)
    assert output['research'][0]['evidence_assessment'] == [assessment]


def test_scope_change_does_not_masquerade_as_industry_delta(tmp_path):
    import copy
    from research_cycle import register_case, run_portfolio, digest
    c = case(tmp_path)
    register_case(c, tmp_path)
    run_portfolio(tmp_path, apply=True)
    revised = copy.deepcopy(c)
    revised.update(version=2, revision_of=digest(c), period='different-cohort', scope='real named product not old normalized fixture')
    register_case(revised, tmp_path)
    result = run_portfolio(tmp_path)['results'][0]
    assert result['delta_base'] is None
    assert result['comparison_status'] == 'scope_changed_not_comparable'


def test_compact_cron_context_keeps_every_case_within_injection_limit(tmp_path, capsys, monkeypatch):
    import copy, json
    import research_tick
    from research_cycle import register_case
    for i in range(8):
        c=case(tmp_path); c['case_id']='TEST-'+str(i)
        register_case(c,tmp_path)
    monkeypatch.setattr(sys,'argv',['research_tick','--root',str(tmp_path),'--compact'])
    research_tick.main()
    text=capsys.readouterr().out
    data=json.loads(text)
    assert len(text)<=3500
    assert data['case_count']==8
    assert {x['case_id'] for x in data['research']}=={'TEST-'+str(i) for i in range(8)}
    assert data['detail_required'] is True
