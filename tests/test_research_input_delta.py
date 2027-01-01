"""Changes in empirical drivers must be visible even when target verdict is unchanged."""
import copy
from test_research_cycle import case, runner


def test_case_driver_provenance_revision_is_visible_without_verdict_flip(tmp_path):
    mod = runner()
    c = case(tmp_path)
    mod.register_case(c, tmp_path)
    mod.run_portfolio(tmp_path, apply=True)
    revised = copy.deepcopy(c)
    revised['version'] = 2
    revised['revision_of'] = mod.digest(c)
    revised['inputs']['bom']['rationale'] = 'same conditional range, new reason after primary review'
    mod.register_case(revised, tmp_path)
    result = mod.run_portfolio(tmp_path)['results'][0]
    assert result['delta_base'] == 0
    assert result['input_delta'] == ['bom']
    assert result['change_summary']['numeric_changed'] is False


def test_case_driver_value_revision_visible_in_reader(tmp_path):
    mod = runner()
    c = case(tmp_path)
    mod.register_case(c, tmp_path)
    mod.run_portfolio(tmp_path, apply=True)
    revised = copy.deepcopy(c)
    revised['version'] = 2
    revised['revision_of'] = mod.digest(c)
    revised['inputs']['bom'].update(low=3, base=3, high=3)
    mod.register_case(revised, tmp_path)
    report = mod.run_portfolio(tmp_path)
    assert report['results'][0]['input_delta'] == ['bom']
    assert '驱动输入修订：bom' in mod.render(report)
