"""Joiner (Tier 2): join types, master/detail sides, join condition, NULL keys.

Semantics (see NOTES.md for the citations): Normal keeps matching rows; Master Outer keeps
all detail rows; Detail Outer keeps all master rows; Full Outer keeps both. The Joiner
does not match NULL values. Master ports have MASTER in PORTTYPE.
"""

import re

import duckdb
import pytest

from converter.transforms import convert_folder
from tests.builders import connect, folder, instance, mapping, port, source_instance, table, target_instance, transformation

MASTER_ROWS = [(1, "m1"), (2, "m2a"), (2, "m2b")]
DETAIL_ROWS = [(2, "d2"), (3, "d3"), (None, "dnull")]
NORMAL = [(2, "m2a", 2, "d2"), (2, "m2b", 2, "d2")]
EXPECTED = {
    "Normal Join": NORMAL,
    "Master Outer Join": NORMAL + [(None, None, 3, "d3"), (None, None, None, "dnull")],
    "Detail Outer Join": NORMAL + [(1, "m1", None, None)],
    "Full Outer Join": NORMAL + [(1, "m1", None, None), (None, None, 3, "d3"), (None, None, None, "dnull")],
}
KEY = ("KEY", "number", 10, 0)
VAL = ("VAL", "varchar2", 10, 0)
TGT = table("TGT_J", ("MKEY", "number", 10, 0), ("MVAL", "varchar2", 10, 0),
            ("DKEY", "number", 10, 0), ("DVAL", "varchar2", 10, 0))


def joiner_folder(join_type="Normal Join", condition="KEY_M = KEY_D", swap_sides=False, key_d_type="decimal",
                  extra_ports=(), extra_connectors=(), **attributes):
    """SRC_M -> SQ_M -> JNR_X <- SQ_D <- SRC_D; JNR_X -> TGT_J. Ports *_M are master unless swapped."""
    m_type, d_type = ("INPUT/OUTPUT", "INPUT/OUTPUT/MASTER") if swap_sides else ("INPUT/OUTPUT/MASTER", "INPUT/OUTPUT")
    jnr = transformation(
        "JNR_X", "Joiner",
        port("KEY_M", m_type, "decimal"), port("VAL_M", m_type),
        port("KEY_D", d_type, key_d_type), port("VAL_D", d_type),
        *extra_ports,
        **{"Join Type": join_type, "Join Condition": condition, **attributes},
    )
    sqs = [transformation(f"SQ_{s}", "Source Qualifier", port("KEY", datatype="decimal"), port("VAL")) for s in "MD"]
    sources = [table(f"SRC_{s}", KEY, VAL, owner="OWN", db="DB") for s in "MD"]
    connectors = []
    for s in "MD":
        connectors += [connect(f"SRC_{s}.KEY", f"SQ_{s}.KEY"), connect(f"SRC_{s}.VAL", f"SQ_{s}.VAL"),
                       connect(f"SQ_{s}.KEY", f"JNR_X.KEY_{s}"), connect(f"SQ_{s}.VAL", f"JNR_X.VAL_{s}")]
    connectors += [connect("JNR_X.KEY_M", "TGT_J.MKEY"), connect("JNR_X.VAL_M", "TGT_J.MVAL"),
                   connect("JNR_X.KEY_D", "TGT_J.DKEY"), connect("JNR_X.VAL_D", "TGT_J.DVAL")]
    instances = [source_instance("SRC_M", "SRC_M"), source_instance("SRC_D", "SRC_D"),
                 instance("SQ_M", type_="Source Qualifier", sources=["SRC_M"]),
                 instance("SQ_D", type_="Source Qualifier", sources=["SRC_D"]),
                 instance("JNR_X", type_="Joiner"), target_instance("TGT_J", "TGT_J")]
    return folder(sources, [TGT], [mapping("m", [*sqs, jnr], instances, [*connectors, *extra_connectors])])


def the_model(f):
    (m,), _ = convert_folder(f)
    return m


def run(f, master_rows=MASTER_ROWS, detail_rows=DETAIL_ROWS):
    m = the_model(f)
    assert not m.failed, m.issues
    con = duckdb.connect()
    con.sql("create schema own")
    for name, rows in (("src_m", master_rows), ("src_d", detail_rows)):
        con.sql(f"create table own.{name} (key decimal(10,0), val varchar)")
        for key, val in rows:
            con.sql(f"insert into own.{name} values ({'null' if key is None else key}, '{val}')")
    sql = re.sub(r"\{\{ source\('(\w+)', '(\w+)'\) \}\}", r"\1.\2", m.sql)
    return ordered(((None if k is None else int(k)), v, (None if dk is None else int(dk)), dv)
                   for k, v, dk, dv in con.sql(sql).fetchall())


def ordered(rows):
    """A multiset as a sorted list; repr sorts rows that contain NULLs."""
    return sorted(rows, key=repr)


def errors(f):
    return [f"{i.location}: {i.message}" for i in the_model(f).issues if i.severity == "error"]


# --- join types on the fixture ---------------------------------------------------


@pytest.mark.parametrize("join_type", sorted(EXPECTED))
def test_join_type_on_the_fixture(join_type):
    assert run(joiner_folder(join_type)) == ordered(EXPECTED[join_type])


def test_null_keys_on_both_sides_never_match():
    masters = MASTER_ROWS + [(None, "mnull")]
    assert run(joiner_folder("Normal Join"), master_rows=masters) == ordered(NORMAL)
    rows = run(joiner_folder("Master Outer Join"), master_rows=masters)
    assert (None, None, None, "dnull") in rows
    assert not any(v == "mnull" for _, v, _, _ in rows)


def test_master_side_comes_from_porttype_not_from_position():
    # Same data, MASTER on the *_D ports: the SRC_D rows are now the master side, so a
    # Master Outer Join keeps every SRC_M row (the detail side now).
    rows = run(joiner_folder("Master Outer Join", swap_sides=True))
    assert rows == ordered(EXPECTED["Detail Outer Join"])


# --- generated SQL ---------------------------------------------------------------


def test_sql_for_each_join_type():
    expected = {
        "Normal Join": "from sq_d as d\n    inner join sq_m as m\n        on d.key = m.key\n",
        "Master Outer Join": "from sq_d as d\n    left join sq_m as m\n        on d.key = m.key\n",
        "Detail Outer Join": "from sq_m as m\n    left join sq_d as d\n        on d.key = m.key\n",
        "Full Outer Join": "from sq_d as d\n    full outer join sq_m as m\n        on d.key = m.key\n",
    }
    for join_type, from_clause in expected.items():
        sql = the_model(joiner_folder(join_type)).sql
        assert f"    {from_clause}" in sql, join_type
        assert "        m.key as key_m,\n        m.val as val_m,\n        d.key as key_d,\n        d.val as val_d\n" in sql


def test_condition_operand_order_does_not_matter():
    a = the_model(joiner_folder(condition="KEY_M = KEY_D"))
    b = the_model(joiner_folder(condition="key_d = key_m"))
    assert not a.failed and not b.failed
    assert a.sql == b.sql


def test_several_conditions_joined_with_and():
    sql = the_model(joiner_folder(condition="KEY_M = KEY_D AND VAL_D = VAL_M")).sql
    assert "        on d.key = m.key\n        and d.val = m.val\n" in sql


def test_key_ports_are_read_even_when_not_output():
    f = joiner_folder(
        condition="K2_M = K2_D",
        extra_ports=[port("K2_M", "INPUT/MASTER", "decimal"), port("K2_D", "INPUT", "decimal")],
        extra_connectors=[connect("SQ_M.KEY", "JNR_X.K2_M"), connect("SQ_D.KEY", "JNR_X.K2_D")],
    )
    assert "on d.key = m.key" in the_model(f).sql


# --- unsupported -----------------------------------------------------------------


@pytest.mark.parametrize(
    "condition, message",
    [
        ("KEY_M = KEY_D OR VAL_M = VAL_D", "AND"),
        ("KEY_M > KEY_D", "equality"),
        ("KEY_M = KEY_D + 1", "plain port names"),
        ("KEY_M = VAL_M", "master and a detail"),
        ("KEY_M = NOPE", "unknown port NOPE"),
        ("", "no join condition"),
    ],
)
def test_unsupported_conditions(condition, message):
    assert any(message in e for e in errors(joiner_folder(condition=condition)))


def test_ports_of_different_datatypes_fail_explicitly():
    errs = errors(joiner_folder(key_d_type="string"))
    assert any("different datatypes" in e and "decimal" in e and "string" in e for e in errs)


@pytest.mark.parametrize(
    "attributes, message",
    [
        ({"Case Sensitive String Comparison": "NO"}, "Case Sensitive"),
        ({"Transformation Scope": "Transaction"}, "Transformation Scope"),
    ],
)
def test_unsupported_attributes(attributes, message):
    assert any(message in e for e in errors(joiner_folder(**attributes)))


def test_unknown_join_type_fails():
    assert any("join type" in e for e in errors(joiner_folder("Cross Join")))


def test_input_default_on_a_joiner_port_fails():
    f = joiner_folder()
    jnr = f.mappings["m"].transformations["JNR_X"]
    ports = tuple(p if p.name != "KEY_D" else p.__class__(**{**p.__dict__, "default_value": "0"}) for p in jnr.ports)
    f.mappings["m"].transformations["JNR_X"] = jnr.__class__(jnr.name, jnr.type, ports, jnr.attributes)
    assert any("KEY_D" in e and "default" in e for e in errors(f))


def test_side_reading_from_two_instances_fails():
    f = joiner_folder(extra_connectors=[])
    m = f.mappings["m"]
    # Feed VAL_M from the detail Source Qualifier instead: the master side now reads two instances.
    connectors = tuple(c if c.to_field != "VAL_M" else connect("SQ_D.VAL", "JNR_X.VAL_M") for c in m.connectors)
    f.mappings["m"] = mapping("m", m.transformations.values(), m.instances.values(), connectors)
    assert any("master side reads from 2 instances" in e for e in errors(f))
