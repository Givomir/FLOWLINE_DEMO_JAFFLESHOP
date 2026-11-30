"""Decide, per source definition, whether it is read with ref() or source().

A source definition becomes ref() when a target of exactly the same name is written by
exactly one mapping of the export, and no other source definition has that name.
Anything else that matches a written target is ambiguous: it is reported and left
unresolved, so the models that read it fail loudly.
"""

from __future__ import annotations

from dataclasses import dataclass

from converter.model import Folder
from converter.report import Issue


@dataclass(frozen=True)
class Ref:
    """Read the model built for `target` by `mapping`."""

    target: str
    mapping: str


@dataclass(frozen=True)
class Source:
    owner: str | None
    table: str


@dataclass(frozen=True)
class Unresolved:
    reason: str


TableRef = Ref | Source | Unresolved


def resolve_tables(folder: Folder) -> tuple[dict[tuple[str | None, str], TableRef], list[Issue]]:
    writers: dict[str, list[str]] = {}
    for mapping in folder.mappings.values():
        for instance in mapping.instances.values():
            if instance.type == "TARGET":
                names = writers.setdefault(instance.transformation_name, [])
                if mapping.name not in names:
                    names.append(mapping.name)

    resolved: dict[tuple[str | None, str], TableRef] = {}
    issues: list[Issue] = []
    for key, source in folder.sources.items():
        mappings = writers.get(source.name, [])
        namesakes = [k for k in folder.sources if k[1] == source.name]
        if not mappings:
            resolved[key] = Source(source.owner, source.name)
        elif len(mappings) > 1:
            reason = f"target {source.name} is written by several mappings: {', '.join(mappings)}"
            resolved[key] = Unresolved(reason)
            issues.append(Issue("error", f"source {key[0]}.{source.name}", reason))
        elif len(namesakes) > 1:
            reason = (
                f"target {source.name} (written by {mappings[0]}) matches several source definitions: "
                + ", ".join(f"{db}.{name}" for db, name in namesakes)
            )
            resolved[key] = Unresolved(reason)
            if key == namesakes[0]:
                issues.append(Issue("error", f"source {source.name}", reason))
        else:
            resolved[key] = Ref(source.name, mappings[0])
    return resolved, issues
