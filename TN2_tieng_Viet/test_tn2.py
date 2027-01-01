import unittest, json, re
from collections import Counter
from pathlib import Path
from run_tn2 import read_cases, HERE
from scorer import parse_calls, schema_issues, compare

class TestTN2(unittest.TestCase):
    def setUp(self):
        self.rows=read_cases()
    def test_design(self):
        self.assertEqual(Counter((r['experiment'],r['condition']) for r in self.rows),
            {('language','en'):30,('language','vi'):30,('language','vi_plain'):30,
             ('context','short'):12,('context','noise'):12,('context','switch'):12})
    def test_valid_gold(self):
        for r in self.rows:
            self.assertFalse(schema_issues(parse_calls(r['expected_parse'])))
    def test_languages(self):
        sources={r['source_id']:r for r in json.loads((HERE/'source_records.json').read_text(encoding='utf8'))}
        for k in sources:
            group=[r for r in self.rows if r['experiment']=='language' and r['base_id']==k]
            self.assertEqual(len(group),3)
            self.assertTrue(all(r['expected_parse']==sources[k]['expected_parse'] for r in group))
            for field in ['user_input','history']:
                self.assertEqual(next(r[field] for r in group if r['condition']=='en'),sources[k][field])
            for r in group:
                self.assertEqual(re.findall(r'\d+(?:\.\d+)?',r['user_input']),re.findall(r'\d+(?:\.\d+)?',sources[k]['user_input']))
                self.assertEqual([re.findall(r'\d+(?:\.\d+)?',h) for h in r['history']],[re.findall(r'\d+(?:\.\d+)?',h) for h in sources[k]['history']])
    def test_context(self):
        for k in {r['base_id'] for r in self.rows if r['experiment']=='context'}:
            g={r['condition']:r for r in self.rows if r['base_id']==k}
            self.assertEqual(len({r['user_input'] for r in g.values()}),1)
            self.assertEqual(g['short']['expected_parse'],g['noise']['expected_parse'])
            self.assertNotEqual(g['short']['expected_parse'],g['switch']['expected_parse'])
            self.assertEqual(len(g['noise']['history']),len(g['switch']['history']))
    def test_invalid_not_no_call(self):
        self.assertFalse(compare('[]','INVALID_RESPONSE')['ast_safe'])
    def test_numeric_and_wrong_id(self):
        self.assertTrue(compare("['what_if_one(id=1, indoor_temperature=24)']","['what_if_one(id=1, indoor_temperature=24.0)']")['ast_safe'])
        self.assertFalse(compare("['predict_one(id=1)']","['predict_one(id=2)']")['ast_safe'])
if __name__=='__main__': unittest.main()
