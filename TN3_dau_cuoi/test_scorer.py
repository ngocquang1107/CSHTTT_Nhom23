import unittest
from scorer import compare,parse_calls,ParseError,schema_issues

class TestScorer(unittest.TestCase):
    def test_whitespace(self):
        r=compare("['what_if_one(id=7, indoor_temperature=26)']","['what_if_one(id=7,indoor_temperature=26)']")
        self.assertFalse(r['exact_match']);self.assertTrue(r['ast_safe'])
    def test_keyword_order(self):
        self.assertTrue(compare("['what_if_one(id=7, indoor_temperature=26)']","['what_if_one(indoor_temperature=26,id=7)']")['ast_safe'])
    def test_float_features(self):
        self.assertTrue(compare("['what_if_one(id=7, indoor_temperature=26)']","['what_if_one(id=7,indoor_temperature=26.0)']")['ast_safe'])
    def test_id_type(self):
        self.assertFalse(compare("['predict_one(id=7)']","['predict_one(id=7.0)']")['ast_safe'])
    def test_id_bool(self):
        self.assertFalse(compare("['predict_one(id=1)']","['predict_one(id=True)']")['ast_safe'])
    def test_wrong_id(self):
        self.assertEqual(compare("['predict_one(id=7)']","['predict_one(id=8)']")['category'],'id_mismatch')
    def test_safe_reordering(self):
        r=compare("['about_model()', 'model_accuracy()']","['model_accuracy()', 'about_model()']")
        self.assertFalse(r['ast_ordered']);self.assertTrue(r['ast_safe'])
    def test_no_blanket_reordering(self):
        self.assertFalse(compare("['predict_one(id=7)', 'cfes_one(id=7)']","['cfes_one(id=7)', 'predict_one(id=7)']")['ast_safe'])
    def test_duplicate_calls_preserved(self):
        self.assertFalse(compare("['about_model()']","['about_model()', 'about_model()']")['ast_safe'])
    def test_duplicate_counts_reordering(self):
        self.assertTrue(compare("['about_model()', 'about_model()', 'model_accuracy()']","['model_accuracy()', 'about_model()', 'about_model()']")['ast_safe'])
    def test_nested_list_is_not_fixed(self):
        r=compare("['about_model()', 'model_accuracy()']","['[about_model(),model_accuracy()]']")
        self.assertFalse(r['ast_safe']);self.assertEqual(r['generated_parse_error'],'packed_calls_inside_string')
    def test_comma_packed_label(self):
        r=compare("['about_model(), model_accuracy()']","['about_model()', 'model_accuracy()']")
        self.assertFalse(r['ast_safe']);self.assertEqual(r['category'],'reference_issue')
    def test_no_alias_repair(self):
        self.assertFalse(compare("['what_if(id=7)']","['what_if_one(id=7)']")['ast_safe'])
    def test_no_extra_arg_dropped(self):
        self.assertFalse(compare("['show_group(outdoor_temperature_max=20)']","['show_group(outdoor_temperature_min=15,outdoor_temperature_max=20)']")['ast_safe'])
    def test_empty(self):
        self.assertTrue(compare('[]','[]')['ast_safe'])
    def test_empty_vs_no_output(self):
        self.assertFalse(compare('[]','')['ast_safe'])
    def test_single_string_not_list(self):
        with self.assertRaises(ParseError):parse_calls("'about_model()'")
    def test_calls_not_strings(self):
        with self.assertRaises(ParseError):parse_calls('[about_model()]')
    def test_attribute_access(self):
        with self.assertRaises(ParseError):parse_calls("['os.system(command=1)']")
    def test_nested_call(self):
        with self.assertRaises(ParseError):parse_calls("['predict_one(id=evil())']")
    def test_expression_not_evaluated(self):
        with self.assertRaises(ParseError):parse_calls("['predict_one(id=1+2)']")
    def test_expanded_keyword(self):
        with self.assertRaises(ParseError):parse_calls("['predict_one(**params)']")
    def test_duplicate_keyword(self):
        with self.assertRaises(ParseError):parse_calls("['predict_one(id=1,id=2)']")
    def test_positional_rejected(self):
        with self.assertRaises(ParseError):parse_calls("['predict_one(7)']")
    def test_unknown_schema(self):
        self.assertTrue(schema_issues(parse_calls("['unknown(id=1)']")))
    def test_missing_id(self):
        self.assertTrue(schema_issues(parse_calls("['predict_one()']")))
    def test_negative(self):
        self.assertTrue(compare("['what_if_one(id=1,outdoor_temperature=-2.0)']","['what_if_one(id=1, outdoor_temperature=-2)']")['ast_safe'])
    def test_size_limit(self):
        with self.assertRaises(ParseError):parse_calls(' '*40001)

if __name__=='__main__':unittest.main()
