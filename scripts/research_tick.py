"""Read-only cron preflight. Failure is context for the agent, never a silence gate."""
import argparse
import datetime
import json
import re
from pathlib import Path
from research_cycle import run_portfolio

WEEKLY_NAME=re.compile(r'^(\d{4}-\d{2}-\d{2})-weekly\.(md|html)$')


def publication_freshness(root,report):
    """Date/entry drift only: latest weekly file vs README index vs case as_of.

    Business dates come solely from YYYY-MM-DD-weekly.md/.html filenames and
    report['cases'][i]['as_of']; file mtimes are never business dates. Since
    2026-10 the full weekly deliverable is a self-contained *.html main medium;
    legacy *.md weeklies stay readable but a same-day .md no longer shadows the
    .html deliverable. No semantic validation of any content.
    """
    out=Path(root)/'output'
    try:
        entries=[]
        for p in out.iterdir():
            m=WEEKLY_NAME.match(p.name)
            if m: entries.append((m.group(1),1 if m.group(2)=='html' else 0,p.name))
        entries.sort()
    except OSError:
        entries=[]
    if not entries:
        return {'latest_weekly':None,'index_mentions_latest':None,'cases_newer_than_latest_weekly':[]}
    latest_date,_,name=entries[-1]
    try:
        readme=(out/'README.md').read_text(encoding='utf-8')
    except OSError:
        readme=''
    newer=[]
    for row in report.get('cases',[]):
        as_of=row.get('as_of')
        if as_of and datetime.date.fromisoformat(as_of)>datetime.date.fromisoformat(latest_date):
            newer.append(row['case_id'])
    return {'latest_weekly':str(out/name),'index_mentions_latest':name in readme,
            'cases_newer_than_latest_weekly':newer}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    parser.add_argument('--compact',action='store_true',help='Bounded complete case index for cron injection; details must be read separately')
    args=parser.parse_args()
    try:
        report=run_portfolio(args.root)
        research=[]
        for row in report['results']:
            a=row.get('analysis') or {}
            research.append({k:row.get(k) for k in ('case_id','question','status','reason','due_review','scope','period','comparison_status')} | {
                'result':a.get('target'),'verdict':a.get('verdict'),'operator':a.get('operator'),'threshold':a.get('threshold'),
                'evidence_assessment':row.get('evidence_assessment',[]),
                'scenarios':a.get('scenarios',{}),
                'sensitivity':a.get('sensitivity',[]),'research_queue':a.get('research_queue',[])})
        result={'status':report['status'],'inputs_changed':report['changed'],'research':research,
                'publication_freshness':publication_freshness(args.root,report),
                'instruction':'先核问题与阈值，再定向取证；裁决后版本化更新并重算。预检不是研究完成。'}
        if args.compact:
            research=[]
            leads=[]
            case_dates={c['case_id']:c.get('as_of','') for c in report['cases']}
            for row in report['results']:
                a=row.get('analysis') or {}
                research.append({'case_id':row['case_id'],'status':row['status'],'version':row.get('version'),
                                 'operator':a.get('operator'),'verdict':a.get('verdict'),
                                 'evidence_judgments':len(row.get('evidence_assessment',[]))})
                assessments=row.get('evidence_assessment') or []
                if row['status']=='analyzed' and assessments:
                    item=assessments[-1]
                    leads.append({'case_id':row['case_id'],'version':row['version'],
                                  'as_of':case_dates.get(row['case_id']),
                                  'claim':item['claim'][:110], 'status':item['status'],
                                  'alternative':item['alternative'][:110],
                                  'next_query':item['next_query'][:110]})
            leads.sort(key=lambda lead:(lead['as_of'] or '',lead['version'],lead['case_id']),reverse=True)
            fresh=publication_freshness(args.root,report)
            instruction=('这是完整案卷索引，不是完整分析。必须读output/README.md、相关活动案卷及evidence_assessment；'
                         'leads是待核线索、非本轮新事实；需读完整research_tick及原文，不能凭摘要静默。')
            if fresh['index_mentions_latest'] is False:
                instruction+=(' 警告：output/README.md未链接最新周报'+fresh['latest_weekly']+
                              '，发布索引已过期，需先核对最新周报再更新索引；本检查只抓日期/入口漂移，不验证内容语义。')
            result={'status':report['status'],'inputs_changed':report['changed'],'case_count':len(research),
                    'research':research,'leads':leads[:2], 'publication_freshness':fresh,'detail_required':True,
                    'instruction':instruction}
            while result['leads'] and len(json.dumps(result,ensure_ascii=False))+1>3400:
                result['leads'].pop()
            if len(json.dumps(result,ensure_ascii=False))>3400:
                result={'status':'needs_agent_repair','case_count':len(research),'detail_required':True,
                        'reason':'case index exceeds injection limit; no partial case list emitted',
                        'instruction':'执行python3 scripts/research_tick.py并分批读取全部案卷，禁止静默。'}
    except (OSError,ValueError,KeyError,TypeError) as exc:
        result={'status':'needs_agent_repair','reason':str(exc),'instruction':'预检失败，禁止当作无变化静默；检查并修复依赖。'}
    print(json.dumps(result,ensure_ascii=False,allow_nan=False))
    return 0


if __name__=='__main__': raise SystemExit(main())
