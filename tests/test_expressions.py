"""Tests for converter.expressions: tokenizer and recursive-descent parser."""

import re
from pathlib import Path

import pytest

from converter.expressions import (
    Binary,
    Call,
    ExpressionError,
    Name,
    Null,
    Number,
    Param,
    Star,
    String,
    Unary,
    parse_expression,
)
from converter.parser import parse_file

SAMPLE = Path(__file__).parent.parent / "FLOWLINE_DEMO_JAFFLESHOP.xml"
A, B, C = Name("A"), Name("B"), Name("C")


def test_literals():
    assert parse_expression("42") == Number("42")
    assert parse_expression("0.15") == Number("0.15")
    assert parse_expression("'JAFFLE'") == String("JAFFLE")
    assert parse_expression("''") == String("")
    assert parse_expression("null") == Null()


def test_names_and_parameters():
    assert parse_expression("SUBTOTAL_IN") == Name("SUBTOTAL_IN")
    assert parse_expression("$$RUN_DATE") == Param("$$RUN_DATE")


def test_multiplication_binds_tighter_than_addition():
    assert parse_expression("A + B * C") == Binary("+", A, Binary("*", B, C))


# Operator precedence per the PowerCenter 10.5 Transformation Language Reference,
# "Operator Precedence", highest first: ( ); unary + - NOT; * / %; + -; ||;
# < <= > >=; = <> != ^=; AND; OR. Equal precedence evaluates left to right.


def test_binary_operators_are_left_associative():
    assert parse_expression("A - B - C") == Binary("-", Binary("-", A, B), C)
    assert parse_expression("A || B || C") == Binary("||", Binary("||", A, B), C)


def test_concatenation_binds_looser_than_addition():
    assert parse_expression("A || B + C") == Binary("||", A, Binary("+", B, C))
    assert parse_expression("A + B || C") == Binary("||", Binary("+", A, B), C)


def test_concatenation_binds_tighter_than_comparison():
    assert parse_expression("A || B < C") == Binary("<", Binary("||", A, B), C)


def test_unary_minus_binds_tightest():
    assert parse_expression("-A * B") == Binary("*", Unary("-", A), B)


def test_not_is_unary_and_binds_tighter_than_comparison():
    assert parse_expression("NOT A = B") == Binary("=", Unary("NOT", A), B)
    assert parse_expression("NOT NOT A") == Unary("NOT", Unary("NOT", A))
    assert parse_expression("NOT A * B") == Binary("*", Unary("NOT", A), B)


def test_comparison_below_arithmetic_and_above_logic():
    expr = parse_expression("A + 1 > B AND C = 2 OR NOT (A = B)")
    assert expr == Binary(
        "OR",
        Binary("AND", Binary(">", Binary("+", A, Number("1")), B), Binary("=", C, Number("2"))),
        Unary("NOT", Binary("=", A, B)),
    )


def test_relational_binds_tighter_than_equality():
    assert parse_expression("A = B < C") == Binary("=", A, Binary("<", B, C))


def test_not_equal_spellings_are_normalised():
    for op in ("<>", "!=", "^="):
        assert parse_expression(f"A {op} B") == Binary("<>", A, B)


def test_keywords_and_function_names_are_case_insensitive():
    assert parse_expression("iif(a and b, 1, 0)") == Call(
        "IIF", (Binary("AND", Name("a"), Name("b")), Number("1"), Number("0"))
    )


def test_nested_iif_with_crlf():
    expr = parse_expression("IIF(TAX_RATE >= 0.15,'EMEA',\r\nIIF(TAX_RATE >= 0.09,'APAC','AMER'))")
    inner = Call("IIF", (Binary(">=", Name("TAX_RATE"), Number("0.09")), String("APAC"), String("AMER")))
    assert expr == Call("IIF", (Binary(">=", Name("TAX_RATE"), Number("0.15")), String("EMEA"), inner))


def test_count_star_and_empty_argument_list():
    assert parse_expression("COUNT(*)") == Call("COUNT", (Star(),))
    assert parse_expression("SYSDATE()") == Call("SYSDATE", ())


def test_comments_are_skipped():
    assert parse_expression("A -- the first\r\n+ B // the second") == Binary("+", A, B)


@pytest.mark.parametrize(
    "text, message",
    [
        ("", "empty"),
        ("'open", "unterminated string"),
        ("(A + B", "expected ')'"),
        ("A B", "unexpected"),
        ('"A"', "unexpected character"),
        ("A +", "unexpected end"),
        ("F(A,)", "unexpected"),
        ("1e5", "unexpected"),
    ],
)
def test_syntax_errors(text, message):
    with pytest.raises(ExpressionError, match=re.escape(message)):
        parse_expression(text)


def test_every_expression_in_the_sample_parses():
    folder = parse_file(SAMPLE)
    texts = []
    for mapping in folder.mappings.values():
        for t in mapping.transformations.values():
            texts += [p.expression for p in t.ports if p.expression and p.expression != p.name]
            texts += [v for k, v in t.attributes.items() if k in ("Filter Condition", "Join Condition") and v]
    assert len(texts) == 200
    for text in texts:
        parse_expression(text)
