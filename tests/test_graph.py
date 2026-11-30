"""Tests for converter.graph: instance DAG and field-level lineage of one mapping."""

from pathlib import Path

import pytest

from converter.graph import Graph, GraphError
from converter.parser import parse_file
from tests.builders import (
    connect,
    folder,
    instance,
    mapping,
    port,
    source_instance,
    table,
    target_instance,
    transformation,
)

SAMPLE = Path(__file__).parent.parent / "FLOWLINE_DEMO_JAFFLESHOP.xml"

SRC = table("T_SRC", "ID", "AMT", db="DB")
TGT_A = table("T_A", "KEY_A", "AMT_A", "UNUSED")
TGT_B = table("T_B", "KEY_B")


def two_branch_folder(extra_connectors=()):
    """SRC -> SQ -> EXP -> T_A, and SQ -> T_B (fan-out of SQ.ID)."""
    sq = transformation("SQ", "Source Qualifier", port("ID"), port("AMT"), port("LOOP"))
    exp = transformation(
        "EXP", "Expression", port("ID"), port("AMT_IN", "INPUT"), port("AMT_OUT", "OUTPUT", expression="AMT_IN")
    )
    m = mapping(
        "m",
        [sq, exp],
        # Instances deliberately listed out of dependency order.
        [
            target_instance("T_A", "T_A"),
            instance("EXP"),
            target_instance("T_B", "T_B"),
            instance("SQ", type_="Source Qualifier"),
            source_instance("SRC", "T_SRC"),
        ],
        [
            connect("SRC.ID", "SQ.ID"),
            connect("SRC.AMT", "SQ.AMT"),
            connect("SQ.ID", "EXP.ID"),
            connect("SQ.AMT", "EXP.AMT_IN"),
            connect("EXP.ID", "T_A.KEY_A"),
            connect("EXP.AMT_OUT", "T_A.AMT_A"),
            connect("SQ.ID", "T_B.KEY_B"),
            *extra_connectors,
        ],
    )
    return folder([SRC], [TGT_A, TGT_B], [m]), m


def test_order_is_topological_and_stable():
    f, m = two_branch_folder()
    order = Graph(f, m).order()
    assert order == ["SRC", "SQ", "EXP", "T_A", "T_B"]


def test_incoming_resolves_a_rename():
    f, m = two_branch_folder()
    c = Graph(f, m).incoming("EXP", "AMT_IN")
    assert (c.from_instance, c.from_field) == ("SQ", "AMT")


def test_incoming_is_none_for_unconnected_field():
    f, m = two_branch_folder()
    assert Graph(f, m).incoming("T_A", "UNUSED") is None


def test_outgoing_lists_fan_out():
    f, m = two_branch_folder()
    assert [(c.to_instance, c.to_field) for c in Graph(f, m).outgoing("SQ", "ID")] == [
        ("EXP", "ID"),
        ("T_B", "KEY_B"),
    ]


def test_upstream_of_a_target_excludes_other_branches():
    f, m = two_branch_folder()
    g = Graph(f, m)
    assert g.upstream("T_B") == ["SRC", "SQ", "T_B"]
    assert g.upstream("T_A") == ["SRC", "SQ", "EXP", "T_A"]


def test_connected_and_unconnected_fields_in_definition_order():
    f, m = two_branch_folder()
    g = Graph(f, m)
    assert g.connected_fields("T_A") == ["KEY_A", "AMT_A"]
    assert g.unconnected_fields("T_A") == ["UNUSED"]


def test_two_connectors_into_one_field_raise():
    f, m = two_branch_folder([connect("SRC.AMT", "T_B.KEY_B")])
    with pytest.raises(GraphError, match="T_B.KEY_B"):
        Graph(f, m)


def test_cycle_raises():
    f, m = two_branch_folder([connect("EXP.AMT_OUT", "SQ.LOOP")])
    with pytest.raises(GraphError, match="cycle"):
        Graph(f, m)


def test_sample_mappings_are_acyclic_and_resolve():
    sample = parse_file(SAMPLE)
    graphs = {name: Graph(sample, m) for name, m in sample.mappings.items()}
    staging = graphs["m_FL_JS_STAGING_FULL"]
    assert staging.upstream("STG_CUSTOMERS") == ["RAW_CUSTOMERS", "SQ_RAW_CUSTOMERS", "STG_CUSTOMERS"]
    c = staging.incoming("STG_CUSTOMERS", "CUSTOMER_ID")
    assert (c.from_instance, c.from_field) == ("SQ_RAW_CUSTOMERS", "ID")
