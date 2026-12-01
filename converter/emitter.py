"""Write the dbt project and conversion_report.md to disk."""

from __future__ import annotations

import re
import shutil
from collections import defaultdict
from pathlib import Path

from converter.model import Folder
from converter.references import Source, resolve_tables
from converter.report import Issue
from converter.transforms import Model

MARKER = ".pwc-to-dbt-output"


class OutputError(Exception):
    """The output directory cannot be written safely."""


def project_name(folder_name: str) -> str:
    """A valid dbt project name derived from the folder name."""
    name = re.sub(r"[^a-z0-9_]+", "_", folder_name.lower()).strip("_")
    return name if re.match(r"[a-z_]", name) else f"p_{name}"


def write_project(folder: Folder, models: list[Model], issues: list[Issue], out_dir: Path, source_name: str) -> None:
    out_dir = Path(out_dir)
    _check_output_names(models)  # before anything is deleted or written
    _prepare(out_dir)
    name = project_name(folder.name)
    (out_dir / "dbt_project.yml").write_text(
        f"name: {name}\n"
        'version: "1.0.0"\n'
        "config-version: 2\n"
        f"profile: {name}\n"
        'model-paths: ["models"]\n'
        'test-paths: ["tests"]\n'
        "\n"
        "models:\n"
        f"  {name}:\n"
        "    +materialized: table\n",
        encoding="utf-8",
    )
    models_dir = out_dir / "models"
    models_dir.mkdir()
    (models_dir / "sources.yml").write_text(_sources_yml(folder), encoding="utf-8")
    by_mapping: dict[str, list[Model]] = defaultdict(list)
    for m in models:
        by_mapping[m.mapping].append(m)
    for mapping, group in by_mapping.items():
        directory = models_dir / mapping.lower()
        directory.mkdir()
        for m in group:
            (directory / f"{m.name}.sql").write_text(m.sql, encoding="utf-8")
        tested = [m for m in group if m.not_null]
        if tested:
            (directory / "schema.yml").write_text(_schema_yml(tested), encoding="utf-8")
    tests_dir = out_dir / "tests"
    tests_dir.mkdir()
    for m in models:  # singular tests return failing rows; failed models have none
        for test_name, sql in m.singular_tests:
            (tests_dir / f"{test_name}.sql").write_text(sql, encoding="utf-8")
    (out_dir / "conversion_report.md").write_text(_report(folder, models, issues, source_name), encoding="utf-8")


def _check_output_names(models: list[Model]) -> None:
    """Mapping, model and test names become paths: refuse separators, '..', ':' and collisions.

    Collisions are checked after lower-casing, as on a case-insensitive file system.
    """
    problems = []
    for m in models:
        for part in (m.mapping, m.name, *(name for name, _ in m.singular_tests)):
            if any(s in part for s in ("/", "\\", ":")) or ".." in part:
                problems.append(f"{part!r} (mapping {m.mapping}, target {m.target})")
    seen: dict[str, str] = {}
    mappings: dict[str, str] = {}
    for m in models:
        owner = mappings.setdefault(m.mapping.lower(), m.mapping)
        if owner != m.mapping:
            problems.append(f"mappings {owner} and {m.mapping} collide after lower-casing")
        files = [f"models/{m.mapping.lower()}/{m.name}.sql", *(f"tests/{name}.sql" for name, _ in m.singular_tests)]
        for path in files:
            source = f"{m.mapping}/{m.target}"
            if path.lower() in seen and seen[path.lower()] != source:
                problems.append(f"{path} for {source} and {seen[path.lower()]} collide after lower-casing")
            seen.setdefault(path.lower(), source)
    if problems:
        raise OutputError("unsafe output names: " + "; ".join(dict.fromkeys(problems)))


def _prepare(out_dir: Path) -> None:
    """Create the directory, or clear the output of an earlier run. Never touch other files."""
    if out_dir.exists() and any(out_dir.iterdir()):
        if not (out_dir / MARKER).exists():
            raise OutputError(f"{out_dir} is not empty and was not created by the converter")
        for item in ("models", "tests", "dbt_project.yml", "conversion_report.md"):
            path = out_dir / item
            if path.is_dir():
                shutil.rmtree(path)
            elif path.exists():
                path.unlink()
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / MARKER).write_text("Created by the PowerCenter to dbt converter. Safe to delete.\n", encoding="utf-8")


def _sources_yml(folder: Folder) -> str:
    tables, _ = resolve_tables(folder)
    by_owner: dict[str, set[str]] = defaultdict(set)
    for resolved in tables.values():
        if isinstance(resolved, Source) and resolved.owner:  # no owner: the reading models fail instead
            by_owner[resolved.owner.lower()].add(resolved.table.lower())
    lines = ["version: 2", "", "sources:"]
    for owner in sorted(by_owner):
        lines += [f"  - name: {owner}", f"    schema: {owner}", "    tables:"]
        lines += [f"      - name: {t}" for t in sorted(by_owner[owner])]
    return "\n".join(lines) + "\n"


def _schema_yml(models: list[Model]) -> str:
    lines = ["version: 2", "", "models:"]
    for m in models:
        lines += [f"  - name: {m.name}", "    columns:"]
        for column in m.not_null:
            lines += [f"      - name: {column}", "        data_tests:", "          - not_null"]
    return "\n".join(lines) + "\n"


def _status(m: Model) -> str:
    if m.failed:
        return "FAILED"
    return "converted with warnings" if m.issues else "converted"


def _report(folder: Folder, models: list[Model], issues: list[Issue], source_name: str) -> str:
    errors = sum(i.severity == "error" for m in models for i in m.issues) + sum(i.severity == "error" for i in issues)
    warnings = sum(i.severity == "warning" for m in models for i in m.issues)
    failed = sum(m.failed for m in models)
    out = [
        "# Conversion report",
        "",
        f"Source: {source_name}, folder {folder.name}.",
        f"Models: {len(models)} ({len(models) - failed} converted, {failed} failed). "
        f"Errors: {errors}. Warnings: {warnings}.",
        "",
        "A FAILED model raises a compile error in dbt; its file lists the reasons.",
        "",
        "| Model | Mapping | Target | Status | Errors | Warnings | not_null tests |",
        "|---|---|---|---|---|---|---|",
    ]
    for m in models:
        n_err = sum(i.severity == "error" for i in m.issues)
        out.append(
            f"| {m.name} | {m.mapping} | {m.target} | {_status(m)} | {n_err} | {len(m.issues) - n_err} | "
            f"{', '.join(m.not_null)} |"
        )
    out += ["", "## Folder-level issues", ""]
    out += [_issue_line(i) for i in issues] or ["None."]
    for m in models:
        if m.issues:
            out += ["", f"## {m.mapping} / {m.name}", ""]
            out += [_issue_line(i) for i in m.issues]
    return "\n".join(out) + "\n"


def _issue_line(issue: Issue) -> str:
    return f"- {issue.severity.upper()} `{issue.location}`: {' '.join(issue.message.split())}"
