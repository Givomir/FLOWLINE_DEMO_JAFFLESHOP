"""Tests for converter.emitter: the dbt project on disk and the conversion report."""

import pytest

from converter.emitter import OutputError, project_name, write_project
from converter.transforms import convert_folder
from tests.test_transforms import DIRECT, TGT, build, with_exp


def write(tmp_path, f, out="out"):
    models, issues = convert_folder(f)
    out_dir = tmp_path / out
    write_project(f, models, issues, out_dir, "sample.xml")
    return out_dir


def test_project_files(tmp_path):
    out = write(tmp_path, build(connectors=DIRECT))
    project = (out / "dbt_project.yml").read_text()
    assert "name: f\n" in project
    assert "profile: f\n" in project
    assert "+materialized: table" in project
    sources = (out / "models" / "sources.yml").read_text()
    assert "  - name: own\n    schema: own\n    tables:\n      - name: src_t\n" in sources
    sql = (out / "models" / "m" / "tgt_t.sql").read_text()
    assert sql.startswith("-- Generated from mapping m, target TGT_T")


def test_not_null_tests_go_to_schema_yml(tmp_path):
    out = write(tmp_path, with_exp(id_default="ERROR('x')"))
    schema = (out / "models" / "m" / "schema.yml").read_text()
    assert (
        "  - name: tgt_t\n"
        "    columns:\n"
        "      - name: key\n"
        "        data_tests:\n"
        "          - not_null\n"
    ) in schema


def test_no_schema_yml_without_tests(tmp_path):
    out = write(tmp_path, build(connectors=DIRECT))
    assert not (out / "models" / "m" / "schema.yml").exists()


def test_report_lists_every_model_with_its_status_and_issues(tmp_path):
    out = write(tmp_path, with_exp(id_default="ERROR('x')", amt_default="0"))
    report = (out / "conversion_report.md").read_text()
    assert "Source: sample.xml, folder F." in report
    assert "| tgt_t | m | TGT_T | FAILED | 1 | 1 |" in report
    assert "- ERROR `EXP_X.AMT_IN`:" in report
    assert "- WARNING `EXP_X.ID`:" in report


def test_rerun_replaces_old_models(tmp_path):
    out = write(tmp_path, build(connectors=DIRECT))
    stale = out / "models" / "m" / "old_model.sql"
    stale.write_text("select 1")
    write(tmp_path, build(connectors=DIRECT))
    assert not stale.exists()
    assert (out / "models" / "m" / "tgt_t.sql").exists()


def test_refuses_a_non_empty_directory_it_did_not_create(tmp_path):
    foreign = tmp_path / "out"
    foreign.mkdir()
    (foreign / "keep.txt").write_text("mine")
    with pytest.raises(OutputError, match="not empty"):
        write(tmp_path, build(connectors=DIRECT))
    assert (foreign / "keep.txt").exists()


@pytest.mark.parametrize(
    "folder_name, expected",
    [("FLOWLINE_DEMO_JAFFLESHOP", "flowline_demo_jaffleshop"), ("My Folder-1", "my_folder_1"), ("1st", "p_1st")],
)
def test_project_name(folder_name, expected):
    assert project_name(folder_name) == expected



def test_singular_tests_are_written_and_replaced_on_rerun(tmp_path):
    from tests.test_aggregator import agg_folder

    out = write(tmp_path, agg_folder())
    names = sorted(p.name for p in (out / "tests").glob("*.sql"))
    assert names == [
        "tgt_agg__agg_x__const__single_value_per_group.sql",
        "tgt_agg__agg_x__grp__group_key_not_null.sql",
        "tgt_agg__agg_x__varying__single_value_per_group.sql",
    ]
    assert 'test-paths: ["tests"]' in (out / "dbt_project.yml").read_text()
    (out / "tests" / "stale.sql").write_text("select 1")
    write(tmp_path, agg_folder())
    assert not (out / "tests" / "stale.sql").exists()


def test_sources_yml_skips_sources_without_owner(tmp_path):
    from tests.builders import table

    ownerless = table("SRC_T", ("ID", "varchar2", 10, 0), ("AMT", "number(p,s)", 12, 2),
                      ("NAME", "varchar2", 20, 0), owner=None, db="DB")
    out = write(tmp_path, build(connectors=DIRECT, sources=(ownerless,)))
    sources = (out / "models" / "sources.yml").read_text()
    assert "src_t" not in sources and "default" not in sources


def renamed_mapping(f, name):
    from tests.builders import folder, mapping

    m = f.mappings["m"]
    return folder(f.sources.values(), f.targets.values(),
                  [mapping(name, m.transformations.values(), m.instances.values(), m.connectors)])


@pytest.mark.parametrize("name", ["../escape", "a/b", r"a\b", "C:evil", "m..x"])
def test_unsafe_mapping_names_are_rejected_before_writing(tmp_path, name):
    f = renamed_mapping(build(connectors=DIRECT), name)
    with pytest.raises(OutputError, match="unsafe output names"):
        write(tmp_path, f)
    assert not (tmp_path / "out").exists()
    assert not (tmp_path / "escape").exists()


def test_unsafe_target_name_is_rejected(tmp_path):
    from tests.builders import connect, table

    evil = table("A/B", ("KEY", "varchar2", 10, 0))
    f = build(connectors=[connect("SQ_SRC.ID", "A/B.KEY")], targets=(evil,))
    with pytest.raises(OutputError, match="unsafe output names"):
        write(tmp_path, f)


def test_names_that_collide_after_lower_casing_are_rejected(tmp_path):
    from tests.builders import table

    twin = table("Tgt_T", ("KEY", "varchar2", 10, 0))
    f = build(connectors=DIRECT, targets=(TGT, twin))
    with pytest.raises(OutputError, match="collide"):
        write(tmp_path, f)
