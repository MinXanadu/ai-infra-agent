"""Deterministic driver DAG with dimensional gates and uncertainty envelopes.
No eval, probability claims, imputed missing facts or automatic causal calibration.
Units use * and / with atomic symbols; scaling must be an explicit input.
Shared-driver dependence can widen envelopes: these are not confidence intervals.
"""
import itertools
import math
import re
from collections import Counter

KINDS = {'reported': 0, 'derived': 0, 'constant': 0, 'estimated': 1, 'scenario': 2}


def dimension(unit):
    if not isinstance(unit, str) or not re.fullmatch(r'[A-Za-z0-9_]+(?:[*/][A-Za-z0-9_]+)*', unit):
        raise ValueError('invalid unit')
    result = Counter()
    parts = re.split(r'([*/])', unit)
    sign = 1
    for token in parts:
        if token in ('*','/'):
            sign = 1 if token == '*' else -1
        elif token != '1':
            result[token] += sign
    return {k:v for k,v in result.items() if v}


def evaluate(model, overrides=None):
    values = {k: dict(v) for k,v in model['inputs'].items()}
    if set(values) & set(model['nodes']):
        raise ValueError('duplicate input/node')
    for key,value in (overrides or {}).items():
        if key not in values:
            raise ValueError('unknown override')
        values[key].update(low=value,base=value,high=value)
    for key,v in values.items():
        if v.get('kind') not in KINDS or not v.get('rationale'):
            raise ValueError('kind and rationale required: '+key)
        nums = [v.get(k) for k in ('low','base','high')]
        if any(type(x) not in (int,float) or not math.isfinite(x) for x in nums):
            raise ValueError('missing/nonfinite input: '+key)
        if not nums[0] <= nums[1] <= nums[2]:
            raise ValueError('unordered bounds: '+key)
        if v['kind']=='constant' and nums[0]!=nums[2]: raise ValueError('constant must be exact')
        dimension(v.get('unit'))
    pending = dict(model['nodes'])
    while pending:
        progress = False
        for key,node in list(pending.items()):
            refs = node.get('args', [])
            if len(refs) != 2:
                raise ValueError('exactly two arguments required')
            if any(x not in values for x in refs):
                continue
            a,b = (values[x] for x in refs)
            op = node.get('op')
            da,db = dimension(a['unit']),dimension(b['unit'])
            if op in ('add','sub','min','max'):
                if da != db: raise ValueError('incompatible operand units: '+key)
                target = da
            elif op in ('mul','div'):
                target = dict(da)
                for d,n in db.items(): target[d] = target.get(d,0) + n*(1 if op=='mul' else -1)
                target = {d:n for d,n in target.items() if n}
            else:
                raise ValueError('unsupported operation: '+str(op))
            if target != dimension(node.get('unit')):
                raise ValueError('output unit mismatch: '+key)
            if op=='div' and b['low'] <= 0 <= b['high']:
                raise ValueError('divisor interval contains zero: '+key)
            def calc(x,y):
                if op=='mul': return x*y
                if op=='div': return x/y
                if op=='add': return x+y
                if op=='sub': return x-y
                if op=='min': return min(x,y)
                return max(x,y)
            bounds = [calc(x,y) for x,y in itertools.product((a['low'],a['high']),(b['low'],b['high']))]
            base = calc(a['base'],b['base'])
            if not all(math.isfinite(x) for x in bounds+[base]): raise ValueError('nonfinite output')
            kind = max((a['kind'],b['kind']), key=lambda x: KINDS[x])
            values[key] = {'low':min(bounds),'base':base,'high':max(bounds),
                           'unit':node['unit'],'kind':'derived' if KINDS[kind]==0 else kind}
            del pending[key];progress=True
        if not progress: raise ValueError('cycle or missing dependency: '+','.join(pending))
    return values


def analyze(model):
    values = evaluate(model)
    target = model['target']
    node,threshold = target['node'],target['threshold']
    if target.get('operator') not in ('ge','le') or type(threshold) not in (int,float) or not math.isfinite(threshold):
        raise ValueError('finite ge/le decision threshold required')
    result = values[node]
    if target['operator']=='le':
        verdict = 'within_ceiling' if result['high'] <= threshold else ('exceeds_ceiling' if result['low'] > threshold else 'assumption_sensitive')
    else:
        verdict = 'above_threshold' if result['low'] >= threshold else ('below_threshold' if result['high'] < threshold else 'assumption_sensitive')
    sensitivity = []
    for name,v in model['inputs'].items():
        if v['low'] == v['high']: continue
        def output(x): return evaluate(model,{name:x})[node]['base']
        low,high = v['low'],v['high']
        ylow,yhigh = output(low),output(high)
        crossing = None
        # Only report a bracketed monotone slice crossing. Not a global inverse.
        grid = [output(low+(high-low)*i/16) for i in range(17)]
        monotone = all(a<=b for a,b in zip(grid,grid[1:])) or all(a>=b for a,b in zip(grid,grid[1:]))
        if monotone and min(ylow,yhigh)<=threshold<=max(ylow,yhigh) and ylow!=yhigh:
            a,b=low,high
            for _ in range(60):
                mid=(a+b)/2
                if (output(mid)<threshold)==(ylow<threshold): a=mid
                else: b=mid
            crossing=(a+b)/2
        sensitivity.append({'input':name,'unit':v['unit'],'swing':abs(yhigh-ylow),
                            'output_low_input':ylow,'output_high_input':yhigh,'break_even':crossing,
                            'kind':v['kind'],'rationale':v['rationale']})
    sensitivity.sort(key=lambda r:(r['break_even'] is not None,r['swing']),reverse=True)
    queue=[]
    for row in sensitivity:
        research=model['inputs'][row['input']].get('research')
        if research:
            queue.append({**research,'input':row['input'],'decision_crossing':row['break_even'],
                          'output_swing':row['swing'],'priority_method':'crossing_then_OAT_swing_not_expected_information_gain'})
    return {'target':result,'verdict':verdict,'operator':target['operator'],'threshold':threshold,'values':values,
            'sensitivity':sensitivity,'research_queue':queue,
            'range_semantics':'envelope_not_probability',
            'scenarios':{name:evaluate(model,overrides)[node] for name,overrides in model.get('scenarios',{}).items()},
            'sensitivity_semantics':'one_input_at_a_time_others_at_base; interactions may be missed'}
