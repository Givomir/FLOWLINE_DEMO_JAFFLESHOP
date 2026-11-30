"""Command line: python -m converter <export.xml> --out <dir>."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from xml.etree.ElementTree import ParseError as XmlSyntaxError

from converter.emitter import OutputError, write_project
from converter.graph import GraphError
from converter.parser import ParseError, parse_file
from converter.transforms import convert_folder


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m converter", description=__doc__)
    parser.add_argument("xml", type=Path, help="PowerCenter repository export (one folder)")
    parser.add_argument("--out", type=Path, required=True, help="output directory for the dbt project")
    args = parser.parse_args(argv)
    try:
        folder = parse_file(args.xml)
        models, issues = convert_folder(folder)
        write_project(folder, models, issues, args.out, args.xml.name)
    except (ParseError, GraphError, OutputError, XmlSyntaxError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    failed = sum(m.failed for m in models)
    print(f"Wrote {len(models)} models to {args.out} ({len(models) - failed} converted, {failed} failed).")
    print(f"Report: {args.out / 'conversion_report.md'}")
    return 0
