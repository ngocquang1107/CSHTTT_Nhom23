"""Re-score saved outputs; never calls a model/API. Run: python evaluate.py"""
from __future__ import annotations
import argparse,csv,hashlib,json,platform
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from scorer import compare,parse_calls,schema_issues

ROOT=Path(__file__).resolve().parent
PAPER={'gemini-2.5-flash':{'A+B':94,'A+C':93},'gpt-5-mini':{'A+B':74,'A+C':79},'gemini-2.0-flash':{'A+B':88,'A+C':91},'llama-3.3-70b-instruct':{'A+B':78,'A+C':74}}

def load_csv(path):
    with path.open(encoding='utf-8-sig',newline='') as f: return list(csv.DictReader(f))

def save_csv(path,rows,fields=None):
    if not rows and fields is None: return
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields or list(rows[0]));w.writeheader();w.writerows(rows)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input',type=Path,default=ROOT/'data/scoring_snapshot.csv')
    p.add_argument('--out',type=Path,default=ROOT/'results')
    args=p.parse_args(); args.out.mkdir(parents=True,exist_ok=True)
    source=load_csv(args.input)
    if not source: raise SystemExit('Empty input.')
    required={'model','split','id','expected_parse','generated_parse'}
    if not required<=source[0].keys(): raise SystemExit('Missing required columns: '+str(required-source[0].keys()))
    seen={};duplicates=0;clean=[]
    for row in source:
        key=(row['model'],row['split'],int(row['id']))
        if key in seen:
            if row!=seen[key]: raise SystemExit('Conflicting repeated output: '+str(key)+'. Separate run IDs first.')
            duplicates+=1;continue
        seen[key]=row;clean.append(row)
    labels={(r['split'],int(r['id'])):r['expected_parse'] for r in load_csv(ROOT/'data/dataset_labels.csv')}
    scored=[];audit=[]
    for row in clean:
        key=(row['split'],int(row['id']))
        if key not in labels: raise SystemExit('Missing dataset label: '+str(key))
        original_gold=labels[key]
        corrected_gold=original_gold
        correction=''
        if key==('A',5):
            corrected_gold="['what_if_one(id=33, outdoor_temperature=15)']";correction='A05 function name aligned to observed schema'
        if key==('A',17):
            corrected_gold="['about_explainer()', 'explain_group(indoor_temperature_min=25)']";correction='A17 split two calls into separate string items'
        detail=compare(row['expected_parse'],row['generated_parse'])
        v2=compare(corrected_gold,row['generated_parse'])
        result={**row,**detail,'common_gold_v2':corrected_gold,'common_gold_v2_ast_safe':v2['ast_safe'],
                'common_gold_v2_category':v2['category'],'explicit_gold_correction':correction}
        scored.append(result)
        if original_gold!=row['expected_parse'] or correction:
            audit.append(dict(model=row['model'],split=row['split'],id=row['id'],
                              dataset_label=original_gold,log_label=row['expected_parse'],
                              label_text_drift=original_gold!=row['expected_parse'],
                              corrected_gold=corrected_gold,correction=correction))
    save_csv(args.out/'per_sample.csv',scored)
    save_csv(args.out/'strict_mismatches.csv',[r for r in scored if not r['exact_match']])
    save_csv(args.out/'structural_mismatches.csv',[r for r in scored if not r['ast_safe']])
    save_csv(args.out/'recovered_format_and_order.csv',[r for r in scored if r['ast_safe'] and not r['exact_match']])
    save_csv(args.out/'reference_audit.csv',audit)
    summary=[];taxonomy=[];cardinality=[]
    for model in sorted({r['model'] for r in scored}):
        for name,splits in [('A','A'),('B','B'),('C','C'),('A+B','AB'),('A+C','AC'),('A+B+C','ABC')]:
            sub=[r for r in scored if r['model']==model and r['split'] in splits]
            if not sub: continue
            n=len(sub);record={'model':model,'dataset':name,'n':n}
            for metric in ['exact_match','ast_ordered','ast_safe','common_gold_v2_ast_safe']:
                correct=sum(r[metric] for r in sub)
                record[metric+'_correct']=correct;record[metric+'_pct']=round(100*correct/n,6)
            record['paper_pct']=PAPER.get(model,{}).get(name,'')
            record['invalid_output_count']=sum(not r['generated_valid'] for r in sub)
            record['reference_issue_count']=sum(bool(r['expected_parse_error'] or r['expected_schema_issues']) for r in sub)
            summary.append(record)
        whole=[r for r in scored if r['model']==model]
        counts=Counter(r['category'] for r in whole)
        taxonomy.extend(dict(model=model,category=c,count=n) for c,n in sorted(counts.items()))
        for kind,condition in [('zero',lambda n:n==0),('single',lambda n:n==1),('multiple',lambda n:n>=2),('invalid_label',lambda n:n<0)]:
            sub=[r for r in whole if condition(r['expected_call_count'])]
            if sub:cardinality.append(dict(model=model,call_group=kind,n=len(sub),exact_correct=sum(r['exact_match'] for r in sub),ast_safe_correct=sum(r['ast_safe'] for r in sub)))
    save_csv(args.out/'summary.csv',summary);save_csv(args.out/'error_taxonomy.csv',taxonomy)
    save_csv(args.out/'by_call_count.csv',cardinality)
    report={'executed_at_utc':datetime.now(timezone.utc).isoformat(),'python':platform.python_version(),
            'scope':'offline rescoring of observed author and student log fields; zero model calls',
            'source_rows':len(source),'evaluated_rows':len(scored),'identical_duplicates_removed':duplicates,
            'input_sha256':hashlib.sha256(args.input.read_bytes()).hexdigest(),
            'summary':summary,'error_taxonomy':taxonomy,'by_call_count':cardinality,
            'metrics_notes':{'ast_safe':'Only complete sequences of argument-free informational calls may be reordered; multiplicity retained.',
                             'primary_reference':'expected_parse embedded in each log; invalid labels remain in denominator and are flagged.',
                             'common_gold_v2':'Sensitivity analysis with explicit A05 and A17 corrections; no generated output is repaired.',
                             'new_generation_runs':0}}
    (args.out/'run_summary.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    for r in summary:
        if r['dataset'] in ('A+B','A+C','A+B+C'):
            print(f"{r['model']:20s} {r['dataset']:6s} n={r['n']:3d} EM={r['exact_match_pct']:.2f}% AST={r['ast_ordered_pct']:.2f}% SAFE={r['ast_safe_pct']:.2f}% V2={r['common_gold_v2_ast_safe_pct']:.2f}%")
    print('Taxonomy:',json.dumps(taxonomy,indent=2))

if __name__=='__main__': main()
