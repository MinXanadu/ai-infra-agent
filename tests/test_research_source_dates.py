"""Undated source bytes cannot silently imply historical availability."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from test_research_cycle import case, runner


def test_undated_evidence_is_explicitly_exposed_not_invented(tmp_path):
    c = case(tmp_path)
    mod = runner()
    result = mod.run_case(c, tmp_path)
    assert result['evidence_date_gaps'] == ['s1']
    mod.register_case(c, tmp_path)
    report = mod.run_portfolio(tmp_path)
    assert '公开日期/首次可得日未核：s1' in mod.render(report)
    c['evidence']['s1']['published_at'] = '2026-09-01'
    assert mod.run_case(c, tmp_path)['evidence_date_gaps'] == []
