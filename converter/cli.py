"""Command line: python -m converter <export.xml> --out <dir> [--allow-unsupported].

Exit codes: 0 all models converted and no folder-level errors (or --allow-unsupported);
1 some models could not be converted or there are folder-level errors (e.g. an ambiguous
ref()); 2 malformed XML, invalid mapping graph, unsafe output names or directory.
"""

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
    parser.add_argument(
        "--allow-unsupported", action="store_true",
        help="exit 0 even when some models could not be converted (default: exit 1)",
    )
    args = parser.parse_args(argv)
    try:
        folder = parse_file(args.xml)
        models, issues = convert_folder(folder)
        write_project(folder, models, issues, args.out, args.xml.name)
    except (ParseError, GraphError, OutputError, XmlSyntaxError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    failed = sum(m.failed for m in models)
    folder_errors = sum(i.severity == "error" for i in issues)
    print(f"Wrote {len(models)} models to {args.out} ({len(models) - failed} converted, {failed} failed).")
    if folder_errors:
        print(f"{folder_errors} folder-level error(s); see the report.")
    print(f"Report: {args.out / 'conversion_report.md'}")
    return 1 if (failed or folder_errors) and not args.allow_unsupported else 0
