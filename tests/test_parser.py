"""Tests for converter.parser: PowerCenter XML to plain objects, no semantics."""

from pathlib import Path

import pytest

from converter.model import Connector, Field, TableDef, Transformation
from converter.parser import ParseError, parse_file

FIXTURES = Path(__file__).parent / "fixtures"
MINIMAL = FIXTURES / "minimal.xml"
SAMPLE = Path(__file__).parent.parent / "FLOWLINE_DEMO_JAFFLESHOP.xml"


@pytest.fixture(scope="module")
def folder():
    return parse_file(MINIMAL)


def write_variant(tmp_path: Path, old: str, new: str) -> Path:
    """Write a copy of the minimal fixture with one text replacement."""
    text = MINIMAL.read_text(encoding="cp1252")
    assert old in text, f"fixture does not contain {old!r}"
    path = tmp_path / "variant.xml"
    path.write_bytes(text.replace(old, new, 1).encode("cp1252"))
    return path


# --- definitions -----------------------------------------------------------------


def test_sources_are_keyed_by_database_and_name(folder):
    a = folder.sources[("DB_A", "SRC_T")]
    b = folder.sources[("DB_B", "SRC_T")]
    assert (a.owner, b.owner) == ("OWN_A", "OWN_B")
    assert [f.name for f in b.fields] == ["OTHER"]


def test_source_fields_keep_order_and_types(folder):
    fields = folder.sources[("DB_A", "SRC_T")].fields
    assert fields == (
        Field("K", "varchar2", 10, 0),
        Field("AMT", "number(p,s)", 12, 2),
        Field("TS", "timestamp", 19, 6),
    )


def test_targets(folder):
    target = folder.targets["TGT_T"]
    assert target.owner is None
    assert [f.name for f in target.fields] == ["KEY_OUT", "AMT_OUT"]


# --- instances and their definitions ---------------------------------------------


def test_two_instances_of_one_source_resolve_to_the_same_definition(folder):
    m = folder.mappings["m_ONE"]
    first = folder.definition(m, "SRC_T")
    second = folder.definition(m, "SRC_T1")
    assert isinstance(first, TableDef)
    assert first is second
    assert m.instances["SRC_T1"].transformation_name == "SRC_T"


def test_source_instance_resolves_through_its_database(folder):
    m = folder.mappings["m_TWO"]
    assert folder.definition(m, "SRC_B") is folder.sources[("DB_B", "SRC_T")]


def test_target_and_transformation_instances_resolve(folder):
    m = folder.mappings["m_ONE"]
    assert folder.definition(m, "TGT_T") is folder.targets["TGT_T"]
    sq = folder.definition(m, "SQ_T")
    assert isinstance(sq, Transformation)
    assert sq.type == "Source Qualifier"


def test_transformations_are_scoped_to_their_mapping(folder):
    one = folder.definition(folder.mappings["m_ONE"], "SQ_T")
    two = folder.definition(folder.mappings["m_TWO"], "SQ_T")
    assert [p.name for p in one.ports] == ["K", "AMT"]
    assert [p.name for p in two.ports] == ["OTHER"]


def test_associated_source_instances(folder):
    assert folder.mappings["m_ONE"].instances["SQ_T"].associated_sources == ("SRC_T",)
    assert folder.mappings["m_TWO"].instances["SQ_T"].associated_sources == ("SRC_B",)


# --- ports, attributes, connectors -----------------------------------------------


def test_ports_keep_document_order_and_attributes(folder):
    exp = folder.mappings["m_ONE"].transformations["EXP_T"]
    assert [(p.name, p.port_type) for p in exp.ports] == [
        ("K", "INPUT/OUTPUT"),
        ("AMT_IN", "INPUT"),
        ("AMT_X", "OUTPUT"),
    ]
    amt_x = exp.ports[2]
    assert (amt_x.datatype, amt_x.precision, amt_x.scale) == ("decimal", 12, 2)
    assert amt_x.default_value == "NULL"
    assert exp.ports[0].default_value == "ERROR('Transformation Error')"


def test_empty_expression_and_default_become_none(folder):
    sq = folder.mappings["m_ONE"].transformations["SQ_T"]
    assert sq.ports[0].expression is None
    assert sq.ports[0].default_value is None


def test_expression_text_is_kept_verbatim_including_crlf(folder):
    exp = folder.mappings["m_ONE"].transformations["EXP_T"]
    assert exp.ports[2].expression == "IIF(AMT_IN > 0,\r\nAMT_IN, 0)"


def test_table_attributes_of_transformations_and_instances(folder):
    m = folder.mappings["m_ONE"]
    assert m.transformations["SQ_T"].attributes["Select Distinct"] == "NO"
    assert m.transformations["SQ_T"].attributes["Sql Query"] == ""
    assert m.instances["TGT_T"].attributes["Pre SQL"] == "TRUNCATE TABLE X.TGT_T"


def test_connectors_keep_renames_and_order(folder):
    connectors = folder.mappings["m_ONE"].connectors
    assert len(connectors) == 6
    assert connectors[3] == Connector("SQ_T", "AMT", "EXP_T", "AMT_IN")
    assert connectors[4] == Connector("EXP_T", "K", "TGT_T", "KEY_OUT")


# --- encoding --------------------------------------------------------------------


def test_windows_1252_is_decoded(tmp_path):
    # 0xE9 is 'é' in Windows-1252 and invalid on its own in UTF-8.
    path = write_variant(tmp_path, "IIF(AMT_IN &gt; 0,", "IIF(AMT_IN &gt; 0 AND K = 'café',")
    assert b"caf\xe9" in path.read_bytes()
    exp = parse_file(path).mappings["m_ONE"].transformations["EXP_T"]
    assert "K = 'café'" in exp.ports[2].expression


# --- malformed input fails loudly ------------------------------------------------


def test_instance_without_definition_raises(tmp_path):
    path = write_variant(
        tmp_path,
        'INSTANCE NAME ="EXP_T" REUSABLE ="NO" TRANSFORMATION_NAME ="EXP_T"',
        'INSTANCE NAME ="EXP_T" REUSABLE ="NO" TRANSFORMATION_NAME ="EXP_MISSING"',
    )
    with pytest.raises(ParseError, match="EXP_MISSING"):
        parse_file(path)


def test_source_instance_with_unknown_database_raises(tmp_path):
    path = write_variant(tmp_path, 'NAME ="SRC_B" DBDNAME ="DB_B"', 'NAME ="SRC_B" DBDNAME ="DB_X"')
    with pytest.raises(ParseError, match="DB_X"):
        parse_file(path)


def test_connector_to_unknown_instance_raises(tmp_path):
    path = write_variant(tmp_path, 'TOINSTANCE ="TGT_T" TOFIELD ="KEY_OUT"', 'TOINSTANCE ="NOPE" TOFIELD ="KEY_OUT"')
    with pytest.raises(ParseError, match="NOPE"):
        parse_file(path)


def test_connector_to_unknown_field_raises(tmp_path):
    path = write_variant(tmp_path, 'TOFIELD ="KEY_OUT"', 'TOFIELD ="NO_SUCH_FIELD"')
    with pytest.raises(ParseError, match="NO_SUCH_FIELD"):
        parse_file(path)


def test_duplicate_table_attribute_raises(tmp_path):
    path = write_variant(
        tmp_path,
        '<TABLEATTRIBUTE NAME ="Select Distinct" VALUE ="NO"/>',
        '<TABLEATTRIBUTE NAME ="Select Distinct" VALUE ="NO"/><TABLEATTRIBUTE NAME ="Select Distinct" VALUE ="YES"/>',
    )
    with pytest.raises(ParseError, match="Select Distinct"):
        parse_file(path)


def test_more_than_one_folder_raises(tmp_path):
    path = write_variant(tmp_path, "</FOLDER>", '</FOLDER><FOLDER NAME="F_OTHER"></FOLDER>')
    with pytest.raises(ParseError, match="folder"):
        parse_file(path)


# --- the sample export -----------------------------------------------------------


def test_sample_export_parses_completely():
    folder = parse_file(SAMPLE)
    assert len(folder.sources) == 12
    assert len(folder.targets) == 16
    assert sorted(folder.mappings) == [
        "m_FL_JS_MARTS_CORE",
        "m_FL_JS_MARTS_ENRICHED",
        "m_FL_JS_STAGING_FULL",
    ]
    assert sum(len(m.instances) for m in folder.mappings.values()) == 142
    assert sum(len(m.connectors) for m in folder.mappings.values()) == 1066
    assert sum(len(m.transformations) for m in folder.mappings.values()) == 98


def test_expression_type_marks_group_by_ports():
    agg = parse_file(SAMPLE).mappings["m_FL_JS_MARTS_CORE"].transformations["AGG_ORDERS_BY_CUSTOMER"]
    types = {p.name: p.expression_type for p in agg.ports}
    assert types["CUSTOMER_ID"] == "GROUPBY"
    assert types["LIFETIME_ORDERS"] == "GENERAL"
    assert types["ORDER_ID"] is None  # input ports carry no EXPRESSIONTYPE
