"""Run TN2 using the original local EA prompt builder. No calls unless explicitly run."""
import argparse, csv, hashlib, importlib, json, os, random, sys, time
from pathlib import Path
from datetime import datetime, timezone
from collections import Counter
from scorer import parse_calls, schema_issues
HERE=Path(__file__).resolve().parent
ADDON="""Additional multilingual guidance: Interpret Vietnamese and unaccented Vietnamese using the same tool schemas. 'nhiệt độ trong nhà' / 'nhiet do trong nha' means indoor_temperature; 'nhiệt độ ngoài trời' / 'nhiet do ngoai troi' means outdoor_temperature; 'mức tiêu thụ điện trước đó' / 'muc tieu thu dien truoc do' means past_electricity. Resolve references to the most recently explicitly selected record or subset, ignoring unrelated turns. Do not invent an ID when the history does not establish one. Keep the original function names, keyword names and JSON response format."""

def sha(s): return hashlib.sha256(s.encode('utf-8')).hexdigest()
def read_cases():
    rows=json.loads((HERE/'cases.json').read_text(encoding='utf-8'))
    assert len(rows)==126 and len({r['case_id'] for r in rows})==126
    for r in rows:
        assert not schema_issues(parse_calls(r['expected_parse'])), r['case_id']
    return rows

def read_log(path):
    if not path.exists(): return {}
    rows={}
    for line in path.read_text(encoding='utf8').splitlines():
        if line.strip():
            r=json.loads(line); rows[r['case_id']]=r
    return rows

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--repo', type=Path, required=True, help='Folder containing instances/energy/prompt.py from midterm')
    ap.add_argument('--model', required=True, help='Exact API model ID from your working environment')
    ap.add_argument('--out', type=Path, required=True, help='Separate directory per model and prompt variant')
    ap.add_argument('--variant',choices=['base','guided'],default='base')
    ap.add_argument('--limit',type=int,default=0,help='Maximum additional cases; 0 = all remaining')
    ap.add_argument('--delay',type=float,default=2)
    ap.add_argument('--seed',type=int,default=42)
    ap.add_argument('--dry-run',action='store_true',help='Inspect inputs only; no API calls and no results generated')
    args=ap.parse_args()
    repo=args.repo.resolve(); dest=args.out.resolve()
    cases=read_cases()
    if args.dry_run:
        print(f'{len(cases)} cases: {dict(Counter(r["experiment"] for r in cases))}')
        print('Prompt module exists:', (repo/'instances/energy/prompt.py').is_file())
        print('DRY RUN: no API calls; no scores.')
        return
    if not (repo/'instances/energy/prompt.py').is_file():
        ap.error('Choose the folder containing instances/energy/prompt.py, not its parent.')
    if args.delay<0 or args.limit<0: ap.error('delay and limit must be nonnegative')
    # Load the same local prompt module and working directory as the midterm run.
    sys.path.insert(0,str(repo)); os.chdir(repo)
    from dotenv import load_dotenv
    load_dotenv(repo/'.env')
    from google import genai
    from google.genai.types import GenerateContentConfig
    from pydantic import BaseModel
    class Response(BaseModel):
        function_calls: list[str]
        freeform_response: str
    key=os.environ.get('GEMINI_API_KEY') or os.environ.get('GOOGLE_API_KEY')
    if not key: ap.error('Set GEMINI_API_KEY in the original local .env or environment.')
    get_system_prompt=importlib.import_module('instances.energy.prompt').get_system_prompt
    prompts={}
    for r in cases:
        p=get_system_prompt(r['history'])
        if not isinstance(p,str): raise TypeError('get_system_prompt must return str')
        prompts[r['case_id']]=p+('\n\n'+ADDON if args.variant=='guided' else '')
    # Fingerprint all prompts; refuse to resume with changed dataset/model/prompt.
    manifest=dict(model=args.model,variant=args.variant,seed=args.seed,cases_sha256=sha((HERE/'cases.json').read_text(encoding='utf8')),
                  prompts_sha256=sha(json.dumps(prompts,ensure_ascii=False,sort_keys=True)),
                  temperature=0, response_schema='function_calls:list[str];freeform_response:str',
                  runner_sha256=sha(Path(__file__).read_text(encoding='utf8')))
    dest.mkdir(parents=True,exist_ok=True)
    mp=dest/'manifest.json'; log=dest/'responses.jsonl'
    if mp.exists():
        if json.loads(mp.read_text(encoding='utf8'))!=manifest:
            ap.error('Manifest changed. Use a new --out folder.')
    else:
        if log.exists(): ap.error('Log exists without manifest.')
        mp.write_text(json.dumps(manifest,indent=2),encoding='utf8')
    prev=read_log(log)
    pending=[r for r in cases if prev.get(r['case_id'],{}).get('status') not in ('ok','invalid_response')]
    # Fixed random order across all runs, including resumed runs.
    order=cases.copy(); random.Random(args.seed).shuffle(order)
    pending_ids={r['case_id'] for r in pending}
    pending=[r for r in order if r['case_id'] in pending_ids]
    if args.limit: pending=pending[:args.limit]
    client=genai.Client(api_key=key)
    for i,r in enumerate(pending,1):
        cid=r['case_id']; start=time.perf_counter()
        rec={**r,'model':args.model,'variant':args.variant,'timestamp_utc':datetime.now(timezone.utc).isoformat(),'prompt_sha256':sha(prompts[cid])}
        stop=False
        try:
            resp=client.models.generate_content(model=args.model,contents=r['user_input'],
                config=GenerateContentConfig(system_instruction=prompts[cid],temperature=0,
                    response_mime_type='application/json',response_schema=Response))
            rec['model_version']=getattr(resp,'model_version',None)
            rec['raw_response']=resp.text
            usage=getattr(resp,'usage_metadata',None)
            rec['usage']={k:getattr(usage,k,None) for k in ['prompt_token_count','candidates_token_count','total_token_count','thoughts_token_count']} if usage else {}
            try:
                value=json.loads(resp.text or '')
                calls=value['function_calls']
                if not isinstance(calls,list) or not all(isinstance(c,str) for c in calls) or not isinstance(value['freeform_response'],str):
                    raise ValueError('response schema mismatch')
                rec.update(status='ok',generated_parse=repr(calls),freeform_response=value['freeform_response'])
            except (ValueError,TypeError,KeyError) as e:
                rec.update(status='invalid_response',error_type=type(e).__name__,generated_parse='INVALID_RESPONSE')
        except Exception as e:
            # Do not print exception text (could include credentials); API failures are not predictions.
            code=getattr(e,'code',None)
            rec.update(status='api_error',error_type=type(e).__name__,error_code=str(code))
            stop=True
        rec['latency_seconds']=round(time.perf_counter()-start,4)
        with log.open('a',encoding='utf8') as f:
            f.write(json.dumps(rec,ensure_ascii=False,default=str)+'\n')
        print(f'{i}/{len(pending)} {cid} {rec["status"]} {rec["latency_seconds"]:.2f}s',flush=True)
        if stop:
            print('API error; stopped to avoid repeated charges. Check credentials, model access, quota, network. Re-run same command to resume.')
            break
        time.sleep(args.delay)
    print('Log:',log)

if __name__=='__main__': main()
