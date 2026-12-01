"""Run generated SQL on DuckDB to pin the semantics we rely on (or knowingly differ from)."""

import datetime as dt
from decimal import Decimal

import duckdb
import pytest

from converter.dialect import cast, sql_type
from converter.expressions import parse_expression
from converter.translate import value_sql


@pytest.fixture(scope="module")
def con():
    return duckdb.connect()


def scalar(con, sql):
    return con.sql(sql).fetchall()[0][0]


def translate(text, ports):
    return value_sql(parse_expression(text), lambda name: ports[name])[0]


@pytest.mark.parametrize(
    "value, expected",
    [
        # Oracle stores into NUMBER(p,0) by rounding half away from zero.
        ("0.42", Decimal("0")),
        ("0.5", Decimal("1")),
        ("-0.5", Decimal("-1")),
        ("2.5", Decimal("3")),
        ("-1.5", Decimal("-2")),
        ("1.49", Decimal("1")),
    ],
)
@pytest.mark.parametrize("source_type", ["double", "decimal(10,3)"])
def test_target_cast_to_number_rounds_like_oracle(con, value, expected, source_type):
    target = sql_type("number", 15, 0)
    assert scalar(con, f"select {cast(f'{value}::{source_type}', target)}") == expected


def test_target_cast_keeps_scale(con):
    assert scalar(con, f"select {cast('0.425::double', sql_type('number(p,s)', 12, 2))}") == Decimal("0.43")


def test_target_cast_overflow_fails_loudly(con):
    with pytest.raises(duckdb.ConversionException):
        scalar(con, f"select {cast('123456789::integer', sql_type('number', 8, 0))}")


def test_integer_divided_by_100_is_not_integer_division(con):
    sql = translate("A / 100", {"A": ("a", "integer")})
    assert scalar(con, f"select {sql} from (select 42::integer as a)") == pytest.approx(0.42)


@pytest.mark.parametrize(
    "text, expected",
    [
        ("NOT A = B", 0),  # Informatica: (NOT 2) = 1 -> 0 = 1 -> FALSE; SQL's not (2 = 1) would be TRUE
        ("NOT (A = B)", 1),
        ("A - B - B", 0),
        ("A + B * A", 4),
    ],
)
def test_printed_sql_evaluates_like_the_informatica_parse(con, text, expected):
    sql = translate(text, {"A": ("a", "integer"), "B": ("b", "integer")})
    assert scalar(con, f"select {sql} from (select 2::integer as a, 1::integer as b)") == expected


def test_division_by_zero_is_infinity(con):
    # DuckDB returns inf. Informatica's behaviour is not verified against its docs.
    sql = translate("A / B", {"A": ("a", "integer"), "B": ("b", "integer")})
    assert scalar(con, f"select {sql} from (select 1::integer as a, 0::integer as b)") == float("inf")


@pytest.mark.parametrize(
    "text, year",
    [
        # Assumed century for two-digit years (DuckDB %y): 00-68 -> 20xx, 69-99 -> 19xx.
        # Informatica's rule for YY may differ (listed risk); the sample data is 2024-2025.
        ("01-09-24", 2024),
        ("01-09-68", 2068),
        ("01-09-69", 1969),
        ("01-09-99", 1999),
    ],
)
def test_two_digit_year_century(con, text, year):
    sql = translate("TO_DATE(S, 'DD-MM-YY')", {"S": (f"'{text}'", "string")})
    assert scalar(con, f"select {sql}").year == year


def test_sample_day_round_trip_equals_day_truncation(con):
    sql = translate("TO_DATE(TO_CHAR(T, 'DD-MM-YY'), 'DD-MM-YY')", {"T": ("t", "date/time")})
    got = scalar(con, f"select {sql} from (select timestamp '2025-03-07 18:46:00' as t)")
    assert got == dt.datetime(2025, 3, 7)


@pytest.mark.parametrize(
    "text, expected",
    [
        # Regression (independent code review): unary minus/plus must keep its operand together.
        ("-(A + B)", -5),
        ("-(A - B) * 2", 2),
        ("-(A * B)", -6),
        ("+(A + B)", 5),
        ("- -A", 2),
        ("-(-(A + B))", 5),
    ],
)
def test_unary_operators_keep_their_operand_together(con, text, expected):
    sql = translate(text, {"A": ("a", "integer"), "B": ("b", "integer")})
    assert scalar(con, f"select {sql} from (select 2::integer as a, 3::integer as b)") == expected
