"""Mechanism research must not invent a threshold to enter the research loop."""
import copy
import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from research_cycle import register_case, run_case, run_portfolio, review_history


def mechanism_case(root):
    raw = b'operator says planned, not commissioned'
    (root / 'primary.txt').write_bytes(raw)
    return {
        'case_id': 'MECHANISM-TEST', 'version': 1,
        'method': 'mechanism', 'question': 'Does a contract prove capacity exists?',
        'hypothesis': 'contracts can secure future supply',
        'alternative': 'financing could fail before operation',
        'decision': 'treat supply as conditional until commissioned',
        'invalidation': 'verified operation and delivered workload',
        'scope': 'one operator', 'as_of': '2026-09-20',
        'period': '2026Q4', 'review_on': '2027-01-15',
        'outcome_contract': {'metric': 'commissioning status', 'source_route': 'utility and operator'},
        'evidence': {'primary': {'path': 'primary.txt', 'sha256': hashlib.sha256(raw).hexdigest()}},
        'evidence_assessment': [{
            'claim': 'The operator reports a plan, not delivered service',
            'status': 'company_reported', 'evidence': ['primary'],
            'implication': 'future supply conditional',
            'alternative': 'power or financing may slip',
            'falsifier': 'dated independent commissioning record',
            'next_query': 'utility energization record'}],
    }


def test_mechanism_case_registers_and_renders_without_numeric_fiction(tmp_path):
    c = mechanism_case(tmp_path)
    register_case(c, tmp_path)
    report = run_portfolio(tmp_path, apply=True)
    result = report['results'][0]
    assert result['status'] == 'analyzed'
    assert result['method'] == 'mechanism'
    assert result['analysis'] is None
    assert result['evidence_assessment'][0]['claim'] == c['evidence_assessment'][0]['claim']
    text = (tmp_path / 'output/research-current.md').read_text()
    assert '条件机制研究' in text
    assert 'operator' in text
    assert '输出摆幅' not in text
    assert review_history(tmp_path, {}, '2027-01-16')['resolved'] == 0


def test_mechanism_case_cannot_be_empty_or_smuggle_numeric_model(tmp_path):
    c = mechanism_case(tmp_path)
    del c['evidence_assessment']
    assert run_case(c, tmp_path)['status'] == 'blocked_evidence'
    c = mechanism_case(tmp_path)
    c['target'] = {'node': 'made_up', 'operator': 'ge', 'threshold': 10}
    assert run_case(c, tmp_path)['status'] == 'blocked_evidence'


def test_mechanism_case_rechecks_source_and_qualitative_revision(tmp_path):
    c = mechanism_case(tmp_path)
    register_case(c, tmp_path)
    run_portfolio(tmp_path, apply=True)
    second = copy.deepcopy(c)
    from research_cycle import digest
    second.update(version=2, revision_of=digest(c), decision='wait for commissioning evidence')
    register_case(second, tmp_path)
    updated = run_portfolio(tmp_path, apply=True)['results'][0]
    assert updated['change_summary']['decision_changed'] is True
    assert updated['delta_base'] is None
    (tmp_path / 'primary.txt').write_text('changed')
    assert run_case(second, tmp_path)['status'] == 'blocked_evidence'
