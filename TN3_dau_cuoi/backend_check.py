"""Execute a restricted subset of the original executive and independently verify its HTML.
No eval/exec of generated calls. Only the known functions below can be dispatched.
The caller imports the trusted local executive after checking source file hashes.
"""
from __future__ import annotations
import itertools
import math
import random
import hashlib
from collections import Counter
from scorer import parse_calls, schema_issues, compare, ParseError

FEATURES = ['indoor_temperature','outdoor_temperature','past_electricity']
ALLOWED = {'show_one','predict_one','explain_one','what_if_one','mistake_one','cfes_one','count_group','count_all','predict_new'}
DISPLAY_TOL = 0.011  # numbers formatted to two decimal places
SHAP_ATOL = 1e-4
SHAP_RTOL = 1e-6


def kwargs(call):
    return {k:int(v) if typ=='integer' else float(v) if typ=='number' else v for k,(typ,v) in call.kwargs}


def close(a,b,tol=DISPLAY_TOL):
    return math.isfinite(float(a)) and math.isfinite(float(b)) and abs(float(a)-float(b)) <= tol


def safe_extra(call, required):
    """Only redundant read-only show_one for a required record, never duplicate a required call."""
    if call.name!='show_one' or call in required: return False
    return any(dict(c.kwargs).get('id')==dict(call.kwargs).get('id') for c in required if 'id' in dict(c.kwargs))


def task_success(expected, actual, executions):
    """Conservative task delivery: required calls present and verified, no conflicting extras."""
    if not expected or len(actual)!=len(executions) or not all(x.get('verified') for x in executions): return False
    e,a=Counter(expected),Counter(actual)
    if e-a: return False
    extra=a-e
    return sum(extra.values())<=1 and all(n==1 and safe_extra(c,expected) for c,n in extra.items())


def exact_shap(predict, row, background, weights):
    """Exact Shapley enumeration of all coalitions for 3 features; same weighted background.
    predict is the already-loaded fitted model, not executive.explainer.shap_values.
    """
    import numpy as np
    row=np.asarray(row,dtype=float); background=np.asarray(background,dtype=float)
    weights=np.asarray(weights,dtype=float); weights=weights/weights.sum()
    m=len(row); values={}
    for n in range(m+1):
        for subset in itertools.combinations(range(m),n):
            x=background.copy()
            if subset: x[:,list(subset)]=row[list(subset)]
            values[frozenset(subset)]=float(np.dot(weights,np.asarray(predict(x),dtype=float).reshape(-1)))
    phi=[]
    for i in range(m):
        total=0.0
        others=[j for j in range(m) if j!=i]
        for n in range(m):
            for subset in itertools.combinations(others,n):
                s=frozenset(subset)
                total+=math.factorial(n)*math.factorial(m-n-1)/math.factorial(m)*(values[s|{i}]-values[s])
        phi.append(total)
    return values[frozenset()],phi


class Backend:
    def __init__(self, executive):
        import numpy as np
        import pandas as pd
        self.e=executive
        self.np=np; self.pd=pd
        self.x=executive.dataset.loc[:,FEATURES].copy(deep=True)
        self.y=executive.y_values.copy(deep=True)
        if len(self.x)!=357 or list(self.x.index)!=list(range(357)) or list(executive.dataset.columns)!=FEATURES:
            raise ValueError('Unexpected energy dataset shape/order/index')
        self.bg=np.asarray(executive.explainer.data.data,dtype=float).copy()
        self.weights=np.asarray(executive.explainer.data.weights,dtype=float).copy()
        if self.bg.shape!=(25,3) or self.weights.shape!=(25,): raise ValueError('Unexpected SHAP background')
        self.lower=self.x.min(); self.upper=self.x.max()
        self._shap_cache={}

    def pred(self,row):
        x=self.np.asarray(row,dtype=float).reshape(1,3)
        return float(self.np.asarray(self.e.model.predict(x)).reshape(-1)[0])

    def oracle_shap(self,id):
        if id not in self._shap_cache:
            b,v=exact_shap(self.e.model.predict,self.x.loc[id].values,self.bg,self.weights)
            self._shap_cache[id]=(b,dict(zip(FEATURES,v)))
        return self._shap_cache[id]

    def execute(self,call,seed):
        """Observe the existing function output; never substitute reference results for it."""
        from bs4 import BeautifulSoup
        kw=kwargs(call); name=call.name
        rec={'name':name,'args':kw,'status':'out_of_scope','verified':False}
        if name not in ALLOWED: return rec
        if any(isinstance(v,float) and (not math.isfinite(v) or abs(v)>1e12) for v in kw.values()):
            rec.update(status='blocked',reason='numeric_safety_limit');return rec
        captured=[]; original=None
        if name=='cfes_one':
            # Record raw candidates as the original function formats them. Does not change return value.
            original=self.e._get_change_string
            def observed_change(cfe,original_instance):
                captured.append({f:float(cfe[f].iloc[0]) for f in FEATURES})
                return original(cfe,original_instance)
            self.e._get_change_string=observed_change
            random.seed(seed); self.np.random.seed(seed % (2**32))
        try:
            html=getattr(self.e,name)(**kw)
            rec.update(status='executed',html=str(html))
        except Exception as exc:
            rec.update(status='exception',error_type=type(exc).__name__,error_message=str(exc)[:500])
            return rec
        finally:
            if original is not None: self.e._get_change_string=original
        try:
            soup=BeautifulSoup(html,'html.parser')
            result=self.validate(name,kw,soup,captured)
            rec.update(result)
        except Exception as exc:
            rec.update(verified=False,reason='output_validation_error',error_type=type(exc).__name__,error_message=str(exc)[:500])
        return rec

    def validate(self,name,kw,soup,captured):
        def tags(tag): return [t.get_text(strip=True) for t in soup.find_all(tag)]
        def num(tag): return [float(x) for x in tags(tag)]
        def result(ok,**details): return dict(verified=bool(ok),details=details,reason='verified' if ok else 'output_mismatch')
        id=kw.get('id')
        if id is not None and id not in self.x.index:
            return result('There is no data for' in soup.get_text(' ',strip=True) and tags('var')==[str(id)],expected_rejection=True,id=id)
        if name=='count_all':
            shown=num('var'); return result(shown==[len(self.x)],expected=len(self.x),observed=shown)
        if name=='count_group':
            mask=self.np.ones(len(self.x),dtype=bool)
            for k,v in kw.items():
                f,bound=k.rsplit('_',1); a=self.x[f].to_numpy()
                mask &= (a>v) if bound=='min' else (a<v)
            expected=int(mask.sum())
            if 'There is no data for the selected group' in soup.get_text(' ',strip=True): actual=0
            else:
                # Last var is the count; previous ones are filter thresholds.
                actual=num('var')[-1]
            return result(actual==expected,expected=expected,observed=actual)
        if name=='predict_new':
            x=[kw[f] for f in FEATURES]; expected=self.pred(x); observed=num('samp')
            return result(len(observed)==1 and close(observed[0],expected),expected=expected,observed=observed)
        if name=='show_one':
            table=soup.find('table'); header=[x.get_text(strip=True) for x in table.find('thead').find_all('th')][1:]
            row=table.find('tbody').find('tr'); rid=int(row.find('th').get_text(strip=True)); actual=[float(x.get_text(strip=True)) for x in row.find_all('td')]
            expected=self.x.loc[id].tolist()
            return result(rid==id and header==[f.replace('_',' ') for f in FEATURES] and len(actual)==3 and all(close(a,b,1e-5) for a,b in zip(actual,expected)) and tags('var')[0]==str(id),expected=expected,observed=actual,observed_id=rid)
        if tags('var')[0]!=str(id): return result(False,expected_id=id,observed_id=tags('var')[0])
        x=self.x.loc[id].copy(); p=self.pred(x.values)
        if name=='predict_one':
            shown=num('samp'); return result(len(shown)==1 and close(shown[0],p),expected=p,observed=shown)
        if name=='mistake_one':
            y=float(self.y.loc[id]); expected=[p,y,abs(p-y)]; shown=num('samp')
            return result(len(shown)==3 and all(close(a,b) for a,b in zip(shown,expected)),expected=expected,observed=shown)
        if name=='what_if_one':
            new=x.copy()
            for f,v in kw.items():
                if f!='id':new[f]=v
            expected=[p,self.pred(new.values)]; observed=num('samp')
            lis=soup.find_all('li'); observed_features=[]
            for li in lis:
                observed_features.append((li.find('code').get_text(strip=True),float(li.find('var').get_text(strip=True))))
            expected_features=list(zip(FEATURES,x.tolist()))+list(zip(FEATURES,new.tolist()))
            features_ok=len(observed_features)==6 and all(a[0]==b[0] and close(a[1],b[1],1e-6) for a,b in zip(observed_features,expected_features))
            return result(len(observed)==2 and all(close(a,b) for a,b in zip(observed,expected)) and features_ok,expected=expected,observed=observed,expected_features=expected_features,observed_features=observed_features,expected_delta=expected[1]-expected[0],features_ok=features_ok)
        if name=='explain_one':
            b,expected=self.oracle_shap(id); table=soup.find('table'); actual={}
            for tr in table.find('tbody').find_all('tr'):
                key=tr.find('th').get_text(strip=True)
                if key in actual: raise ValueError('duplicate feature')
                actual[key]=float(tr.find('td').get_text(strip=True))
            close_values=set(actual)==set(expected) and all(math.isclose(actual[f],expected[f],rel_tol=SHAP_RTOL,abs_tol=SHAP_ATOL) for f in FEATURES)
            residual=abs(b+sum(actual.values())-p)
            additivity_tol=3*SHAP_ATOL+SHAP_RTOL*sum(abs(v) for v in expected.values())
            top_actual=max(actual,key=lambda f:abs(actual[f])) if actual else None
            top_expected=max(expected,key=lambda f:abs(expected[f]))
            return result(close_values and residual<=additivity_tol,expected=expected,observed=actual,baseline=b,prediction=p,additivity_residual=residual,top_actual=top_actual,top_expected=top_expected)
        if name=='cfes_one':
            samples=num('samp'); candidates=[]; ok=len(samples)==len(captured)+1 and bool(samples) and close(samples[0],p) and len(captured)>0
            # Only paragraphs containing a candidate prediction (original prediction has no feature changes).
            # HTML may be malformed/nested <p>, so use each candidate's samp and preceding code/var within its nearest <p>.
            samp_tags=soup.find_all('samp')[1:]
            if len(samp_tags)!=len(captured): ok=False
            for i,raw in enumerate(captured):
                raw_vec=[raw[f] for f in FEATURES]; raw_pred=self.pred(raw_vec)
                raw_ok=all(float(self.lower[f])-1e-6<=raw[f]<=float(self.upper[f])+1e-6 for f in FEATURES) and close(raw['past_electricity'],x['past_electricity'],1e-6) and any(not close(raw[f],x[f],1e-8) for f in FEATURES[:2]) and 0<=raw_pred<p-DISPLAY_TOL
                visible=x.copy(); shown_changes={}; display_match=False; reported=None
                if i<len(samp_tags):
                    st=samp_tags[i]; para=st.find_parent('p'); reported=float(st.get_text(strip=True))
                    if para:
                        codes=para.find_all('code'); vs=para.find_all('var')
                        if len(codes)==len(vs):
                            shown_changes={c.get_text(strip=True):float(v.get_text(strip=True)) for c,v in zip(codes,vs)}
                            needed={f:round(raw[f],2) for f in FEATURES if raw[f]!=float(x[f])}
                            display_match=set(needed)==set(shown_changes) and all(close(shown_changes[f],needed[f],1e-8) for f in needed)
                            if set(shown_changes)<=set(FEATURES):
                                for f,v in shown_changes.items(): visible[f]=v
                            else: display_match=False
                visible_pred=self.pred(visible.values)
                visible_ok=0<=visible_pred<p-DISPLAY_TOL and close(visible['past_electricity'],x['past_electricity'],1e-6)
                candidate_ok=raw_ok and display_match and reported is not None and close(reported,raw_pred) and visible_ok
                ok=ok and candidate_ok
                candidates.append(dict(raw=raw,raw_prediction=raw_pred,visible_changes=shown_changes,visible_prediction=visible_pred,reported_prediction=reported,raw_valid=bool(raw_ok),display_matches_raw=bool(display_match),visible_target_met=bool(visible_ok),rounding_delta=visible_pred-raw_pred,valid=bool(candidate_ok)))
            return result(ok,original_prediction=p,reported_original=samples[0] if samples else None,candidates=candidates,valid_candidates=sum(c['valid'] for c in candidates))
        raise ValueError('unhandled function')

    def assess(self,case,generated_parse):
        metrics=compare(case['expected_parse'],generated_parse)
        rec=dict(metrics=metrics,executions=[],backend_executed=False,all_outputs_verified=False,task_success=False)
        try: actual=parse_calls(generated_parse); expected=parse_calls(case['expected_parse'])
        except ParseError:
            rec['failure_stage']='parse_structure'; return rec
        issues=schema_issues(actual)
        if issues or len(actual)>4:
            rec['failure_stage']='parse_schema_or_call_limit';return rec
        if not actual:
            rec['failure_stage']='missing_calls';return rec
        seed=int(hashlib.sha256(case['case_id'].encode()).hexdigest()[:8],16)
        executions=[self.execute(c,seed+i) for i,c in enumerate(actual)]
        rec.update(executions=executions,backend_executed=all(x['status']=='executed' for x in executions),all_outputs_verified=all(x['verified'] for x in executions),task_success=task_success(expected,actual,executions))
        if rec['task_success']: rec['failure_stage']='none'
        elif not rec['backend_executed']: rec['failure_stage']='execution_or_scope'
        elif not rec['all_outputs_verified']: rec['failure_stage']='output_validation'
        else: rec['failure_stage']='intent_or_extra_call'
        # Explicitly distinguish expected invalid-ID response from executing a valid task.
        return rec
