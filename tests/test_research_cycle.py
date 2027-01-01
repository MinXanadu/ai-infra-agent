import sys,importlib,json,hashlib,copy
from pathlib import Path
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from test_driver_model import sample


def runner():
    assert importlib.util.find_spec('research_cycle'), 'Missing research-to-model runtime'
    return importlib.import_module('research_cycle')


def case(root):
    data=b'{"actual_units": 15}'
    (root/'source.json').write_bytes(data)
    m=sample()
    m.update(case_id='TEST-DELIVERY',version=1,question='Will delivery clear demand?',as_of='2026-09-07',period='2026Q4',
             hypothesis='supply sufficient',alternative='delivery delayed',decision='capacity planning',
             invalidation='new source revises output',target={'node':'demand','operator':'ge','threshold':35},
             evidence={'s1':{'path':'source.json','sha256':hashlib.sha256(data).hexdigest()}},
             scope='single platform; GB; matched period',review_on='2027-01-15',outcome_contract={'metric':'demand','unit':'GB','source_route':'quarterly disclosure'})
    for inp in m['inputs'].values(): inp['evidence']=['s1']
    m['inputs']['units']['binding']={'evidence':'s1','pointer':['actual_units']}
    return m


def test_reader_view_binds_exact_run_and_avoids_false_precision(tmp_path):
    mod = runner()
    c = case(tmp_path)
    result = mod.run_case(c, tmp_path)
    result['analysis']['target']['base'] = 1.234567891
    result['analysis']['sensitivity'][0]['break_even'] = 0.10807865168539321
    report = {'input_hash': 'fixture-exact-run', 'results': [result]}
    text = mod.render(report)
    assert 'fixture-exact-run' in text
    assert '版本：1' in text
    assert 'research-current.json' in text
    assert '1.234567' not in text and '0.108078' not in text
    assert report['results'][0]['analysis']['target']['base'] == 1.234567891


def test_run_binds_real_snapshot_and_returns_next_decision(tmp_path):
    c=case(tmp_path)
    result=runner().run_case(c,tmp_path)
    assert result['status']=='analyzed'
    assert result['analysis']['target']['base']==30
    assert result['analysis']['target']['kind']=='estimated'
    assert result['case_id']==c['case_id']


def test_withdrawn_or_changed_evidence_blocks_not_silent_reuse(tmp_path):
    c=case(tmp_path);(tmp_path/'source.json').write_text('{"actual_units":999}')
    r=runner().run_case(c,tmp_path)
    assert r['status']=='blocked_evidence' and r.get('analysis') is None


def test_case_cutoff_cannot_precede_its_published_evidence(tmp_path):
    c=case(tmp_path)
    c['evidence']['s1']['published_at']='2026-09-08'
    r=runner().run_case(c,tmp_path)
    assert r['status']=='blocked_evidence'
    assert 'as_of' in r['reason']
    c['as_of']='2026-09-08'
    assert runner().run_case(c,tmp_path)['status']=='analyzed'


def test_case_cutoff_cannot_precede_known_first_available_date(tmp_path):
    c=case(tmp_path)
    c['evidence']['s1']['first_available']='2026-09-08'
    r=runner().run_case(c,tmp_path)
    assert r['status']=='blocked_evidence'
    assert 'as_of' in r['reason']


def test_portfolio_run_publishes_once_and_tracks_changed_forecast(tmp_path):
    c=case(tmp_path)
    mod=runner()
    mod.register_case(c,tmp_path)
    first=mod.run_portfolio(tmp_path,apply=True)
    assert first['changed'] is True and first['results'][0]['analysis']['target']['base']==30
    ledger=(tmp_path/'state/publish-log.jsonl').read_bytes()
    again=mod.run_portfolio(tmp_path,apply=True)
    assert again['changed'] is False
    assert (tmp_path/'state/publish-log.jsonl').read_bytes()==ledger
    old=json.loads((tmp_path/'data/research/cases/TEST-DELIVERY.json').read_text())
    c['version']=2;c['revision_of']=mod.digest(old);c['inputs']['bom'].update(low=3,base=3,high=3)
    mod.register_case(c,tmp_path)
    second=mod.run_portfolio(tmp_path,apply=True)
    assert second['results'][0]['delta_base']==15
    assert second['results'][0]['previous_verdict']=='assumption_sensitive'
    assert len(list((tmp_path/'output/research-history').glob('*.json')))==2
    assert (tmp_path/'output/research-current.md').exists()
    assert 'research-history/' in (tmp_path/'output/research-current.md').read_text()
    assert (tmp_path / second['snapshot']).is_file()
    assert second['cases'][0]['version']==2
    assert second['results'][0]['due_review'] is False



def test_same_version_cannot_be_rewritten(tmp_path):
    c=case(tmp_path);mod=runner();mod.register_case(c,tmp_path)
    c['inputs']['bom']['base']=9
    with pytest.raises(ValueError): mod.register_case(c,tmp_path)


def test_evidence_revalidation_happens_even_if_case_unchanged(tmp_path):
    c=case(tmp_path);mod=runner();mod.register_case(c,tmp_path);mod.run_portfolio(tmp_path,apply=True)
    (tmp_path/'source.json').write_text('changed')
    r=mod.run_portfolio(tmp_path,apply=True)
    assert r['results'][0]['status']=='blocked_evidence'
    assert r['changed'] is True


def test_observation_review_cannot_score_future_or_mismatched_units(tmp_path):
    mod=runner();c=case(tmp_path);result=mod.run_case(c,tmp_path)
    outcome={'value':32,'unit':'GB','period':'2026Q4','evidence':['source.json'],'observed_at':'2027-01-16'}
    assert mod.review_numeric(c,result,outcome,'2026-09-07')['status']=='pending'
    scored=mod.review_numeric(c,result,outcome,'2027-01-16')
    assert scored['absolute_error']==2 and scored['inside_envelope'] is True
    outcome['unit']='MW'
    assert mod.review_numeric(c,result,outcome,'2027-01-16')['status']=='blocked'


def test_cli_checks_currentness_and_provides_compact_work_queue(tmp_path):
    import subprocess
    c=case(tmp_path);mod=runner();mod.register_case(c,tmp_path)
    script=Path(mod.__file__)
    cmd=[sys.executable,str(script),'--root',str(tmp_path),'--check-current','--brief']
    assert subprocess.run(cmd,capture_output=True).returncode==1
    mod.run_portfolio(tmp_path,apply=True)
    p=subprocess.run(cmd,capture_output=True,text=True)
    assert p.returncode==0,p.stdout+p.stderr
    assert 'cases' not in json.loads(p.stdout)
    p=subprocess.run([sys.executable,str(script),'--root',str(tmp_path),'--review','--as-of','2026-09-07'],capture_output=True,text=True)
    assert p.returncode==0,p.stderr
    assert json.loads(p.stdout)['resolved']==0



def test_named_joint_scenarios_exercise_interaction_not_just_one_driver():
    m=sample();m['target']={'node':'demand','threshold':35,'operator':'ge'}
    m['scenarios']={'demand_shock':{'units':20,'bom':3}}
    from driver_model import analyze
    assert analyze(m)['scenarios']['demand_shock']['base']==60


def test_history_review_scores_original_versions_not_latest_only(tmp_path):
    c=case(tmp_path);mod=runner();mod.register_case(c,tmp_path);mod.run_portfolio(tmp_path,apply=True)
    outcomes={'TEST-DELIVERY':{'value':32,'unit':'GB','period':'2026Q4','evidence':['s1'],'observed_at':'2027-01-16','sources':c['evidence']}}
    r=mod.review_history(tmp_path,outcomes,'2027-01-16')
    assert r['resolved']==1 and r['results'][0]['absolute_error']==2
    (tmp_path/'source.json').write_text('mutated')
    assert mod.review_history(tmp_path,outcomes,'2027-01-16')['resolved']==0





def test_unpublished_registration_versions_are_not_lost(tmp_path):
    c=case(tmp_path);mod=runner();mod.register_case(c,tmp_path)
    c2=copy.deepcopy(c);c2.update(version=2,revision_of=mod.digest(c));c2['inputs']['units']['high']=22
    mod.register_case(c2,tmp_path);mod.run_portfolio(tmp_path,apply=True)
    review=mod.review_history(tmp_path,{},'2027-01-16')
    assert {r['version'] for r in review['results']}=={1,2}


def test_retrospective_snapshot_cannot_be_scored_as_forecast(tmp_path,monkeypatch):
    import datetime
    class LateRegistration(datetime.datetime):
        @classmethod
        def now(cls,tz=None): return cls(2027,1,20,12,tzinfo=tz)
    monkeypatch.setattr(datetime,'datetime',LateRegistration)
    c=case(tmp_path);mod=runner();mod.register_case(c,tmp_path);mod.run_portfolio(tmp_path,apply=True)
    outcomes={'TEST-DELIVERY':{'value':32,'unit':'GB','period':'2026Q4','evidence':['s1'],'observed_at':'2027-01-16','sources':c['evidence']}}
    review=mod.review_history(tmp_path,outcomes,'2027-01-21')
    assert review['resolved']==0
