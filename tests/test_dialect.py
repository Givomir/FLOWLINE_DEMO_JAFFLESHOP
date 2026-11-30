"""Tests for converter.dialect: DuckDB types, casts and date formats."""

import pytest

from converter.dialect import RESERVED, cast, date_format, ident, lossy_cast, sql_type
from converter.model import Field, Port
from converter.report import Unsupported


@pytest.mark.parametrize(
    "datatype, precision, scale, expected",
    [
        ("varchar2", 100, 0, "varchar"),
        ("char", 1, 0, "varchar"),
        ("nvarchar2", 10, 0, "varchar"),
        ("number(p,s)", 12, 2, "decimal(12,2)"),
        ("number", 15, 0, "decimal(15,0)"),
        ("date", 19, 0, "timestamp"),
        ("timestamp", 19, 6, "timestamp"),
    ],
)
def test_oracle_types(datatype, precision, scale, expected):
    assert sql_type(datatype, precision, scale) == expected


@pytest.mark.parametrize("datatype, precision", [("blob", 0), ("number", 0), ("number", 39), ("xmltype", 0)])
def test_unsupported_types_raise(datatype, precision):
    with pytest.raises(Unsupported, match=datatype):
        sql_type(datatype, precision, 0)


def test_cast():
    assert cast("x.a", "decimal(15,0)") == "cast(x.a as decimal(15,0))"


def p(datatype, precision=10, scale=0):
    return Port("P", "OUTPUT", datatype, precision, scale, None, None)


def f(datatype, precision=10, scale=0):
    return Field("F", datatype, precision, scale)


@pytest.mark.parametrize(
    "port, field, lossy",
    [
        (p("string", 200), f("varchar2", 10), False),  # lengths are not enforced
        (p("decimal", 12, 2), f("number(p,s)", 12, 2), False),
        (p("decimal", 12, 2), f("number", 15, 0), True),  # drops decimals
        (p("decimal", 14, 2), f("number(p,s)", 12, 2), True),  # may overflow
        (p("double", 15, 0), f("number", 15, 0), True),  # double is not exact
        (p("integer", 10, 0), f("number", 15, 0), False),
        (p("integer", 10, 0), f("number(p,s)", 1, 0), True),
        (p("date/time", 29, 9), f("date", 19, 0), False),
        (p("string", 10), f("date", 19, 0), True),
        (p("string", 10), f("number", 15, 0), True),
    ],
)
def test_lossy_cast(port, field, lossy):
    reason = lossy_cast(port, field)
    assert (reason is not None) == lossy


@pytest.mark.parametrize(
    "fmt, expected",
    [
        ("DD-MM-YY", "%d-%m-%y"),
        ("YYYY/MM/DD HH24:MI:SS", "%Y/%m/%d %H:%M:%S"),
        ("dd.mm.yyyy", "%d.%m.%Y"),
    ],
)
def test_date_format(fmt, expected):
    assert date_format(fmt) == expected


@pytest.mark.parametrize("fmt", ["MON-YY", "HH:MI", "RR", "DD-MM-YY AM", "%d"])
def test_unknown_date_format_tokens_raise(fmt):
    with pytest.raises(Unsupported):
        date_format(fmt)


def test_identifiers_are_lower_case_and_quoted_only_when_reserved():
    assert ident("CUSTOMER_ID") == "customer_id"
    assert ident("ORDER") == '"order"'
    assert ident("Left") == '"left"'
    assert ident("NAME") == "name"


def test_reserved_words_match_duckdb():
    import duckdb

    rows = duckdb.connect().sql(
        "select keyword_name from duckdb_keywords() where keyword_category in ('reserved', 'type_function')"
    ).fetchall()
    assert RESERVED == {name for (name,) in rows}
