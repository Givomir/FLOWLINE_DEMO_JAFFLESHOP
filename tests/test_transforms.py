"""Tests for converter.transforms: one dbt model per target, one CTE per instance."""

from converter.transforms import convert_folder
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

SRC = table("SRC_T", ("ID", "varchar2", 10, 0), ("AMT", "number(p,s)", 12, 2), ("NAME", "varchar2", 20, 0),
            owner="OWN", db="DB")
TGT = table("TGT_T", ("KEY", "varchar2", 10, 0), ("AMOUNT", "number(p,s)", 12, 2))
TGT2 = table("TGT_2", ("KEY", "varchar2", 10, 0))
GUARD = '{% if execute %}{{ exceptions.raise_compiler_error("converter: '


def sq(name="SQ_SRC", **attributes):
    return transformation(
        name, "Source Qualifier",
        port("ID"), port("AMT", datatype="decimal", precision=12, scale=2), port("NAME", precision=20),
        **attributes,
    )


def build(transformations=(), instances=(), connectors=(), sq_attributes=None, targets=(TGT,), sources=(SRC,)):
    """SRC -> SQ_SRC -> ... -> TGT_T, plus whatever the test adds."""
    target_instances = [target_instance(t.name, t.name) for t in targets]
    return folder(
        list(sources),
        list(targets),
        [mapping(
            "m",
            [sq(**(sq_attributes or {})), *transformations],
            [source_instance("SRC", "SRC_T"), instance("SQ_SRC", type_="Source Qualifier", sources=["SRC"]),
             *instances, *target_instances],
            [connect("SRC.ID", "SQ_SRC.ID"), connect("SRC.AMT", "SQ_SRC.AMT"), connect("SRC.NAME", "SQ_SRC.NAME"),
             *connectors],
        )],
    )


def model(f, name="tgt_t"):
    models, _ = convert_folder(f)
    return next(m for m in models if m.name == name)


def messages(m, severity):
    return [f"{i.location}: {i.message}" for i in m.issues if i.severity == severity]


DIRECT = [connect("SQ_SRC.ID", "TGT_T.KEY"), connect("SQ_SRC.AMT", "TGT_T.AMOUNT")]


# --- Source Qualifier and the final select ----------------------------------------


def test_source_qualifier_to_target_with_renames():
    m = model(build(connectors=DIRECT))
    assert m.sql == (
        "-- Generated from mapping m, target TGT_T (instance TGT_T). Do not edit by hand.\n"
        "\n"
        "with\n"
        "\n"
        "sq_src as (\n"
        "    select\n"
        "        cast(id as varchar) as id,\n"
        "        cast(amt as decimal(12,2)) as amt\n"
        "    from {{ source('own', 'src_t') }}\n"
        ")\n"
        "\n"
        "select\n"
        "    cast(sq_src.id as varchar) as key,\n"
        "    cast(sq_src.amt as decimal(12,2)) as amount\n"
        "from sq_src\n"
    )
    assert m.issues == []
    assert not m.failed


def test_each_instance_of_one_source_gets_its_own_cte():
    f = build(
        transformations=[transformation("SQ_SRC1", "Source Qualifier", port("ID"))],
        instances=[source_instance("SRC1", "SRC_T"), instance("SQ_SRC1", type_="Source Qualifier", sources=["SRC1"])],
        connectors=[*DIRECT, connect("SRC1.ID", "SQ_SRC1.ID"), connect("SQ_SRC1.ID", "TGT_2.KEY")],
        targets=(TGT, TGT2),
    )
    m2 = model(f, "tgt_2")
    assert "sq_src1 as (" in m2.sql
    assert "from {{ source('own', 'src_t') }}" in m2.sql
    assert "sq_src as (" not in m2.sql


def test_select_distinct_keeps_every_connected_port_of_the_source_qualifier():
    f = build(
        connectors=[*DIRECT, connect("SQ_SRC.NAME", "TGT_2.KEY")],
        sq_attributes={"Select Distinct": "YES"},
        targets=(TGT, TGT2),
    )
    sql = model(f).sql
    assert "    select distinct\n" in sql
    assert "cast(name as varchar) as name" in sql  # not needed by TGT_T, but part of the distinct


def test_sql_override_fails_loudly():
    m = model(build(connectors=DIRECT, sq_attributes={"Sql Query": "SELECT 1 FROM DUAL"}))
    assert m.failed
    assert any("Sql Query" in e for e in messages(m, "error"))
    assert GUARD in m.sql


def test_unconnected_target_column_is_null_with_a_warning():
    m = model(build(connectors=[connect("SQ_SRC.ID", "TGT_T.KEY")]))
    assert "    cast(null as decimal(12,2)) as amount\n" in m.sql
    assert any(w.startswith("TGT_T.AMOUNT") for w in messages(m, "warning"))


def test_lossy_target_cast_is_a_warning():
    narrow = table("TGT_T", ("KEY", "varchar2", 10, 0), ("AMOUNT", "number", 15, 0))
    m = model(build(connectors=DIRECT, targets=(narrow,)))
    assert "cast(sq_src.amt as decimal(15,0)) as amount" in m.sql
    assert any("rounds" in w for w in messages(m, "warning"))
    assert not m.failed


def test_reserved_word_columns_are_quoted():
    reserved = table("TGT_T", ("ORDER", "varchar2", 10, 0))
    m = model(build(connectors=[connect("SQ_SRC.ID", "TGT_T.ORDER")], targets=(reserved,)))
    assert 'cast(sq_src.id as varchar) as "order"' in m.sql


# --- Expression ------------------------------------------------------------------


def exp(*extra_ports, amount="AMT_IN * 2", id_default=None, amt_default=None):
    return transformation(
        "EXP_X", "Expression",
        port("ID", default=id_default),
        port("AMT_IN", "INPUT", "decimal", precision=12, scale=2, default=amt_default),
        port("AMOUNT", "OUTPUT", "decimal", expression=amount, precision=12, scale=2),
        *extra_ports,
    )


EXP_IN = [connect("SQ_SRC.ID", "EXP_X.ID"), connect("SQ_SRC.AMT", "EXP_X.AMT_IN")]


def with_exp(*ports, out=("ID", "AMOUNT"), **kwargs):
    return build(
        [exp(*ports, **kwargs)],
        [instance("EXP_X")],
        [*EXP_IN, connect(f"EXP_X.{out[0]}", "TGT_T.KEY"), connect(f"EXP_X.{out[1]}", "TGT_T.AMOUNT")],
    )


def test_expression_passes_through_and_computes_only_needed_ports():
    m = model(with_exp(port("SHOUT", "OUTPUT", expression="UPPER(ID)")))
    assert (
        "exp_x as (\n"
        "    select\n"
        "        sq_src.id as id,\n"
        "        sq_src.amt * 2 as amount\n"
        "    from sq_src\n"
        ")\n"
    ) in m.sql
    assert "shout" not in m.sql
    assert "name" not in m.sql  # SQ keeps only what is needed
    assert m.issues == []


def test_unsupported_port_not_on_the_path_is_a_warning():
    m = model(with_exp(port("TOTAL", "OUTPUT", "decimal", expression="SUM(AMT_IN)")))
    assert not m.failed
    assert any("EXP_X.TOTAL" in w and "Aggregator" in w for w in messages(m, "warning"))


def test_unsupported_port_on_the_path_fails_the_model():
    m = model(with_exp(port("TOTAL", "OUTPUT", "decimal", expression="SUM(AMT_IN)"), out=("ID", "TOTAL")))
    assert m.failed
    assert any("TOTAL" in e and "Aggregator" in e for e in messages(m, "error"))
    assert GUARD in m.sql
    assert "-- depends_on: {{ source('own', 'src_t') }}" in m.sql


def test_variable_port_on_the_path_is_unsupported():
    m = model(with_exp(port("V_X", "LOCAL VARIABLE", "decimal", expression="AMT_IN + 1"), amount="V_X"))
    assert m.failed
    assert any("variable" in e for e in messages(m, "error"))


def test_unused_variable_port_is_a_warning():
    m = model(with_exp(port("V_X", "LOCAL VARIABLE", "decimal", expression="V_X + 1")))
    assert not m.failed
    assert any("EXP_X.V_X" in w for w in messages(m, "warning"))


def test_error_default_on_an_input_port_warns_and_tests_not_null():
    m = model(with_exp(id_default="ERROR('Transformation Error')"))
    assert not m.failed
    assert any("EXP_X.ID" in w and "not_null" in w for w in messages(m, "warning"))
    assert m.not_null == ["key"]


def test_literal_default_on_an_input_port_is_unsupported():
    m = model(with_exp(amt_default="0"))
    assert m.failed
    assert any("AMT_IN" in e and "default" in e for e in messages(m, "error"))


def test_columns_from_two_instances_are_unsupported():
    f = build([exp()], [instance("EXP_X")], [*EXP_IN, connect("SQ_SRC.ID", "TGT_T.KEY"),
                                             connect("EXP_X.AMOUNT", "TGT_T.AMOUNT")])
    m = model(f)
    assert m.failed
    assert any("several instances" in e for e in messages(m, "error"))


# --- Filter and Sorter -----------------------------------------------------------


def passive(name, type_, **attributes):
    t = transformation(
        name, type_,
        port("ID"), port("AMT", datatype="decimal", precision=12, scale=2), port("NAME", precision=20),
        **attributes,
    )
    connectors = [connect(f"SQ_SRC.{p}", f"{name}.{p}") for p in ("ID", "AMT", "NAME")]
    connectors += [connect(f"{name}.ID", "TGT_T.KEY"), connect(f"{name}.AMT", "TGT_T.AMOUNT")]
    return build([t], [instance(name, type_=type_)], connectors)


def test_filter_condition_pulls_its_columns_from_upstream():
    sql = model(passive("FIL_X", "Filter", **{"Filter Condition": "NOT ISNULL(NAME)"})).sql
    assert (
        "fil_x as (\n"
        "    select\n"
        "        sq_src.id as id,\n"
        "        sq_src.amt as amt\n"
        "    from sq_src\n"
        "    where not (sq_src.name is null)\n"
        ")\n"
    ) in sql
    assert "cast(name as varchar) as name" in sql


def test_sorter_without_distinct_is_a_pass_through():
    sql = model(passive("SRT_X", "Sorter", Distinct="NO")).sql
    assert "srt_x as (\n    select\n        sq_src.id as id,\n        sq_src.amt as amt\n    from sq_src\n)\n" in sql


def test_sorter_with_distinct_selects_distinct_over_all_its_ports():
    sql = model(passive("SRT_X", "Sorter", Distinct="YES")).sql
    assert "srt_x as (\n    select distinct\n" in sql
    assert "sq_src.name as name" in sql


# --- unsupported transformations: column-level failure scope ---------------------


def router_folder(on_path: bool):
    rtr = transformation("RTR_X", "Router", port("ID"))
    out = "TGT_T.KEY" if on_path else "TGT_2.KEY"
    connectors = [connect("SQ_SRC.ID", "RTR_X.ID"), connect("RTR_X.ID", out)]
    if not on_path:
        connectors += DIRECT
    return build([rtr], [instance("RTR_X", type_="Router")], connectors, targets=(TGT, TGT2))


def test_unsupported_transformation_on_the_path_fails_the_model():
    m = model(router_folder(on_path=True))
    assert m.failed
    assert any("Router" in e and "Tier 3" in e for e in messages(m, "error"))


def test_unsupported_transformation_off_the_path_does_not_matter():
    assert not model(router_folder(on_path=False)).failed
    assert model(router_folder(on_path=False), "tgt_2").failed


# --- references ------------------------------------------------------------------


def test_table_written_by_another_mapping_is_read_with_ref():
    stage_src = table("STAGE", ("ID", "varchar2", 10, 0), owner="ST", db="DB_S")
    reader = mapping(
        "m_read",
        [transformation("SQ_STAGE", "Source Qualifier", port("ID"))],
        [source_instance("STAGE", "STAGE", "DB_S"), instance("SQ_STAGE", type_="Source Qualifier", sources=["STAGE"]),
         target_instance("TGT_2", "TGT_2")],
        [connect("STAGE.ID", "SQ_STAGE.ID"), connect("SQ_STAGE.ID", "TGT_2.KEY")],
    )
    writer = mapping("m_write", instances=[target_instance("STAGE", "STAGE")])
    stage_tgt = table("STAGE", ("ID", "varchar2", 10, 0))
    f = folder([stage_src], [TGT2, stage_tgt], [reader, writer])
    m = model(f, "tgt_2")
    assert "from {{ ref('stage') }}" in m.sql
    assert m.mapping == "m_read"


def test_ambiguous_reference_fails_the_model():
    other = table("SRC_T", ("ID", "varchar2", 10, 0), owner="OTHER", db="DB2")
    written = table("SRC_T", ("ID", "varchar2", 10, 0))
    f = build(connectors=DIRECT, targets=(TGT, written), sources=(SRC, other))
    m = model(f)
    assert m.failed
    assert any("several source definitions" in e for e in messages(m, "error"))


# --- every unsupported construct on the path is reported -------------------------


def test_every_unsupported_instance_on_the_path_is_reported():
    rtr = transformation("RTR_X", "Router", port("ID"))
    uni = transformation("UN_X", "Custom Transformation", port("ID"), **{"Module Identifier": "pmuniontrans"})
    f = build(
        [rtr, uni],
        [instance("RTR_X", type_="Router"), instance("UN_X", type_="Custom Transformation")],
        [connect("SQ_SRC.ID", "RTR_X.ID"), connect("RTR_X.ID", "UN_X.ID"), connect("UN_X.ID", "TGT_T.KEY")],
    )
    errors = messages(model(f), "error")
    assert any(e.startswith("UN_X:") and "pmuniontrans" in e for e in errors)
    assert any(e.startswith("RTR_X:") and "Router" in e for e in errors)


def test_failing_expression_ports_and_what_feeds_them_are_all_reported():
    rtr = transformation("RTR_X", "Router", port("ID"), port("AMT", datatype="decimal"))
    e = transformation(
        "EXP_X", "Expression",
        port("ID"),
        port("AMT_IN", "INPUT", "decimal"),
        port("V_A", "LOCAL VARIABLE", "decimal", expression="AMT_IN"),
        port("TOTAL", "OUTPUT", "decimal", expression="SUM(AMT_IN)"),
        port("VAR_OUT", "OUTPUT", "decimal", expression="V_A"),
    )
    f = build(
        [rtr, e],
        [instance("RTR_X", type_="Router"), instance("EXP_X")],
        [connect("SQ_SRC.ID", "RTR_X.ID"), connect("SQ_SRC.AMT", "RTR_X.AMT"),
         connect("RTR_X.ID", "EXP_X.ID"), connect("RTR_X.AMT", "EXP_X.AMT_IN"),
         connect("EXP_X.TOTAL", "TGT_T.KEY"), connect("EXP_X.VAR_OUT", "TGT_T.AMOUNT")],
    )
    errors = messages(model(f), "error")
    assert any(x.startswith("EXP_X.TOTAL:") for x in errors)
    assert any(x.startswith("EXP_X.VAR_OUT:") for x in errors)
    assert any(x.startswith("RTR_X:") for x in errors)
    assert len(errors) == 3


def test_sample_stg_locations_reports_union_and_router():
    from pathlib import Path

    from converter.parser import parse_file

    models, _ = convert_folder(parse_file(Path(__file__).parent.parent / "FLOWLINE_DEMO_JAFFLESHOP.xml"))
    m = next(x for x in models if x.name == "stg_locations")
    locations = {i.location for i in m.issues if i.severity == "error"}
    assert {"UN_REGIONS", "RTR_REGION"} <= locations


def test_source_without_owner_fails_the_models_that_read_it():
    ownerless = table("SRC_T", ("ID", "varchar2", 10, 0), ("AMT", "number(p,s)", 12, 2),
                      ("NAME", "varchar2", 20, 0), owner=None, db="DB")
    m = model(build(connectors=DIRECT, sources=(ownerless,)))
    assert m.failed
    assert any("OWNERNAME" in e for e in messages(m, "error"))
    assert "source(''" not in m.sql
