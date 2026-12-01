"""Tests for the command line: python -m converter <xml> --out <dir>."""

import subprocess
import sys
from pathlib import Path

from converter.cli import main

ROOT = Path(__file__).parent.parent
SAMPLE = ROOT / "FLOWLINE_DEMO_JAFFLESHOP.xml"
CONVERTED_STAGING = ["stg_customers", "stg_order_items", "stg_orders", "stg_products", "stg_supplies"]
GUARD = "{% if execute %}{{ exceptions.raise_compiler_error("


def test_converts_the_sample(tmp_path, capsys):
    out = tmp_path / "out"
    assert main([str(SAMPLE), "--out", str(out), "--allow-unsupported"]) == 0
    staging = out / "models" / "m_fl_js_staging_full"
    assert sorted(p.stem for p in staging.glob("*.sql")) == sorted(
        CONVERTED_STAGING + ["stg_locations"]
    )
    assert len(list((out / "models").rglob("*.sql"))) == 16
    for name in CONVERTED_STAGING:
        assert GUARD not in (staging / f"{name}.sql").read_text()
    assert GUARD in (staging / "stg_locations.sql").read_text()
    report = (out / "conversion_report.md").read_text()
    assert "| stg_customers | m_FL_JS_STAGING_FULL | STG_CUSTOMERS | converted |" in report
    assert "| stg_locations | m_FL_JS_STAGING_FULL | STG_LOCATIONS | FAILED |" in report
    assert "| stg_supplies | m_FL_JS_STAGING_FULL | STG_SUPPLIES | converted" in report
    printed = capsys.readouterr().out
    assert "16 models" in printed


def test_unsupported_models_make_the_exit_code_1_by_default(tmp_path, capsys):
    assert main([str(SAMPLE), "--out", str(tmp_path / "out")]) == 1
    assert "7 failed" in capsys.readouterr().out


def test_unsafe_output_directory_exits_with_2(tmp_path, capsys):
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "keep.txt").write_text("mine")
    assert main([str(SAMPLE), "--out", str(tmp_path / "out")]) == 2
    assert "not empty" in capsys.readouterr().err


def test_invalid_xml_exits_with_an_error(tmp_path, capsys):
    bad = tmp_path / "bad.xml"
    bad.write_text("<POWERMART><REPOSITORY></REPOSITORY></POWERMART>")
    assert main([str(bad), "--out", str(tmp_path / "out")]) == 2
    assert "expected exactly one folder" in capsys.readouterr().err


def test_runs_as_a_module(tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "converter", str(SAMPLE), "--out", str(tmp_path / "out")],
        cwd=ROOT, capture_output=True, text=True,
    )
    assert result.returncode == 1, result.stderr
    assert (tmp_path / "out" / "conversion_report.md").exists()


MINIMAL = ROOT / "tests" / "fixtures" / "minimal.xml"


def test_folder_level_errors_make_the_exit_code_1(tmp_path, monkeypatch):
    import converter.cli as cli
    from converter.report import Issue

    assert main([str(MINIMAL), "--out", str(tmp_path / "a")]) == 0  # converts fully, no issues
    real = cli.convert_folder

    def with_folder_error(folder):
        models, issues = real(folder)
        return models, [*issues, Issue("error", "source DB.X", "ambiguous reference")]

    monkeypatch.setattr(cli, "convert_folder", with_folder_error)
    assert main([str(MINIMAL), "--out", str(tmp_path / "b")]) == 1
    assert main([str(MINIMAL), "--out", str(tmp_path / "c"), "--allow-unsupported"]) == 0
