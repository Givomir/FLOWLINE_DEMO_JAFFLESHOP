"""Tests for converter.references: which source definitions become ref() and which source()."""

from pathlib import Path

from converter.parser import parse_file
from converter.references import Ref, Source, Unresolved, resolve_tables
from tests.builders import folder, mapping, source_instance, table, target_instance

SAMPLE = Path(__file__).parent.parent / "FLOWLINE_DEMO_JAFFLESHOP.xml"


def writer(name, *tables):
    return mapping(name, instances=[target_instance(t, t) for t in tables])


def reader(name, *keys):
    return mapping(name, instances=[source_instance(f"I_{db}_{t}", t, db) for db, t in keys])


def test_source_written_by_another_mapping_becomes_ref():
    f = folder(
        sources=[table("STAGE_X", "A", owner="S", db="DB_S")],
        targets=[table("STAGE_X", "A")],
        mappings=[writer("m_load", "STAGE_X"), reader("m_use", ("DB_S", "STAGE_X"))],
    )
    resolved, issues = resolve_tables(f)
    assert resolved[("DB_S", "STAGE_X")] == Ref("STAGE_X", "m_load")
    assert issues == []


def test_source_not_written_in_the_export_stays_a_source():
    f = folder(sources=[table("RAW_X", "A", owner="RAW", db="DB_R")])
    resolved, issues = resolve_tables(f)
    assert resolved[("DB_R", "RAW_X")] == Source("RAW", "RAW_X")
    assert issues == []


def test_two_source_definitions_matching_one_target_are_ambiguous():
    f = folder(
        sources=[table("X", "A", owner="O1", db="DB1"), table("X", "A", owner="O2", db="DB2")],
        targets=[table("X", "A")],
        mappings=[writer("m_load", "X")],
    )
    resolved, issues = resolve_tables(f)
    assert isinstance(resolved[("DB1", "X")], Unresolved)
    assert isinstance(resolved[("DB2", "X")], Unresolved)
    assert len(issues) == 1
    assert issues[0].severity == "error"
    assert "DB1" in issues[0].message and "DB2" in issues[0].message


def test_target_written_by_two_mappings_is_ambiguous():
    f = folder(
        sources=[table("X", "A", owner="O", db="DB")],
        targets=[table("X", "A")],
        mappings=[writer("m_one", "X"), writer("m_two", "X")],
    )
    resolved, issues = resolve_tables(f)
    assert isinstance(resolved[("DB", "X")], Unresolved)
    assert "m_one" in issues[0].message and "m_two" in issues[0].message


def test_sample_staging_tables_become_refs_and_raw_tables_sources():
    resolved, issues = resolve_tables(parse_file(SAMPLE))
    assert issues == []
    refs = {key: r for key, r in resolved.items() if isinstance(r, Ref)}
    assert sorted(r.target for r in refs.values()) == [
        "STG_CUSTOMERS", "STG_LOCATIONS", "STG_ORDERS", "STG_ORDER_ITEMS", "STG_PRODUCTS", "STG_SUPPLIES",
    ]
    assert {r.mapping for r in refs.values()} == {"m_FL_JS_STAGING_FULL"}
    sources = [r for r in resolved.values() if isinstance(r, Source)]
    assert len(sources) == 6
    assert {s.owner for s in sources} == {"RAW"}
