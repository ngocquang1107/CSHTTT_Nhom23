"""Conservative structural scoring. Never execute an LLM-generated function call.

Standard-library only; Python >=3.10. Keywords are sorted, numeric feature
literals are normalized, call multiplicity is preserved. Only entire sequences
of whitelisted, argument-free informational calls may commute.
"""
from __future__ import annotations
import ast
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

FEATURES = {'indoor_temperature', 'outdoor_temperature', 'past_electricity'}
FILTERS = {f'{name}_{bound}' for name in FEATURES for bound in ('min', 'max')}
INFO_CALLS = frozenset({'available_functions','about_dataset','about_dataset_in_depth',
                        'about_model','model_accuracy','about_explainer'})
NO_ARGS = INFO_CALLS | {'show_ids','count_all'}
BY_ID = {'show_one','predict_one','explain_one','cfes_one','mistake_one'}
BY_GROUP = {'count_group','show_group','predict_group','explain_group','mistake_group'}
KNOWN = NO_ARGS | BY_ID | BY_GROUP | {'predict_new','what_if_one'}

class ParseError(ValueError):
    pass

@dataclass(frozen=True)
class Call:
    name: str
    kwargs: tuple[tuple[str, tuple[str, Any]], ...]


def bounded_parse(text: str) -> ast.expr:
    if not isinstance(text,str) or len(text)>40000:
        raise ParseError('size_or_type_limit')
    try:
        node=ast.parse(text.strip(),mode='eval').body
    except (SyntaxError,ValueError,MemoryError,RecursionError) as e:
        raise ParseError('invalid_python_expression') from e
    if sum(1 for _ in ast.walk(node))>3000:
        raise ParseError('ast_node_limit')
    return node


def literal(node: ast.expr) -> tuple[str, Any]:
    # A restricted literal reader; no calls, arithmetic, attribute access or eval.
    if isinstance(node,ast.UnaryOp) and isinstance(node.op,(ast.UAdd,ast.USub)):
        kind,value=literal(node.operand)
        if kind not in ('integer','number'):
            raise ParseError('non_numeric_unary')
        return kind,(-value if isinstance(node.op,ast.USub) else value)
    if not isinstance(node,ast.Constant):
        raise ParseError('non_literal_argument')
    value=node.value
    if isinstance(value,bool): return ('boolean',value)
    if isinstance(value,int): return ('integer',Decimal(value))
    if isinstance(value,float):
        d=Decimal(str(value))
        if not d.is_finite(): raise ParseError('nonfinite_number')
        return ('number',d)
    if isinstance(value,str): return ('string',value)
    if value is None: return ('null',None)
    raise ParseError('unsupported_literal')


def parse_calls(raw: str) -> tuple[Call,...]:
    outer=bounded_parse(raw)
    if not isinstance(outer,ast.List):
        raise ParseError('outer_must_be_list')
    if len(outer.elts)>100:
        raise ParseError('too_many_calls')
    result=[]
    for item in outer.elts:
        if not isinstance(item,ast.Constant) or not isinstance(item.value,str):
            raise ParseError('outer_items_must_be_strings')
        node=bounded_parse(item.value)
        if isinstance(node,(ast.List,ast.Tuple)):
            raise ParseError('packed_calls_inside_string')
        if not isinstance(node,ast.Call) or not isinstance(node.func,ast.Name):
            raise ParseError('not_a_simple_call')
        if node.args:
            raise ParseError('positional_arguments_not_supported')
        kwargs={}
        for kw in node.keywords:
            if kw.arg is None or kw.arg in kwargs:
                raise ParseError('duplicate_or_expanded_keyword')
            kind,value=literal(kw.value)
            # Feature values 22 and 22.0 are equivalent. IDs retain integer type.
            if kw.arg!='id' and kind=='integer': kind='number'
            kwargs[kw.arg]=(kind,value)
        result.append(Call(node.func.id,tuple(sorted(kwargs.items()))))
    return tuple(result)


def schema_issues(calls: tuple[Call,...]) -> list[str]:
    issues=[]
    for call in calls:
        kw=dict(call.kwargs)
        if call.name not in KNOWN:
            issues.append('unknown_function:'+call.name); continue
        allowed=set()
        required=set()
        if call.name in BY_ID: allowed={'id'};required={'id'}
        elif call.name in BY_GROUP: allowed=FILTERS
        elif call.name=='predict_new': allowed=FEATURES;required=FEATURES
        elif call.name=='what_if_one': allowed=FEATURES|{'id'};required={'id'}
        if set(kw)-allowed: issues.append('unexpected_keyword:'+call.name)
        if required-set(kw): issues.append('missing_required_keyword:'+call.name)
        for key,(kind,_) in kw.items():
            if key=='id' and kind!='integer': issues.append('non_integer_id')
            elif key in FEATURES|FILTERS and kind!='number': issues.append('non_numeric_feature')
    return issues


def safe_equal(expected: tuple[Call,...],generated: tuple[Call,...]) -> bool:
    if expected==generated: return True
    # Do NOT apply set conversion: duplicates must not disappear.
    if all(c.name in INFO_CALLS and not c.kwargs for c in expected+generated):
        return Counter(expected)==Counter(generated)
    return False


def compare(expected_raw: str,generated_raw: str) -> dict:
    exact=(expected_raw==generated_raw)
    try: expected=parse_calls(expected_raw);ee=''
    except ParseError as e: expected=None;ee=str(e)
    try: generated=parse_calls(generated_raw);ge=''
    except ParseError as e: generated=None;ge=str(e)
    es=schema_issues(expected) if expected is not None else []
    gs=schema_issues(generated) if generated is not None else []
    ordered=expected is not None and generated is not None and expected==generated
    safe=expected is not None and generated is not None and safe_equal(expected,generated)
    # Comparison is against the stored labels. Schema issues are reported separately;
    # this allows transparent re-scoring even when a historical label is invalid.
    if safe:
        category='exact_match' if exact else ('format_only' if ordered else 'allowed_reordering')
    elif ee or es: category='reference_issue'
    elif ge: category='invalid_output_structure'
    elif gs: category='invalid_output_schema'
    elif not expected and generated: category='unsolicited_calls'
    elif expected and not generated: category='missing_all_calls'
    else:
        en=Counter(c.name for c in expected)
        gn=Counter(c.name for c in generated)
        if en==gn:
            if Counter(expected)==Counter(generated): category='order_not_approved'
            else:
                eids=Counter(v for c in expected for k,v in c.kwargs if k=='id')
                gids=Counter(v for c in generated for k,v in c.kwargs if k=='id')
                category='id_mismatch' if eids!=gids else 'argument_mismatch'
        elif not (en-gn): category='extra_calls'
        elif not (gn-en): category='missing_some_calls'
        else: category='function_mismatch'
    return dict(exact_match=exact,ast_ordered=ordered,ast_safe=safe,
                category=category,expected_parse_error=ee,generated_parse_error=ge,
                expected_schema_issues=';'.join(es),generated_schema_issues=';'.join(gs),
                generated_valid=generated is not None and not gs,
                expected_call_count=len(expected) if expected is not None else -1)
