"""TN3 regression: compare original and patched backend, no API, no original writes.
Place next to run_tn3.py, backend_check.py, scorer.py in TN3_dau_cuoi.
Only patch zero-valued optional arguments in count_group, what_if_one, _format_group.
"""
from __future__ import annotations
import argparse
import ast
import csv
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import re
import sys
from pathlib import Path
from datetime import datetime, timezone
from run_tn3 import HERE, verify_sources, cases_for, digest
from backend_check import Backend

TARGET = 'instances/energy/executive.py'
FEATURES = ('indoor_temperature', 'outdoor_temperature', 'past_electricity')
BOUNDS = {f + '_' + b for f in FEATURES for b in ('min', 'max')}
PATCH_SCOPE = {'count_group': BOUNDS, '_format_group': BOUNDS, 'what_if_one': set(FEATURES)}
PACKAGES = ('numpy','pandas','gplearn','scikit-learn','shap','dice-ml','beautifulsoup4','google-genai','pydantic')


def patch_source(raw: bytes):
    text = raw.decode('utf-8')
    tree = ast.parse(text)
    lines = text.splitlines(keepends=True)
    edits = []
    for name, params in PATCH_SCOPE.items():
        functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name]
        if len(functions) != 1:
            raise ValueError(f'Unexpected function definition: {name}')
        seen = set()
        for node in ast.walk(functions[0]):
            if not (isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id in params):
                continue
            param = node.test.id
            if param in seen:
                raise ValueError(f'Duplicate condition: {name}/{param}')
            seen.add(param)
            idx = node.lineno - 1
            old = lines[idx]
            pattern = r'^(\s*if\s+)' + re.escape(param) + r'(:)'
            new, n = re.subn(pattern, r'\g<1>' + param + ' is not None' + r'\g<2>', old, count=1)
            if n != 1:
                raise ValueError(f'Unexpected syntax at line {node.lineno}')
            lines[idx] = new
            edits.append({'function': name, 'line': node.lineno, 'before': old.strip(), 'after': new.strip()})
        if seen != params:
            raise ValueError(f'Missing expected conditions in {name}: {params-seen}')
    patched = ''.join(lines)
    compile(patched, TARGET, 'exec')
    if len(edits) != 15:
        raise ValueError('Unexpected patch size')
    return patched.encode('utf-8'), edits


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding='utf-8')


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--repo', type=Path, required=True)
    ap.add_argument('--out', type=Path, required=True)
    ap.add_argument('--dry-run', action='store_true')
    args = ap.parse_args()
    repo, out = args.repo.resolve(), args.out.resolve()
    hashes = verify_sources(repo)
    raw = (repo/TARGET).read_bytes()
    fixed, edits = patch_source(raw)
    _, controls = cases_for('controls')
    _, gold = cases_for('gold')
    cases = [('controls', c) for c in controls] + [('gold', c) for c in gold]
    print(f'Original source verified; {len(edits)} conditions to patch in 3 functions; {len(cases)} cases per variant.', flush=True)
    if args.dry_run:
        print('DRY RUN: no model load, no execution, no file changes, no API calls.')
        return
    if out.exists() and any(out.iterdir()):
        ap.error('Output directory is not empty. Use a new --out to preserve evidence.')
    out.mkdir(parents=True, exist_ok=True)
    # Keep both explicit copies in the evidence directory; do not edit the author's files.
    files = {'original': out/'executive_original.py', 'patched': out/'executive_patched.py'}
    files['original'].write_bytes(raw)
    files['patched'].write_bytes(fixed)
    versions = {p: importlib.metadata.version(p) for p in PACKAGES}
    manifest = {'created_utc': datetime.now(timezone.utc).isoformat(), 'python': sys.version,
                'versions': versions, 'source_sha256': hashes,
                'original_executive_sha256': sha(raw), 'patched_executive_sha256': sha(fixed),
                'edits': edits, 'cases_sha256': {f:digest(HERE/f) for f in ('cases.json','controls.json')},
                'code_sha256': {f:digest(HERE/f) for f in ('run_tn3.py','backend_check.py','scorer.py')},
                'regression_script_sha256': digest(Path(__file__).resolve()), 'api_calls': 0}
    write_json(out/'regression_manifest.json', manifest)
    sys.path.insert(0, str(repo))
    old_cwd = Path.cwd()
    all_results = {}
    try:
        os.chdir(repo)
        for variant, file in files.items():
            spec = importlib.util.spec_from_file_location('_tn3_regression_'+variant, file)
            module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = module
            spec.loader.exec_module(module)
            backend = Backend(module)
            rows = []
            with (out/(variant+'.jsonl')).open('w', encoding='utf-8') as log:
                for i, (suite,c) in enumerate(cases,1):
                    row = {**c, 'suite': suite, 'variant': variant, **backend.assess(c,c['expected_parse'])}
                    rows.append(row)
                    log.write(json.dumps(row, ensure_ascii=False, default=str)+'\n'); log.flush()
                    if suite == 'controls' or i % 20 == 0 or i == len(cases):
                        print(f'{variant} {i}/{len(cases)} {c["case_id"]}: verified={int(row["all_outputs_verified"])} task={int(row["task_success"])} {row["failure_stage"]}', flush=True)
            all_results[variant] = rows
            del backend, module
            sys.modules.pop(spec.name, None)
    finally:
        os.chdir(old_cwd)
    rows=[]
    for before,after in zip(all_results['original'],all_results['patched']):
        assert before['case_id']==after['case_id']
        rows.append({'suite': before['suite'], 'case_id': before['case_id'], 'task':before['task'],
                     'original_verified': int(before['all_outputs_verified']), 'patched_verified':int(after['all_outputs_verified']),
                     'original_task':int(before['task_success']), 'patched_task':int(after['task_success']),
                     'original_failure':before['failure_stage'], 'patched_failure':after['failure_stage']})
    with (out/'comparison.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    summary=[]
    for suite in ('controls','gold'):
        rr=[r for r in rows if r['suite']==suite]
        item={'suite':suite,'n':len(rr),'original_task':sum(r['original_task'] for r in rr),
              'patched_task':sum(r['patched_task'] for r in rr),
              'fixed':sum(not r['original_task'] and r['patched_task'] for r in rr),
              'regressed':sum(r['original_task'] and not r['patched_task'] for r in rr)}
        summary.append(item)
        print(f'{suite}: original={item["original_task"]}/{item["n"]}; patched={item["patched_task"]}/{item["n"]}; fixed={item["fixed"]}; regressed={item["regressed"]}',flush=True)
    write_json(out/'summary.json',summary)
    verify_sources(repo)
    print('Original sources still match TN3 manifest. API calls: 0.')
    print('Results:',out)

if __name__=='__main__':
    main()
