"""Question-first research runtime; evidence -> driver model -> decision -> next query."""
import copy
import hashlib
import json
from pathlib import Path
from driver_model import analyze


def run_case(case, root):
    root=Path(root).resolve()
    result={'case_id':case.get('case_id'),'version':case.get('version'),'analysis':None}
    try:
        for key in ('question','hypothesis','alternative','decision','invalidation','scope','as_of','period','review_on','outcome_contract'):
            if not case.get(key): raise ValueError('missing research contract: '+key)
        method=case.get('method','quantitative')
        if method not in ('quantitative','mechanism'):
            raise ValueError('unsupported research method')
        if method=='mechanism':
            if any(key in case for key in ('inputs','nodes','target','scenarios')):
                raise ValueError('mechanism case cannot carry an uncomputed numeric model')
            if not case.get('evidence_assessment'):
                raise ValueError('mechanism case requires evidence assessments')
        import datetime
        if datetime.date.fromisoformat(case['review_on']) <= datetime.date.fromisoformat(case['as_of']):
            raise ValueError('review_on must follow as_of')
        model=copy.deepcopy(case)
        sources={}
        for name,ev in case['evidence'].items():
            for date_key in ('published_at', 'first_available'):
                date_value = ev.get(date_key)
                if date_value and datetime.date.fromisoformat(date_value[:10]) > datetime.date.fromisoformat(case['as_of']):
                    raise ValueError('evidence '+date_key+' after case as_of: '+name)
            path=(root/ev['path']).resolve()
            path.relative_to(root)
            data=path.read_bytes()
            if ev.get('status')=='withdrawn' or hashlib.sha256(data).hexdigest()!=ev['sha256']:
                raise ValueError('changed/withdrawn evidence: '+name)
            sources[name]=data
        for assessment in case.get('evidence_assessment', []):
            if not isinstance(assessment, dict) or any(not assessment.get(k) for k in ('claim','status','evidence','implication','alternative','falsifier','next_query')):
                raise ValueError('incomplete evidence assessment')
            if assessment['status'] not in ('company_reported','observed','derived','conditional','unresolved'):
                raise ValueError('invalid assessment status')
            if not isinstance(assessment['evidence'], list) or any(x not in sources for x in assessment['evidence']):
                raise ValueError('unbound assessment evidence')
            if method=='mechanism' and not assessment['evidence']:
                raise ValueError('mechanism assessment requires an evidence reference')
        for name,inp in model.get('inputs',{}).items():
            refs=inp.get('evidence',[])
            if inp['kind'] in ('reported','derived','estimated') and (not refs or any(x not in sources for x in refs)):
                raise ValueError('unbound evidence: '+name)
            if 'binding' in inp:
                binding=inp['binding'];value=json.loads(sources[binding['evidence']])
                for key in binding['pointer']: value=value[key]
                if inp['kind'] in ('reported','derived'):
                    inp.update(low=value,base=value,high=value)
                elif value!=inp['base']:
                    raise ValueError('range base does not match bound evidence: '+name)
        result.update(status='analyzed',method=method,
                      evidence_date_gaps=sorted(name for name,ev in case['evidence'].items()
                                                if not ev.get('published_at') and not ev.get('first_available')),
                      analysis=analyze(model) if method=='quantitative' else None,question=case['question'],
                      hypothesis=case['hypothesis'],alternative=case['alternative'],
                      decision=case['decision'],scope=case['scope'],period=case['period'],
                      invalidation=case['invalidation'],review_on=case['review_on'],
                      target_node=case['target']['node'] if method=='quantitative' else None,
                      evidence_assessment=copy.deepcopy(case.get('evidence_assessment', [])))
    except (OSError,ValueError,KeyError,TypeError) as exc:
        result.update(status='blocked_evidence',reason=str(exc))
    return result


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def verify_artifact(path, root):
    """Detect out-of-band edits against the local publication ledger, not a security boundary."""
    root=Path(root).resolve();path=Path(path).resolve();rel=str(path.relative_to(root))
    ledger=root/'state/publish-log.jsonl'
    rows=[json.loads(line) for line in ledger.read_text().splitlines() if line.strip()] if ledger.exists() else []
    expected=next((r.get('hash') for r in reversed(rows) if r.get('artifact')==rel),None)
    actual='sha256:'+hashlib.sha256(path.read_bytes()).hexdigest()
    if expected!=actual: raise ValueError('artifact integrity mismatch: '+rel)


def register_case(case,root):
    import re
    import datetime
    from state_store import StateStore
    root=Path(root)
    if not re.fullmatch(r'[A-Za-z0-9_-]+',case.get('case_id','')): raise ValueError('invalid case id')
    rel=Path('data/research/cases')/(case['case_id']+'.json')
    (root/rel).parent.mkdir(parents=True,exist_ok=True)
    archive=Path('data/research/versions')/case['case_id']/(str(case.get('version'))+'.json')
    (root/archive).parent.mkdir(parents=True,exist_ok=True)
    store=StateStore('research-case-register',root=root)
    with store.commit([rel,archive]):
        if (root/rel).exists(): verify_artifact(root/rel,root)
        old=json.loads((root/rel).read_text()) if (root/rel).exists() else None
        if type(case.get('version')) is not int or case['version']!=(old['version']+1 if old else 1):
            raise ValueError('case version must increment; original forecasts cannot be overwritten')
        if old and case.get('revision_of')!=digest(old): raise ValueError('revision_of must reference prior case hash')
        checked=run_case(case,root)
        if checked['status']!='analyzed': raise ValueError(checked.get('reason'))
        if (root/archive).exists(): raise ValueError('immutable case archive already exists')
        stamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
        store.write_text(rel,json.dumps(case,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
        store.write_text(archive,json.dumps({'generated_at':stamp,'cases':[case],
                         'results':[checked]},ensure_ascii=False,indent=2,allow_nan=False)+'\n')
    return {'registered':case['case_id'],'version':case['version']}


def render(report):
    def display(value):
        return '未形成' if value is None else format(value, '.3g')
    snapshot = report.get('snapshot', 'output/research-current.json').removeprefix('output/')
    lines=['# 当前研究判断：模型运行视图','',
           '区间是显式假设的包络，不是概率置信区间；结论仅在各自任务/期间成立。',
           '自然语言综合由研究员解释此计算结果，不以新闻汇总替代。',
           f'展示值约取3位有效数字，不代表测量/认识精度；精确门槛与完整输入见[同次计算JSON]({snapshot})。',
           '运行指纹：'+report.get('input_hash', '未登记'), '']
    for r in report['results']:
        lines += ['## '+r['case_id']+'：'+r.get('question',''), '']
        if r['status']!='analyzed':
            lines += ['证据阻断：'+r.get('reason',''), ''];continue
        if r.get('input_delta'):
            lines += ['驱动输入修订：'+', '.join(r['input_delta'])+'（须人工核口径；不等于目标值翻越）']
        if r.get('evidence_date_gaps'):
            lines += ['公开日期/首次可得日未核：'+', '.join(r['evidence_date_gaps'])+
                      '；不能把案卷as_of当成来源在该日已公开。']
        if r.get('method')=='mechanism':
            lines += [r['scope'], '期间：'+r['period'], '版本：'+str(r['version']),
                      '条件机制研究：不以未观测分母生成情景数值或假阈值。',
                      '假设：'+r['hypothesis'], '竞争解释：'+r['alternative'],
                      '决策用途：'+r['decision'], '推翻条件：'+r['invalidation'],
                      '回验时间：'+r['review_on'], '']
            for item in r['evidence_assessment']:
                lines += ['证据判断：'+item['claim']+' ['+item['status']+']',
                          '证据引用：'+', '.join(item['evidence']), '影响：'+item['implication'],
                          '竞争解释：'+item['alternative'], '反证：'+item['falsifier'],
                          '定向取证：'+item['next_query'], '']
            continue
        a=r['analysis'];v=a['target']
        lines += [r['scope'], '期间：'+r['period'], '版本：'+str(r['version']),
                  '假设：'+r['hypothesis'], '竞争解释：'+r['alternative'],
                  f"结果：{display(v['low'])} / {display(v['base'])} / {display(v['high'])} {v['unit']}（{v['kind']}）",
                  f"目标：{'≤' if a.get('operator')=='le' else '≥'} {display(a['threshold'])}；裁决：{a['verdict']}；较前版中心值变化：{display(r.get('delta_base'))}",
                  '版本比较：'+r.get('comparison_status','未形成比较'),
                  '决策用途：'+r['decision'], '推翻条件：'+r['invalidation'],
                  '回验时间：'+r['review_on'], '', '敏感性/翻转点（其他变量固定中心值）：']
        if 'change_summary' in r:
            changes = r['change_summary']
            flag = lambda value: '未比较' if value is None else ('是' if value else '否')
            lines += ['相对上次发布：数值变化：'+flag(changes['numeric_changed'])+
                      '；判断变化：'+flag(changes['decision_changed'])+
                      '；证据判断变化：'+flag(changes['evidence_assessment_changed'])+
                      '。文字差异不是自动因果裁决；周报须比较本周全部版本。']
        for s in a['sensitivity']:
            lines.append(f"- {s['input']}：输出摆幅 {display(s['swing'])}；翻转点 {display(s['break_even'])} {s['unit']}")
        lines += ['', '下一步取证：']
        for q in a['research_queue']:
            lines.append('- '+q['input']+'：'+q.get('query','')+'；途径：'+q.get('source_route',''))
        for item in r.get('evidence_assessment', []):
            lines += ['', '证据判断（不是数量校准）：'+item['claim']+' ['+item['status']+']',
                      '证据引用：'+', '.join(item['evidence']), '影响：'+item['implication'],
                      '竞争解释：'+item['alternative'], '反证：'+item['falsifier'],
                      '定向取证：'+item['next_query']]
        lines += ['']
    return '\n'.join(lines)+'\n'


def run_portfolio(root,apply=False):
    import datetime
    from state_store import StateStore
    root=Path(root)
    for rel in ('output/research-history','data/research/cases'):
        if apply: (root/rel).mkdir(parents=True,exist_ok=True)
    current=Path('output/research-current.json')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    history=Path('output/research-history')/(stamp+'.json')
    targets=[current,Path('output/research-current.md'),history]
    # Read-only calculation and apply both re-read every source. Apply locks before reading.
    store=StateStore('research-cycle',root=root)
    # Avoid even a metadata commit on no-change; recheck fingerprint under commit lock below.
    def calculate():
        paths=sorted((root/'data/research/cases').glob('*.json'))
        for path in paths: verify_artifact(path,root)
        cases=[json.loads(p.read_text()) for p in paths]
        if not cases: raise ValueError('no registered research cases')
        results=[run_case(c,root) for c in cases]
        code_hash={n:hashlib.sha256((Path(__file__).parent/n).read_bytes()).hexdigest() for n in ('driver_model.py','research_cycle.py')}
        input_hash=digest({'cases':cases,'results':results,'code':code_hash})
        for c,r in zip(cases,results):
            r['due_review']=datetime.date.today() >= datetime.date.fromisoformat(c['review_on'])
        prior=json.loads((root/current).read_text()) if (root/current).exists() else {}
        old={r['case_id']:r for r in prior.get('results',[])}
        old_cases={c['case_id']:c for c in prior.get('cases',[])}
        for c,r in zip(cases,results):
            previous=old.get(r['case_id'],{})
            previous_inputs=old_cases.get(r['case_id'],{}).get('inputs')
            current_inputs=c.get('inputs',{})
            r['input_delta']=(sorted(k for k in previous_inputs.keys() | current_inputs.keys()
                                     if previous_inputs.get(k)!=current_inputs.get(k))
                              if previous_inputs is not None else None)
            r['change_summary'] = {
                'previous_version': previous.get('version'),
                'numeric_changed': (r.get('analysis') or {}).get('target') != (previous.get('analysis') or {}).get('target') if previous else None,
                'decision_changed': r.get('decision') != previous.get('decision') if previous else None,
                'evidence_assessment_changed': r.get('evidence_assessment', []) != previous.get('evidence_assessment', []) if previous else None,
            }
            if r.get('analysis') and previous.get('analysis'):
                comparable = (all(r.get(k)==previous.get(k) for k in ('scope','period','target_node'))
                              and r['analysis']['target']['unit']==previous['analysis']['target']['unit']
                              and r['analysis']['operator']==previous['analysis']['operator']
                              and r['analysis']['threshold']==previous['analysis']['threshold'])
                r['comparison_status']='same_scope' if comparable else 'scope_changed_not_comparable'
                r['delta_base']=(r['analysis']['target']['base']-previous['analysis']['target']['base']) if comparable else None
                r['previous_verdict']=previous['analysis']['verdict'] if comparable else None
            else:
                r['delta_base']=None
                r['comparison_status']='no_comparable_prior'
        return {'input_hash':input_hash,'changed':input_hash!=prior.get('input_hash'),
                'results':results,'status':'analyzed' if all(r['status']=='analyzed' for r in results) else 'blocked_evidence',
                'case_count':len(cases),'cases':cases,'code_hash':code_hash}
    report=calculate()
    if not apply or not report['changed']: return report
    with store.commit(targets):
        report=calculate()
        if report['changed']:
            report['generated_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
            report['snapshot']=str(history)
            text=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
            if (root/history).exists(): raise ValueError('immutable result history collision')
            store.write_text(current,text);store.write_text(history,text)
            store.write_text(Path('output/research-current.md'),render(report))
    return report


def review_numeric(case,result,outcome,as_of):
    import datetime
    import math
    try:
        if result.get('method')=='mechanism':
            return {'status':'not_numeric','scope':'mechanism case requires source-based qualitative adjudication; no numeric score'}
        now=datetime.date.fromisoformat(as_of)
        if now<datetime.date.fromisoformat(case['review_on']): return {'status':'pending'}
        if outcome is None: return {'status':'awaiting_evidence'}
        v=outcome['value'];t=result['analysis']['target']
        if not outcome.get('evidence') or outcome['unit']!=t['unit'] or outcome['period']!=case['period']:
            raise ValueError('outcome evidence/unit/period mismatch')
        if datetime.date.fromisoformat(outcome['observed_at']) < datetime.date.fromisoformat(case['as_of']): raise ValueError('outcome predates case as_of')
        if datetime.date.fromisoformat(outcome['observed_at'])>now: raise ValueError('future evidence')
        if type(v) not in (int,float) or not math.isfinite(v): raise ValueError('invalid outcome')
        return {'status':'resolved','absolute_error':abs(t['base']-v),'inside_envelope':t['low']<=v<=t['high'],
                'scope':'arithmetic only; outcome evidence requires analyst adjudication; envelope coverage is not calibration'}
    except (ValueError,KeyError,TypeError) as exc: return {'status':'blocked','reason':str(exc)}


def review_history(root,outcomes,as_of):
    import datetime
    root=Path(root).resolve();rows=[];seen=set()
    paths=list((root/'data/research/versions').rglob('*.json'))+list((root/'output/research-history').glob('*.json'))
    for path in paths: verify_artifact(path,root)
    paths.sort(key=lambda p:json.loads(p.read_text()).get('generated_at',''))
    for path in paths:
        report=json.loads(path.read_text())
        indexed={r['case_id']:r for r in report['results']}
        for case in report.get('cases',[]):
            key=(case['case_id'],case['version'])
            if key in seen: continue
            seen.add(key)
            outcome=outcomes.get(case['case_id'])
            try:
                if outcome:
                    created=datetime.datetime.fromisoformat(report['generated_at']).date()
                    if created>=datetime.date.fromisoformat(outcome['observed_at']):
                        raise ValueError('forecast not demonstrably recorded before outcome day')
                    for ref in outcome['evidence']:
                        source=outcome['sources'][ref];p=(root/source['path']).resolve();p.relative_to(root)
                        if source.get('status')=='withdrawn' or hashlib.sha256(p.read_bytes()).hexdigest()!=source['sha256']:
                            raise ValueError('outcome evidence changed')
                r=review_numeric(case,indexed[case['case_id']],outcome,as_of)
            except (OSError,KeyError,ValueError,TypeError) as exc: r={'status':'blocked','reason':str(exc)}
            rows.append({'case_id':key[0],'version':key[1],'snapshot':str(path.relative_to(root)),**r})
    return {'results':rows,'resolved':sum(r['status']=='resolved' for r in rows),
            'scope':'all original versions; not an independently audited predictive track record'}


def main():
    import argparse
    import datetime
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--check-current',action='store_true')
    parser.add_argument('--brief',action='store_true')
    parser.add_argument('--review',action='store_true')
    parser.add_argument('--as-of',default=datetime.date.today().isoformat())
    parser.add_argument('--register',type=Path,help='Versioned analyst-adjudicated case JSON; requires --apply')
    args=parser.parse_args()
    try:
        if args.review:
            path=args.root/'data/research/outcomes.json'
            result=review_history(args.root,json.loads(path.read_text()) if path.exists() else {},args.as_of)
        elif args.register:
            if not args.apply: raise ValueError('--register requires --apply')
            result=register_case(json.loads(args.register.read_text()),args.root)
        else: result=run_portfolio(args.root,args.apply)
        failed=result.get('status')=='blocked_evidence' or (args.check_current and result.get('changed',False))
        if args.brief and 'results' in result:
            result={k:v for k,v in result.items() if k not in ('cases','code_hash')}
            result['results']=[{k:v for k,v in r.items() if k!='analysis'} | ({'analysis':{k:v for k,v in r['analysis'].items() if k!='values'}} if r.get('analysis') else {}) for r in result['results']]
        print(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False))
        return int(failed)
    except (OSError,ValueError,KeyError,TypeError) as exc:
        print(json.dumps({'status':'failed','reason':str(exc)},ensure_ascii=False));return 1


if __name__=='__main__': raise SystemExit(main())
