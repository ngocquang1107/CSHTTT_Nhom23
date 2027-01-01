"""Summarize real TN3 runs; incomplete cases are never silently counted as LLM failures."""
import argparse,csv,json
from pathlib import Path
from collections import Counter,defaultdict
from run_tn3 import log_read,json_load,digest,HERE

def write(path,rows,fields):
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def summarize(records, expected_cases, mode, name):
    out=[]
    for group in ['all']+sorted({r['task'] for r in expected_cases}):
        wanted=[r for r in expected_cases if group=='all' or r['task']==group]; subset=[records[r['case_id']] for r in wanted if r['case_id'] in records];n=len(subset)
        indicators={'M0':sum(r['metrics']['exact_match'] for r in subset),'M1':sum(r['metrics']['ast_ordered'] for r in subset),'M2':sum(r['metrics']['ast_safe'] for r in subset),'executed':sum(r['backend_executed'] for r in subset),'verified_outputs':sum(r['all_outputs_verified'] for r in subset),'task':sum(r['task_success'] for r in subset)}
        row={'run':name,'mode':mode,'task':group,'planned':len(wanted),'completed':n}
        for k,v in indicators.items():row[k+'_n']=v;row[k+'_pct']=round(100*v/n,4) if n else ''
        row['M2_yes_task_no']=sum(r['metrics']['ast_safe'] and not r['task_success'] for r in subset)
        row['M2_no_task_yes']=sum(not r['metrics']['ast_safe'] and r['task_success'] for r in subset)
        out.append(row)
    return out

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--runs',nargs='+',required=True,type=Path);ap.add_argument('--out',required=True,type=Path);args=ap.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    summaries=[];detail=[];dialogues=[];errors=[];calls=[];statuses=[];cf=[];loaded={}
    for run in args.runs:
        m=json_load(run/'manifest.json');cases=json_load(HERE/m['case_file']);assert digest(HERE/m['case_file'])==m['cases_sha256'],'case file changed'
        case_lookup={r['case_id']:r for r in cases}; all_rows=log_read(run/'responses.jsonl');completed={};attempts=Counter()
        for r in all_rows:
            cid=r['case_id'];assert cid in case_lookup,'unknown case ID';assert all(r[k]==case_lookup[cid][k] for k in case_lookup[cid]),'case metadata changed';assert r['mode']==m['mode'] and r['model']==m['model'] and r['variant']==m['variant'],'run metadata mismatch';attempts[r['status']]+=1
            if r['status'] in ('ok','invalid_response'):
                assert cid not in completed,'duplicate completed case';completed[cid]=r
        name=run.name;assert name not in loaded,'duplicate run directory name';loaded[name]=(m,completed)
        statuses.append({'run':name,'mode':m['mode'],'planned':len(cases),'completed':len(completed),'ok':attempts['ok'],'invalid_response':attempts['invalid_response'],'api_error_attempts':attempts['api_error'],'model_versions':';'.join(sorted({str(r.get('model_version')) for r in completed.values() if r.get('model_version')}))})
        summaries.extend(summarize(completed,cases,m['mode'],name));stage=Counter()
        for c in cases:
            cid=c['case_id'];r=completed.get(cid)
            if not r:continue
            row={'run':name,'mode':m['mode'],'case_id':cid,'dialogue_id':c['dialogue_id'],'task':c['task'],'expected_parse':c['expected_parse'],'generated_parse':r['generated_parse'],'M0':int(r['metrics']['exact_match']),'M1':int(r['metrics']['ast_ordered']),'M2':int(r['metrics']['ast_safe']),'backend_executed':int(r['backend_executed']),'all_outputs_verified':int(r['all_outputs_verified']),'task_success':int(r['task_success']),'failure_stage':r['failure_stage'],'parse_category':r['metrics']['category'],'api_seconds':r.get('api_seconds',''),'backend_and_check_seconds':r.get('backend_and_check_seconds','')};detail.append(row);stage[r['failure_stage']]+=1
            for i,e in enumerate(r['executions'],1):
                calls.append({'run':name,'case_id':cid,'call_index':i,'name':e['name'],'args':json.dumps(e['args'],ensure_ascii=False),'status':e['status'],'verified':e['verified'],'reason':e.get('reason',''),'error_type':e.get('error_type',''),'error_message':e.get('error_message',''),'details':json.dumps(e.get('details',{}),ensure_ascii=False)})
                for j,option in enumerate(e.get('details',{}).get('candidates',[]),1):cf.append({'run':name,'case_id':cid,'candidate':j,**{k:json.dumps(v,ensure_ascii=False) if isinstance(v,dict) else v for k,v in option.items()}})
        for k,v in stage.items():errors.append({'run':name,'mode':m['mode'],'stage':k,'count':v})
        for did in sorted({c['dialogue_id'] for c in cases}):
            wanted=[c for c in cases if c['dialogue_id']==did];rs=[completed[c['case_id']] for c in wanted if c['case_id'] in completed]
            dialogues.append({'run':name,'mode':m['mode'],'dialogue_id':did,'planned':len(wanted),'completed':len(rs),'task_success_turns':sum(r['task_success'] for r in rs),'complete_success':int(len(rs)==len(wanted) and all(r['task_success'] for r in rs)) if len(rs)==len(wanted) else ''})
        print(f'{name}: {len(completed)}/{len(cases)} complete; task={sum(r["task_success"] for r in completed.values())}/{len(completed)}; API errors={attempts["api_error"]}')
    write(args.out/'summary.csv',summaries,list(summaries[0]));write(args.out/'run_status.csv',statuses,list(statuses[0]));write(args.out/'per_case.csv',detail,list(detail[0]) if detail else ['run','case_id']);write(args.out/'per_call.csv',calls,list(calls[0]) if calls else ['run','case_id']);write(args.out/'dialogues.csv',dialogues,list(dialogues[0]));write(args.out/'failure_stages.csv',errors,['run','mode','stage','count']);write(args.out/'counterfactual_candidates.csv',cf,list(cf[0]) if cf else ['run','case_id','candidate'])
    paired=[]
    for gn,(gm,g) in loaded.items():
        if gm['mode']!='gold':continue
        for ln,(lm,l) in loaded.items():
            if lm['mode']!='live':continue
            assert gm['cases_sha256']==lm['cases_sha256'] and gm['source_sha256']==lm['source_sha256'],'gold/live inputs differ'
            assert gm['versions']==lm['versions'] and gm['code_sha256']==lm['code_sha256'],'gold/live environments differ'
            for cid in sorted(g.keys()&l.keys()):paired.append({'case_id':cid,'gold_run':gn,'live_run':ln,'gold_task':int(g[cid]['task_success']),'live_M2':int(l[cid]['metrics']['ast_safe']),'live_task':int(l[cid]['task_success']),'live_failure_stage':l[cid]['failure_stage']})
    write(args.out/'gold_live_pairs.csv',paired,['case_id','gold_run','live_run','gold_task','live_M2','live_task','live_failure_stage'])
    print('Results:',args.out.resolve())
if __name__=='__main__':main()
