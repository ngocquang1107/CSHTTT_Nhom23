"""TN3: run local backend gold/preflight or actual new Gemini requests. No API in offline modes."""
from __future__ import annotations
import argparse, hashlib, importlib, importlib.metadata, json, os, sys, time
from pathlib import Path
from datetime import datetime, timezone
from backend_check import Backend
from scorer import parse_calls, schema_issues

HERE=Path(__file__).resolve().parent
ADDON="""Additional multilingual guidance: Interpret Vietnamese and unaccented Vietnamese using the same tool schemas. 'nhiệt độ trong nhà' / 'nhiet do trong nha' means indoor_temperature; 'nhiệt độ ngoài trời' / 'nhiet do ngoai troi' means outdoor_temperature; 'mức tiêu thụ điện trước đó' / 'muc tieu thu dien truoc do' means past_electricity. Resolve references to the most recently explicitly selected record or subset, ignoring unrelated turns. Do not invent an ID when the history does not establish one. Keep the original function names, keyword names and JSON response format."""

def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def json_load(path):return json.loads(path.read_text(encoding='utf8'))
def sha_text(text):return hashlib.sha256(text.encode('utf8')).hexdigest()
def log_read(path):
    if not path.exists():return []
    return [json.loads(l) for l in path.read_text(encoding='utf8').splitlines() if l.strip()]

def verify_sources(repo):
    manifest=json_load(HERE/'source_manifest.json')
    bad=[p for p,sha in manifest.items() if not (repo/p).is_file() or digest(repo/p)!=sha]
    if bad: raise SystemExit('Source missing or changed; stop before loading model:\n'+'\n'.join(bad)+'\nUse the original midterm files or review changes before proceeding.')
    return manifest

def cases_for(mode):
    file={'preflight':'preflight_cases.json','controls':'controls.json','gold':'cases.json','live':'cases.json'}[mode]
    cases=json_load(HERE/file)
    assert len(cases)=={'preflight':6,'controls':3,'gold':120,'live':120}[mode]
    assert len({r['case_id'] for r in cases})==len(cases)
    for r in cases: assert not schema_issues(parse_calls(r['expected_parse'])),r['case_id']
    return file,cases

def main():
    p=argparse.ArgumentParser();p.add_argument('--repo',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--mode',required=True,choices=['preflight','controls','gold','live']);p.add_argument('--model',default='gemini-3.5-flash-lite')
    p.add_argument('--variant',choices=['base','guided'],default='guided');p.add_argument('--limit',type=int,default=0,help='Maximum additional cases, 0 = all remaining')
    p.add_argument('--delay',type=float,default=2);p.add_argument('--dry-run',action='store_true')
    a=p.parse_args();repo=a.repo.resolve();dest=a.out.resolve();casefile,cases=cases_for(a.mode)
    if a.limit<0 or a.delay<0:p.error('limit and delay must be nonnegative')
    hashes=verify_sources(repo)
    print('Source verification OK:',len(hashes),'files;',len(cases),'cases;',a.mode,flush=True)
    if a.dry_run:print('DRY RUN: no model load, no execution, no API calls.');return
    # Same working directory and imports as original author code.
    sys.path.insert(0,str(repo));os.chdir(repo)
    try:
        executive=importlib.import_module('instances.energy.executive')
        backend=Backend(executive)
    except Exception as e:
        raise SystemExit(f'Backend initialization failed: {type(e).__name__}: {e}\nNo API calls made. Check TN3 dependencies and model compatibility.') from e
    print('Backend loaded: 357 records, 3 features; SHAP background 25 clusters.',flush=True)
    prompts={}; client=None
    if a.mode=='live':
        from dotenv import load_dotenv
        from google import genai
        from google.genai.types import GenerateContentConfig
        from pydantic import BaseModel
        class Response(BaseModel):
            function_calls:list[str]
            freeform_response:str
        load_dotenv(repo/'.env')
        key=(os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY') or '').strip()
        if not key:p.error('Set GEMINI_API_KEY locally (original .env or environment). Do not share the key.')
        prompt=importlib.import_module('instances.energy.prompt').get_system_prompt
        prompts={r['case_id']:prompt(r['history'])+('\n\n'+ADDON if a.variant=='guided' else '') for r in cases}
        client=genai.Client(api_key=key)
    versions={}
    for package in ['numpy','pandas','gplearn','scikit-learn','shap','dice-ml','beautifulsoup4','google-genai','pydantic']:
        try:versions[package]=importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:versions[package]=None
    manifest=dict(mode=a.mode,model=a.model if a.mode=='live' else None,variant=a.variant if a.mode=='live' else None,temperature=0 if a.mode=='live' else None,python=sys.version,versions=versions,source_sha256=hashes,cases_sha256=digest(HERE/casefile),case_file=casefile,code_sha256={name:digest(HERE/name) for name in ['run_tn3.py','backend_check.py','scorer.py']},prompts_sha256=sha_text(json.dumps(prompts,ensure_ascii=False,sort_keys=True)) if prompts else None,backend_program=str(executive.model._program))
    dest.mkdir(parents=True,exist_ok=True);mp=dest/'manifest.json';log=dest/'responses.jsonl'
    if mp.exists():
        if json_load(mp)!=manifest:p.error('Manifest changed. Use a new --out directory; do not mix runs.')
    else:
        if log.exists():p.error('Log exists without manifest.')
        mp.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf8')
    previous=log_read(log); completed={r['case_id'] for r in previous if r['status'] in ('ok','invalid_response')}
    pending=[r for r in cases if r['case_id'] not in completed]
    if a.limit:pending=pending[:a.limit]
    for i,r in enumerate(pending,1):
        cid=r['case_id']; rec={**r,'mode':a.mode,'model':manifest['model'],'variant':manifest['variant'],'timestamp_utc':datetime.now(timezone.utc).isoformat()}; start=time.perf_counter()
        if a.mode=='live':
            rec['prompt_sha256']=sha_text(prompts[cid]); api_start=time.perf_counter()
            try:
                resp=client.models.generate_content(model=a.model,contents=r['user_input'],config=GenerateContentConfig(system_instruction=prompts[cid],temperature=0,response_mime_type='application/json',response_schema=Response))
                rec.update(api_seconds=round(time.perf_counter()-api_start,4),model_version=getattr(resp,'model_version',None),raw_response=resp.text)
                usage=getattr(resp,'usage_metadata',None)
                rec['usage']={k:getattr(usage,k,None) for k in ['prompt_token_count','candidates_token_count','thoughts_token_count','total_token_count']} if usage else {}
            except Exception as e:
                rec.update(status='api_error',error_type=type(e).__name__,error_code=str(getattr(e,'code',None)),api_seconds=round(time.perf_counter()-api_start,4))
                with log.open('a',encoding='utf8') as f:f.write(json.dumps(rec,ensure_ascii=False,default=str)+'\n')
                print(f'{i}/{len(pending)} {cid} API error {rec["error_code"]}. Saved; resume later with same command.',flush=True);break
            try:
                value=json.loads(resp.text or '');calls=value['function_calls']
                if not isinstance(calls,list) or not all(isinstance(c,str) for c in calls) or not isinstance(value['freeform_response'],str):raise ValueError('schema mismatch')
                rec.update(status='ok',generated_parse=repr(calls),freeform_response=value['freeform_response'])
            except (ValueError,TypeError,KeyError):rec.update(status='invalid_response',generated_parse='INVALID_RESPONSE')
        else:rec.update(status='ok',generated_parse=r['expected_parse'])
        exec_start=time.perf_counter()
        rec.update(backend.assess(r,rec['generated_parse']))
        rec['backend_and_check_seconds']=round(time.perf_counter()-exec_start,4)
        rec['total_seconds']=round(time.perf_counter()-start,4)
        with log.open('a',encoding='utf8') as f:f.write(json.dumps(rec,ensure_ascii=False,default=str)+'\n')
        print(f'{i}/{len(pending)} {cid}: parse={int(rec["metrics"]["ast_safe"])} exec={int(rec["backend_executed"])} verified={int(rec["all_outputs_verified"])} task={int(rec["task_success"])} {rec["failure_stage"]}',flush=True)
        if a.mode=='live':time.sleep(a.delay)
    done={r['case_id'] for r in log_read(log) if r['status'] in ('ok','invalid_response')}
    print(f'Completed {len(done)}/{len(cases)}. Log: {log}',flush=True)

if __name__=='__main__':main()
