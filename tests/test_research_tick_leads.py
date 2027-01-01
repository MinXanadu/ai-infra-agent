"""Cron injection must carry falsifiable research leads without dropping case coverage."""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from test_research_cycle import case
from research_cycle import register_case
import research_tick


def test_compact_tick_surfaces_recent_counterargument_and_preserves_every_case(tmp_path, monkeypatch, capsys):
    for i in range(7):
        c = case(tmp_path)
        c['case_id'] = f'CASE-{i}'
        c['as_of'] = f'2026-09-{10+i:02d}'
        c['evidence_assessment'] = [{
            'claim': f'Claim from case {i}', 'status': 'company_reported', 'evidence': ['s1'],
            'implication': 'conditional', 'alternative': f'Counterargument {i}',
            'falsifier': 'find actual deliveries', 'next_query': f'Independent check {i}',
        }]
        register_case(c, tmp_path)
    monkeypatch.setattr(sys, 'argv', ['research_tick', '--root', str(tmp_path), '--compact'])
    research_tick.main()
    text = capsys.readouterr().out
    data = json.loads(text)
    assert len(text) <= 3400
    assert {r['case_id'] for r in data['research']} == {f'CASE-{i}' for i in range(7)}
    assert data['leads'][0]['case_id'] == 'CASE-6'
    assert data['leads'][0]['alternative'] == 'Counterargument 6'
    assert data['leads'][0]['next_query'] == 'Independent check 6'
    assert data['detail_required'] is True


def test_compact_tick_bounds_oversized_leads_without_partial_case_index(tmp_path, monkeypatch, capsys):
    c = case(tmp_path)
    c['evidence_assessment'] = [{
        'claim': 'C' * 20000, 'status': 'observed', 'evidence': ['s1'],
        'implication': 'conditional', 'alternative': 'A' * 20000,
        'falsifier': 'falsify', 'next_query': 'N' * 20000,
    }]
    register_case(c, tmp_path)
    monkeypatch.setattr(sys, 'argv', ['research_tick', '--root', str(tmp_path), '--compact'])
    research_tick.main()
    text = capsys.readouterr().out
    data = json.loads(text)
    assert len(text) <= 3400
    assert data['research'][0]['case_id'] == c['case_id']
    assert data['status'] == 'analyzed'
