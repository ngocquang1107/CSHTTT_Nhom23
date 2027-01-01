"""Offline paired analysis of one or more TN2 result directories."""
import argparse, csv, json
from collections import Counter
from pathlib import Path
from scorer import compare
from run_tn2 import read_cases, read_log

def write(path,rows):
    if not rows: return
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
def pct(x,n): return round(100*x/n,2) if n else ''
def main():
    p=argparse.ArgumentParser()
    p.add_argument('--runs',nargs='+',type=Path,required=True)
    p.add_argument('--out',type=Path,default=Path('analysis'))
    a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=True)
    cases=read_cases(); summary=[]; details=[]; pairs=[]; all_runs={}
    for run in a.runs:
        m=json.loads((run/'manifest.json').read_text(encoding='utf8'))
        log=read_log(run/'responses.jsonl')
        run_id=str(run.resolve())
        graded={}
        for r in cases:
            rec=log.get(r['case_id'],{})
            status=rec.get('status','not_run')
            if rec:
                for k in ['user_input','history','expected_parse','model','variant']:
                    expected=m[k] if k in ('model','variant') else r[k]
                    if rec.get(k)!=expected: raise ValueError(f'Log mismatch: {r["case_id"]} {k}')
            valid=status in ('ok','invalid_response')
            c=compare(r['expected_parse'],rec.get('generated_parse','INVALID_RESPONSE')) if valid else None
            # TN2 labels are schema-valid. Require schema-valid generated calls for M2 success.
            safe=int(c['ast_safe'] and c['generated_valid']) if c else ''
            d=dict(run=run_id,model=m['model'],variant=m['variant'],case_id=r['case_id'],base_id=r['base_id'],experiment=r['experiment'],condition=r['condition'],category=r['category'],status=status,
                   M0=int(c['exact_match']) if c else '',M1=int(c['ast_ordered'] and c['generated_valid']) if c else '',M2=safe,
                   error=c['category'] if c else status,expected_parse=r['expected_parse'],generated_parse=rec.get('generated_parse',''),latency_seconds=rec.get('latency_seconds',''),model_version=rec.get('model_version',''))
            details.append(d); graded[r['case_id']]=d
        all_runs[(m['model'],m['variant'],run_id)]=graded
        for exp in ('language','context'):
            subset=[d for d in graded.values() if d['experiment']==exp]
            for cond in sorted({d['condition'] for d in subset}):
                for cat in ['ALL']+sorted({d['category'] for d in subset}):
                    group=[d for d in subset if d['condition']==cond and (cat=='ALL' or d['category']==cat)]
                    usable=[d for d in group if d['M2']!='']
                    summary.append(dict(run=run_id,model=m['model'],variant=m['variant'],experiment=exp,condition=cond,category=cat,
                                        planned=len(group),graded=len(usable),api_error=sum(d['status']=='api_error' for d in group),not_run=sum(d['status']=='not_run' for d in group),
                                        M0=pct(sum(d['M0'] for d in usable),len(usable)),M1=pct(sum(d['M1'] for d in usable),len(usable)),M2=pct(sum(d['M2'] for d in usable),len(usable))))
            comparisons=[('en','vi'),('vi','vi_plain'),('en','vi_plain')] if exp=='language' else [('short','noise'),('short','switch')]
            for x,y in comparisons:
                by={(d['base_id'],d['condition']):d for d in subset}
                matched=[(by[(b,x)],by[(b,y)]) for b in sorted({d['base_id'] for d in subset}) if by[(b,x)]['M2']!='' and by[(b,y)]['M2']!='']
                n=len(matched); n10=sum(i['M2']==1 and j['M2']==0 for i,j in matched); n01=sum(i['M2']==0 and j['M2']==1 for i,j in matched)
                pairs.append(dict(run=run_id,model=m['model'],variant=m['variant'],experiment=exp,first=x,second=y,paired_n=n,
                                  both_correct=sum(i['M2']==j['M2']==1 for i,j in matched),first_only=n10,second_only=n01,both_wrong=sum(i['M2']==j['M2']==0 for i,j in matched),delta_pp=pct(n01-n10,n)))
    # Optional guided-vs-base comparison only when both runs present, and paired complete cases.
    guided=[]
    for (model,variant,run),b in all_runs.items():
        if variant!='base': continue
        for (m,v,g_run),g in all_runs.items():
            if m!=model or v!='guided': continue
            for exp in ('language','context'):
                for cond in sorted({d['condition'] for d in b.values() if d['experiment']==exp}):
                    matched=[(d,g[k]) for k,d in b.items() if d['experiment']==exp and d['condition']==cond and d['M2']!='' and g[k]['M2']!='']
                    n=len(matched); n10=sum(i['M2']==1 and j['M2']==0 for i,j in matched); n01=sum(i['M2']==0 and j['M2']==1 for i,j in matched)
                    guided.append(dict(model=model,base_run=run,guided_run=g_run,experiment=exp,condition=cond,paired_n=n,base_only=n10,guided_only=n01,delta_pp=pct(n01-n10,n)))
    write(a.out/'per_case.csv',details); write(a.out/'summary.csv',summary); write(a.out/'paired.csv',pairs); write(a.out/'prompt_comparison.csv',guided)
    for s in summary:
        if s['category']=='ALL': print(s['model'],s['variant'],s['experiment'],s['condition'],f"{s['graded']}/{s['planned']}",f"M2={s['M2']}")
    print('Outputs:',a.out.resolve())
if __name__=='__main__': main()
