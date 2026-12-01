"""Tests for converter.translate: Informatica expression tree to DuckDB SQL."""

import re

import pytest

from converter.expressions import parse_expression
from converter.report import Unsupported
from converter.translate import condition_sql, value_sql

# Port name -> (SQL reference, Informatica datatype)
PORTS = {
    "N": ("t.n", "decimal"),
    "M": ("t.m", "integer"),
    "D": ("t.d", "double"),
    "S": ("t.s", "string"),
    "DT": ("t.dt", "date/time"),
}


def resolve(name):
    try:
        return PORTS[name]
    except KeyError:
        raise Unsupported(f"unknown port {name}") from None


def v(text):
    return value_sql(parse_expression(text), resolve)


def c(text):
    return condition_sql(parse_expression(text), resolve)


def test_literals_and_names():
    assert v("42") == ("42", "number")
    assert v("'abc'") == ("'abc'", "string")
    assert v("NULL") == ("null", "null")
    assert v("N") == ("t.n", "number")
    assert v("DT") == ("t.dt", "date")


def test_arithmetic_keeps_division_and_grouping():
    assert v("N / 100") == ("t.n / 100", "number")
    assert v("(N + M) * -D") == ("(t.n + t.m) * (-t.d)", "number")


def test_comparison_as_a_value_becomes_1_or_0():
    # Informatica has no boolean port type; TRUE is 1, NULL stays NULL.
    assert v("N > M") == ("cast(t.n > t.m as integer)", "number")


def test_not_equal_is_printed_as_sql():
    assert c("S != 'x'") == "t.s <> 'x'"


def test_iif_three_arguments_nested():
    sql, kind = v("IIF(N >= 0.15, 'A',\r\nIIF(N >= 0.09, 'B', 'C'))")
    assert sql == "case when t.n >= 0.15 then 'A' else case when t.n >= 0.09 then 'B' else 'C' end end"
    assert kind == "string"


@pytest.mark.parametrize(
    "text, default",
    [("IIF(N > 0, M)", "0"), ("IIF(N > 0, S)", "''"), ("IIF(N > 0, DT)", "null")],
)
def test_iif_two_arguments_default_depends_on_type(text, default):
    sql, _ = v(text)
    assert sql.endswith(f"else {default} end")


def test_iif_two_arguments_without_a_type_is_unsupported():
    with pytest.raises(Unsupported, match="IIF"):
        v("IIF(N > 0, NULL)")


def test_iif_branches_of_different_types_are_unsupported():
    with pytest.raises(Unsupported, match="IIF"):
        v("IIF(N > 0, 1, 'x')")


def test_numeric_condition_means_not_zero():
    assert v("IIF(M, 1, 0)") == ("case when t.m <> 0 then 1 else 0 end", "number")


def test_isnull_and_not():
    assert c("NOT ISNULL(S)") == "not (t.s is null)"
    assert v("ISNULL(S)") == ("cast(t.s is null as integer)", "number")


def test_logical_operators():
    assert c("S = 'Y' OR S = '1'") == "(t.s = 'Y') or (t.s = '1')"
    assert c("N > 0 AND (M > 0 OR D > 0)") == "(t.n > 0) and ((t.m > 0) or (t.d > 0))"


# The SQL must mean what the Informatica parse means, whatever SQL's own precedence is:
# every non-atomic operand is parenthesised.


def test_not_binds_to_its_operand_only():
    # Informatica: (NOT M) = N, with NOT M being 1 or 0.
    assert c("NOT M = N") == "cast(not (t.m <> 0) as integer) = t.n"


def test_nested_operators_are_always_parenthesised():
    assert v("N + M * D") == ("t.n + (t.m * t.d)", "number")
    assert v("N - M - D") == ("(t.n - t.m) - t.d", "number")
    assert v("S || S || S") == ("(t.s || t.s) || t.s", "string")
    assert c("N = M < D") == "t.n = cast(t.m < t.d as integer)"


def test_string_functions():
    assert v("UPPER(LTRIM(RTRIM(S)))") == ("upper(ltrim(rtrim(t.s)))", "string")


def test_trunc_depends_on_type():
    assert v("TRUNC(DT)") == ("date_trunc('day', t.dt)", "date")
    assert v("TRUNC(D)") == ("trunc(t.d)", "number")


def test_to_char_and_to_date():
    assert v("TO_CHAR(DT, 'DD-MM-YY')") == ("strftime(t.dt, '%d-%m-%y')", "string")
    assert v("TO_DATE(S, 'YYYY-MM-DD')") == ("strptime(t.s, '%Y-%m-%d')", "date")


def test_sample_ordered_at_day_expression():
    sql, kind = v("TO_DATE(TO_CHAR(DT, 'DD-MM-YY'), 'DD-MM-YY')")
    assert sql == "strptime(strftime(t.dt, '%d-%m-%y'), '%d-%m-%y')"
    assert kind == "date"


@pytest.mark.parametrize(
    "text, message",
    [
        ("SUM(N)", "Aggregator"),
        ("COUNT(*)", "Aggregator"),
        ("DATE_DIFF(DT, DT, 'DD')", "DATE_DIFF"),
        ("NOSUCHFN(N)", "NOSUCHFN"),
        ("$$RUN_DATE", "parameter"),
        ("UNKNOWN_PORT", "UNKNOWN_PORT"),
        ("TO_DATE(S)", "TO_DATE"),
        ("TO_DATE(S, S)", "format"),
        ("TO_CHAR(N, 'DD')", "TO_CHAR"),
        ("TRUNC(DT, 'MM')", "TRUNC"),
        ("LTRIM(S, 'x')", "LTRIM"),
        ("UPPER(N)", "UPPER"),
        ("S + 1", "+"),
        ("IIF(S, 1, 0)", "condition"),
    ],
)
def test_unsupported_constructs_raise(text, message):
    with pytest.raises(Unsupported, match=message.replace("$", r"\$").replace("+", r"\+")):
        v(text)


# --- aggregate mode (Aggregator ports) -------------------------------------------

from converter.translate import has_aggregate  # noqa: E402

INNER = {"N": ("u.n", "decimal"), "S": ("u.s", "string"), "DT": ("u.dt", "date/time"), "G": ("u.g", "string")}


def outer(name):
    """Outside an aggregate call only group-by ports may be referenced."""
    if name == "G":
        return INNER[name]
    raise Unsupported(f"refers to non-group-by port {name} outside an aggregate")


def a(text):
    return value_sql(parse_expression(text), outer, inner=lambda n: INNER[n])


@pytest.mark.parametrize(
    "text, expected",
    [
        ("SUM(N)", ("sum(u.n)", "number")),
        ("SUM(N * 2)", ("sum(u.n * 2)", "number")),
        ("SUM(N) / COUNT(N)", ("sum(u.n) / count(u.n)", "number")),
        ("COUNT(*)", ("count(*)", "number")),
        ("COUNT(S)", ("count(u.s)", "number")),
        ("MIN(S)", ("min(u.s)", "string")),
        ("MAX(DT)", ("max(u.dt)", "date")),
        ("SUM(IIF(S = 'HIGH', 1, 0))", ("sum(case when u.s = 'HIGH' then 1 else 0 end)", "number")),
        ("IIF(COUNT(N) > 1, 'many', G)", ("case when count(u.n) > 1 then 'many' else u.g end", "string")),
    ],
)
def test_aggregate_expressions(text, expected):
    assert a(text) == expected


@pytest.mark.parametrize(
    "text, message",
    [
        ("SUM(N) + N", "outside an aggregate"),
        ("SUM(MAX(N))", "nested"),
        ("SUM(N, N > 0)", "conditional"),
        ("COUNT(N, N > 0)", "conditional"),
        ("AVG(N)", "AVG"),
        ("SUM(S)", "SUM expects number"),
        ("MIN(*)", "only valid in COUNT"),
    ],
)
def test_unsupported_aggregate_expressions(text, message):
    with pytest.raises(Unsupported, match=re.escape(message)):
        a(text)


def test_has_aggregate():
    assert has_aggregate(parse_expression("IIF(G = 'x', SUM(N), 0)"))
    assert has_aggregate(parse_expression("count(*)"))
    assert not has_aggregate(parse_expression("UPPER(G) || 'x'"))


def test_unary_minus_wraps_a_non_atomic_operand():
    assert v("-(N + M)") == ("(-(t.n + t.m))", "number")
    assert v("- -N") == ("(-(-t.n))", "number")
