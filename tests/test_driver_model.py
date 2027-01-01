import sys
from pathlib import Path
import importlib
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))

def engine():
    assert importlib.util.find_spec('driver_model'), 'Missing executable driver model'
    return importlib.import_module('driver_model')

def sample():
    return {'inputs': {'units': {'low': 10, 'base': 15, 'high': 20, 'unit':'unit', 'kind':'estimated', 'rationale':'fixture range'}, 'bom': {'low':2,'base':2,'high':2,'unit':'GB/unit','kind':'reported','rationale':'fixture'}}, 'nodes': {'demand':{'op':'mul','args':['units','bom'],'unit':'GB'}}}

def test_interval_propagates_estimate_without_promoting_to_fact():
    out=engine().evaluate(sample())
    assert out['demand']['low']==20 and out['demand']['base']==30 and out['demand']['high']==40
    assert out['demand']['kind']=='estimated'
    assert out['demand']['unit']=='GB'

import pytest

@pytest.mark.parametrize('op,unit,expected', [('div','1',(5,7.5,10)),('sub','unit',(8,13,18)),('add','unit',(12,17,22)),('min','unit',(2,2,2))])
def test_operations(op,unit,expected):
    m=sample();m['inputs']['bom']['unit']='unit'
    m['nodes']['demand'].update(op=op,unit=unit)
    v=engine().evaluate(m)['demand']
    assert tuple(v[k] for k in ('low','base','high'))==expected

@pytest.mark.parametrize('error', ['zero_divisor','cycle','wrong_unit','bad_range','missing_input','nonfinite','no_rationale'])
def test_bad_models_rejected(error):
    m=sample()
    if error=='zero_divisor':
        m['inputs']['bom'].update(low=0);m['nodes']['demand']['op']='div'
    if error=='cycle': m['nodes']['demand']['args']=['demand','bom']
    if error=='wrong_unit': m['nodes']['demand']['unit']='MW'
    if error=='bad_range': m['inputs']['units']['low']=99
    if error=='missing_input': m['nodes']['demand']['args']=['absent','bom']
    if error=='nonfinite': m['inputs']['units']['base']=float('nan')
    if error=='no_rationale': del m['inputs']['units']['rationale']
    with pytest.raises(ValueError): engine().evaluate(m)


def test_forward_references_are_resolved():
    m=sample();m['nodes']={'double':{'op':'add','args':['demand','demand'],'unit':'GB'},**m['nodes']}
    assert engine().evaluate(m)['double']['base']==60


def test_decision_threshold_and_research_priority():
    m=sample();m['target']={'node':'demand','threshold':35,'operator':'ge'}
    m['inputs']['units']['research']={'query':'actual customer shipment units','source_route':'issuer disclosure','observable':'units'}
    result=engine().analyze(m)
    assert result['verdict']=='assumption_sensitive'
    assert result['sensitivity'][0]['input']=='units'
    assert result['sensitivity'][0]['swing']==20
    assert result['sensitivity'][0]['break_even']==pytest.approx(17.5)
    assert result['research_queue'][0]['query']=='actual customer shipment units'
    assert result['range_semantics']=='envelope_not_probability'


def test_robust_result_and_no_crossing():
    m=sample();m['target']={'node':'demand','threshold':5,'operator':'ge'}
    r=engine().analyze(m)
    assert r['verdict']=='above_threshold'
    assert r['sensitivity'][0]['break_even'] is None




def test_exact_unit_constants_do_not_turn_facts_into_scenarios():
    m=sample();m['inputs']['units']['kind']='reported'
    m['inputs']['bom'].update(kind='constant',low=3,base=3,high=3)
    assert engine().evaluate(m)['demand']['kind']=='derived'
    m['inputs']['bom']['high']=4
    with pytest.raises(ValueError,match='constant'):
        engine().evaluate(m)
