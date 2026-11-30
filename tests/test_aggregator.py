"""Aggregator (Tier 2): group-by, aggregate and "neither" ports; generated singular tests.

Semantics (see NOTES.md for the citations): aggregate functions ignore NULLs, an all-NULL
group gives COUNT 0 and NULL for the others; with no group-by port Informatica returns
one row for all input (unsupported here); Informatica creates no group for NULL group
keys while SQL makes one group, so a test checks the group-by inputs are never NULL.
"""

import re

import duckdb
import pytest

from converter.transforms import convert_folder
from tests.builders import connect, folder, instance, mapping, port, source_instance, table, target_instance, transformation

ROWS = [
    ("A", 10, "c", "x1"), ("A", None, "c", "x2"), ("A", 20, "c", "x3"),
    ("B", None, "k", "y"),
    (None, 5, "n", "z"), (None, 7, "n", "z"),
]
GROUP_BY = "GROUPBY"
OUTPUTS = {  # port -> (expression, Informatica datatype, target field type)
    "S": ("SUM(VAL)", "decimal", ("number", 10, 0)),
    "C": ("COUNT(VAL)", "decimal", ("number", 10, 0)),
    "CS": ("COUNT(*)", "decimal", ("number", 10, 0)),
    "MN": ("MIN(VAL)", "decimal", ("number", 10, 0)),
    "MX": ("MAX(VAL)", "decimal", ("number", 10, 0)),
    "RATIO": ("SUM(VAL) / COUNT(VAL)", "decimal", ("number(p,s)", 12, 2)),
    "S2": ("SUM(VAL * 2)", "decimal", ("number", 10, 0)),
    "UG": ("UPPER(GRP)", "string", ("varchar2", 10, 0)),
}


def agg_folder(outputs=OUTPUTS, connected=None, extra_ports=(), group_by=True, **attributes):
    """SRC_A -> SQ_A -> AGG_X -> TGT_AGG. GRP is the group-by port; CONST and VARYING are neither."""
    connected = list(connected or ["GRP", "CONST", "VARYING", *outputs])
    agg = transformation(
        "AGG_X", "Aggregator",
        port("GRP", expression_type=GROUP_BY if group_by else "GENERAL"),
        port("VAL", "INPUT", "decimal"),
        port("CONST", expression_type="GENERAL"),
        port("VARYING", expression_type="GENERAL"),
        *[port(n, "OUTPUT", dt, expression=e, expression_type="GENERAL") for n, (e, dt, _) in outputs.items()],
        *extra_ports,
        **attributes,
    )
    fields = {"GRP": ("varchar2", 10, 0), "CONST": ("varchar2", 10, 0), "VARYING": ("varchar2", 10, 0)}
    fields.update({n: t for n, (_, _, t) in outputs.items()})
    target = table("TGT_AGG", *[(n, *fields[n]) for n in connected])
    source = table("SRC_A", ("GRP", "varchar2", 10, 0), ("VAL", "number", 10, 0), ("CONST", "varchar2", 10, 0),
                   ("VARYING", "varchar2", 10, 0), owner="OWN", db="DB")
    sq = transformation("SQ_A", "Source Qualifier", port("GRP"), port("VAL", datatype="decimal"), port("CONST"),
                        port("VARYING"))
    connectors = [connect(f"SRC_A.{c}", f"SQ_A.{c}") for c in ("GRP", "VAL", "CONST", "VARYING")]
    connectors += [connect(f"SQ_A.{c}", f"AGG_X.{c}") for c in ("GRP", "VAL", "CONST", "VARYING")]
    connectors += [connect(f"AGG_X.{c}", f"TGT_AGG.{c}") for c in connected]
    instances = [source_instance("SRC_A", "SRC_A"), instance("SQ_A", type_="Source Qualifier", sources=["SRC_A"]),
                 instance("AGG_X", type_="Aggregator"), target_instance("TGT_AGG", "TGT_AGG")]
    return folder([source], [target], [mapping("m", [sq, agg], instances, connectors)])


def the_model(f):
    (m,), _ = convert_folder(f)
    return m


def database(rows=ROWS):
    con = duckdb.connect()
    con.sql("create schema own")
    con.sql("create table own.src_a (grp varchar, val decimal(10,0), const varchar, varying varchar)")
    for row in rows:
        values = ", ".join("null" if v is None else (str(v) if isinstance(v, int) else f"'{v}'") for v in row)
        con.sql(f"insert into own.src_a values ({values})")
    return con


def runnable(sql):
    return re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", sql)


def query(con, sql):
    return con.sql(runnable(sql)).fetchall()


def singular(m, suffix):
    return next(sql for name, sql in m.singular_tests if name.endswith(suffix))


def errors(f):
    return [f"{i.location}: {i.message}" for i in the_model(f).issues if i.severity == "error"]


# --- results on the fixture ------------------------------------------------------


def test_fixture_results():
    m = the_model(agg_folder())
    assert not m.failed, m.issues
    rows = {r[0]: r for r in query(database(), m.sql)}
    columns = ["GRP", "CONST", "VARYING", *OUTPUTS]
    got = {k: {c: v for c, v in zip(columns, r) if c != "VARYING"} for k, r in rows.items()}
    num = lambda v: None if v is None else float(v)  # noqa: E731
    simplified = {k: {c: (num(v) if c not in ("GRP", "CONST", "UG") else v) for c, v in r.items()} for k, r in got.items()}
    assert simplified == {
        "A": {"GRP": "A", "CONST": "c", "S": 30, "C": 2, "CS": 3, "MN": 10, "MX": 20, "RATIO": 15, "S2": 60, "UG": "A"},
        "B": {"GRP": "B", "CONST": "k", "S": None, "C": 0, "CS": 1, "MN": None, "MX": None, "RATIO": None, "S2": None,
              "UG": "B"},
        # SQL groups the NULL keys together (Informatica would not); the generated test catches it.
        None: {"GRP": None, "CONST": "n", "S": 12, "C": 2, "CS": 2, "MN": 5, "MX": 7, "RATIO": 6, "S2": 24, "UG": None},
    }


def test_empty_input_gives_no_rows():
    assert query(database(rows=[]), the_model(agg_folder()).sql) == []


def test_group_key_not_null_test_fails_on_null_keys():
    m = the_model(agg_folder())
    test_sql = singular(m, "__grp__group_key_not_null")
    assert len(query(database(), test_sql)) == 2
    assert query(database(rows=[r for r in ROWS if r[0] is not None]), test_sql) == []
    assert any("AGG_X.GRP" in i.location and "not create a group" in i.message for i in m.issues)


def test_single_value_per_group_test_passes_for_constant_and_fails_for_varying_port():
    m = the_model(agg_folder())
    assert query(database(), singular(m, "__const__single_value_per_group")) == []
    assert [r[0] for r in query(database(), singular(m, "__varying__single_value_per_group"))] == ["A"]


def test_neither_ports_use_any_value_with_a_warning():
    m = the_model(agg_folder())
    assert "any_value(sq_a.const) as const" in m.sql
    warned = {i.location for i in m.issues if i.severity == "warning" and "any_value" in i.message}
    assert warned == {"AGG_X.CONST", "AGG_X.VARYING"}


def test_expression_over_group_by_ports_needs_no_any_value():
    sql = the_model(agg_folder()).sql
    assert "upper(sq_a.grp) as ug" in sql
    assert "    group by sq_a.grp\n" in sql


def test_group_by_port_is_read_even_when_not_demanded():
    m = the_model(agg_folder(connected=["S"]))
    assert "    group by sq_a.grp\n" in m.sql
    assert "cast(grp as varchar) as grp" in m.sql


# --- unsupported -----------------------------------------------------------------


@pytest.mark.parametrize(
    "outputs, message",
    [
        ({"S": ("SUM(MAX(VAL))", "decimal", ("number", 10, 0))}, "nested"),
        ({"S": ("SUM(VAL, VAL > 0)", "decimal", ("number", 10, 0))}, "conditional"),
        ({"S": ("AVG(VAL)", "decimal", ("number", 10, 0))}, "AVG"),
        ({"S": ("SUM(VAL) + LENGTH_IS_NOT_A_PORT", "decimal", ("number", 10, 0))}, "unknown port"),
        ({"S": ("SUM(VAL) + VAL", "decimal", ("number", 10, 0))}, "outside an aggregate"),
    ],
)
def test_unsupported_aggregate_ports(outputs, message):
    assert any(message in e for e in errors(agg_folder(outputs=outputs)))


def test_no_group_by_port_fails():
    assert any("no group-by port" in e for e in errors(agg_folder(group_by=False)))


def test_variable_port_fails():
    f = agg_folder(extra_ports=[port("V_X", "LOCAL VARIABLE", "decimal", expression="VAL")])
    assert any("variable" in e for e in errors(f))


def test_transformation_scope_other_than_all_input_fails():
    assert any("Transformation Scope" in e for e in errors(agg_folder(**{"Transformation Scope": "Transaction"})))
