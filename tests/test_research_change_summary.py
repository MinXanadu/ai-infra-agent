from test_research_cycle import case, runner


def test_text_only_revision_is_visible_when_numeric_target_unchanged(tmp_path):
    mod=runner(); c=case(tmp_path)
    mod.register_case(c,tmp_path); mod.run_portfolio(tmp_path,apply=True)
    old=mod.digest(c); c['version']=2;c['revision_of']=old
    c['decision']='New evidence changes interpretation, not measured output'
    mod.register_case(c,tmp_path)
    r=mod.run_portfolio(tmp_path,apply=True)['results'][0]
    assert r['delta_base']==0
    assert r.get('change_summary')=={'previous_version':1,'numeric_changed':False,'decision_changed':True,'evidence_assessment_changed':False}
    text=mod.render({'results':[r]})
    assert '判断变化：是' in text
