"""Offline unit tests using an explicitly synthetic backend fixture, never an API/model run."""
import unittest
from types import SimpleNamespace
import numpy as np
import pandas as pd
from backend_check import Backend,FEATURES,exact_shap,task_success
from scorer import parse_calls
from run_tn3 import cases_for
from analyze_tn3 import summarize

class TestTN3(unittest.TestCase):
    def setUp(self):
        self.x=pd.DataFrame(np.column_stack([np.linspace(24,30,357),np.linspace(15,29,357),np.linspace(4000,8000,357)]),columns=FEATURES)
        self.y=pd.Series(np.linspace(5000,9000,357)); self.coef=np.array([10.,20.,1.5])
        def predict(x):return np.asarray(x)@self.coef+100
        self.predict=predict
        bg=self.x.iloc[:25].values;weights=np.arange(1,26,dtype=float)
        self.e=SimpleNamespace(dataset=self.x,y_values=self.y,model=SimpleNamespace(predict=predict),explainer=SimpleNamespace(data=SimpleNamespace(data=bg,weights=weights)))
        def show_one(id):
            if id not in self.x.index:return f'<p>There is no data for <code>ID</code> <var>{id}</var>.</p>'
            return f'<p>Here is data for ID <var>{id}</var></p>'+self.x.rename(columns=lambda f:f.replace('_',' ')).loc[[id]].to_html()
        def predict_one(id):return f'<p>ID <var>{id}</var> is <samp>{predict(self.x.loc[[id]])[0]:.2f}</samp></p>'
        def mistake_one(id):
            p=predict(self.x.loc[[id]])[0];y=self.y[id]
            return f'<p>ID <var>{id}</var><samp>{p:.2f}</samp><samp>{y}</samp><samp>{abs(y-p):.2f}</samp></p>'
        def what_if_one(id,**changes):
            old=self.x.loc[id].copy();new=old.copy()
            for k,v in changes.items():new[k]=v
            def li(x):return '<ul>'+''.join(f'<li><code>{f}</code> = <var>{x[f]}</var></li>' for f in FEATURES)+'</ul>'
            return f'<p>ID <var>{id}</var></p>'+li(old)+f'<p><samp>{predict(old):.2f}</samp></p>'+li(new)+f'<p><samp>{predict(new):.2f}</samp></p>'
        def count_group(**kw):
            mask=np.ones(357,dtype=bool)
            for k,v in kw.items():
                f,b=k.rsplit('_',1);mask &= self.x[f].to_numpy()>v if b=='min' else self.x[f].to_numpy()<v
            return f'<p>Count <var>{int(mask.sum())}</var>.</p>'
        def explain_one(id):
            value=(self.x.loc[id].values-np.average(bg,axis=0,weights=weights))*self.coef
            return f'<p>ID <var>{id}</var></p>'+pd.DataFrame(value,index=FEATURES,columns=['influence']).to_html()
        def change(cfe,original):
            return ' '.join(f' decrease <code>{f}</code> to <var>{round(float(cfe[f].iloc[0]),2)}</var>' for f in FEATURES if float(cfe[f].iloc[0])!=float(original[f].iloc[0]))
        def cfes_one(id):
            old=self.x.loc[[id]].copy();new=old.copy();new['indoor_temperature']=24.12345
            return f'<p>ID <var>{id}</var> <samp>{predict(old)[0]:.2f}</samp>.</p><p>Here are some options.<p>First if you'+self.e._get_change_string(new,old)+f' the model will predict <samp>{predict(new)[0]:.2f}</samp>.</p>'
        for f in [show_one,predict_one,mistake_one,what_if_one,count_group,explain_one,cfes_one]:setattr(self.e,f.__name__,f)
        self.e._get_change_string=change
        self.b=Backend(self.e)
    def run_case(self,expected,actual=None):
        return self.b.assess({'case_id':'test','expected_parse':repr(expected)},repr(expected if actual is None else actual))
    def test_cases_counts(self):
        self.assertEqual([len(cases_for(x)[1]) for x in ('preflight','controls','gold','live')],[6,3,120,120])
    def test_exact_shap_linear(self):
        b,phi=exact_shap(self.predict,self.x.loc[100].values,self.b.bg,self.b.weights)
        np.testing.assert_allclose(phi,(self.x.loc[100].values-np.average(self.b.bg,axis=0,weights=self.b.weights))*self.coef)
        self.assertAlmostEqual(b+sum(phi),self.predict(self.x.loc[100]))
    def test_show_predict_error_explain(self):
        for names in [['show_one'],['predict_one','explain_one'],['mistake_one']]:
            with self.subTest(names=names):self.assertTrue(self.run_case([f'{n}(id=55)' for n in names])['task_success'])
    def test_what_if_zero(self):
        self.assertTrue(self.run_case(['what_if_one(id=55, indoor_temperature=0)'])['task_success'])
        original=self.e.what_if_one;self.e.what_if_one=lambda id,**kw:original(id)
        r=self.run_case(['what_if_one(id=55, indoor_temperature=0)']);self.assertTrue(r['metrics']['ast_safe']);self.assertTrue(r['backend_executed']);self.assertFalse(r['task_success'])
    def test_count_zero(self):
        self.assertTrue(self.run_case(['count_group(past_electricity_max=0)'])['task_success'])
        self.e.count_group=lambda **kw:'<p><var>357</var></p>'
        self.assertFalse(self.run_case(['count_group(past_electricity_max=0)'])['task_success'])
    def test_counterfactual(self):
        r=self.run_case(['cfes_one(id=55)']);self.assertTrue(r['task_success'],r)
        self.assertEqual(len(r['executions'][0]['details']['candidates']),1)
    def test_cf_wrong_prediction(self):
        original=self.e.cfes_one;self.e.cfes_one=lambda id:original(id).replace('<samp>', '<samp>1',1)
        self.assertFalse(self.run_case(['cfes_one(id=55)'])['task_success'])
    def test_extra_show(self):
        r=self.run_case(['predict_one(id=55)'],['show_one(id=55)','predict_one(id=55)']);self.assertFalse(r['metrics']['ast_safe']);self.assertTrue(r['task_success'])
    def test_duplicate_not_allowed(self):
        self.assertFalse(self.run_case(['predict_one(id=55)'],['predict_one(id=55)','predict_one(id=55)'])['task_success'])
    def test_wrong_id(self):
        r=self.run_case(['predict_one(id=55)'],['predict_one(id=54)']);self.assertTrue(r['all_outputs_verified']);self.assertFalse(r['task_success'])
    def test_invalid_id_rejection(self):
        self.assertTrue(self.run_case(['show_one(id=999)'])['task_success'])
    def test_unknown_blocked(self):
        r=self.run_case(['predict_one(id=55)'],['__import__(x=1)']);self.assertFalse(r['backend_executed']);self.assertFalse(r['task_success'])
    def test_no_calls(self):
        self.assertFalse(self.run_case(['predict_one(id=55)'],[])['task_success'])
    def test_out_of_scope(self):
        r=self.run_case(['predict_one(id=55)'],['explain_group()']);self.assertEqual(r['executions'][0]['status'],'out_of_scope')
    def test_incomplete_summary(self):
        cases=cases_for('gold')[1];r=summarize({},cases,'gold','test')[0];self.assertEqual(r['planned'],120);self.assertEqual(r['completed'],0);self.assertEqual(r['task_pct'],'')

if __name__=='__main__':unittest.main()
