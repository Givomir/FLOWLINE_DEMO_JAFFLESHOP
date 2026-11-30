"""Parse a PowerCenter repository export (XML) into converter.model objects.

The parser reads; it does not interpret. It fails loudly on input it cannot represent
faithfully: anything but exactly one folder, an instance without a definition, a
connector to an unknown instance or field, a repeated table attribute.

ElementTree honours the declared encoding (Windows-1252 in PowerCenter exports) and does
not fetch the external DTD.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

from converter.model import (
    Connector,
    Field,
    Folder,
    Instance,
    Mapping,
    Port,
    TableDef,
    Transformation,
)


class ParseError(Exception):
    """The XML cannot be represented faithfully."""


def parse_file(path: str | Path) -> Folder:
    """Parse an export that contains exactly one folder."""
    root = ET.parse(path).getroot()
    folders = root.findall("./REPOSITORY/FOLDER")
    if len(folders) != 1:
        raise ParseError(f"expected exactly one folder, found {len(folders)}")
    folder = _folder(folders[0])
    for mapping in folder.mappings.values():
        _check_references(folder, mapping)
    return folder


def _folder(el: ET.Element) -> Folder:
    sources: dict[tuple[str | None, str], TableDef] = {}
    for s in el.findall("SOURCE"):
        table = _table(s, "SOURCEFIELD", owner=s.get("OWNERNAME"), db_name=s.get("DBDNAME"))
        _put(sources, (table.db_name, table.name), table, "source")
    targets: dict[str, TableDef] = {}
    for t in el.findall("TARGET"):
        _put(targets, t.get("NAME"), _table(t, "TARGETFIELD", owner=None, db_name=None), "target")
    mappings: dict[str, Mapping] = {}
    for m in el.findall("MAPPING"):
        _put(mappings, m.get("NAME"), _mapping(m), "mapping")
    return Folder(el.get("NAME"), sources, targets, mappings)


def _table(el: ET.Element, field_tag: str, owner: str | None, db_name: str | None) -> TableDef:
    fields = tuple(
        Field(f.get("NAME"), f.get("DATATYPE"), _int(f, "PRECISION"), _int(f, "SCALE"))
        for f in el.findall(field_tag)
    )
    return TableDef(el.get("NAME"), owner, db_name, fields)


def _mapping(el: ET.Element) -> Mapping:
    transformations: dict[str, Transformation] = {}
    for t in el.findall("TRANSFORMATION"):
        _put(transformations, t.get("NAME"), _transformation(t), "transformation")
    instances: dict[str, Instance] = {}
    for i in el.findall("INSTANCE"):
        _put(instances, i.get("NAME"), _instance(i), "instance")
    connectors = tuple(
        Connector(c.get("FROMINSTANCE"), c.get("FROMFIELD"), c.get("TOINSTANCE"), c.get("TOFIELD"))
        for c in el.findall("CONNECTOR")
    )
    return Mapping(el.get("NAME"), transformations, instances, connectors)


def _transformation(el: ET.Element) -> Transformation:
    ports = tuple(
        Port(
            name=f.get("NAME"),
            port_type=f.get("PORTTYPE"),
            datatype=f.get("DATATYPE"),
            precision=_int(f, "PRECISION"),
            scale=_int(f, "SCALE"),
            expression=f.get("EXPRESSION") or None,
            default_value=f.get("DEFAULTVALUE") or None,
            expression_type=f.get("EXPRESSIONTYPE") or None,
        )
        for f in el.findall("TRANSFORMFIELD")
    )
    return Transformation(el.get("NAME"), el.get("TYPE"), ports, _attributes(el))


def _instance(el: ET.Element) -> Instance:
    return Instance(
        name=el.get("NAME"),
        type=el.get("TYPE"),
        transformation_name=el.get("TRANSFORMATION_NAME"),
        transformation_type=el.get("TRANSFORMATION_TYPE"),
        db_name=el.get("DBDNAME"),
        associated_sources=tuple(a.get("NAME") for a in el.findall("ASSOCIATED_SOURCE_INSTANCE")),
        attributes=_attributes(el),
    )


def _attributes(el: ET.Element) -> dict[str, str]:
    attributes: dict[str, str] = {}
    for a in el.findall("TABLEATTRIBUTE"):
        _put(attributes, a.get("NAME"), a.get("VALUE", ""), f"table attribute of {el.get('NAME')}")
    return attributes


def _check_references(folder: Folder, mapping: Mapping) -> None:
    """Every instance has a definition; every connector names existing instances and fields."""
    fields: dict[str, set[str]] = {}
    for name, instance in mapping.instances.items():
        try:
            definition = folder.definition(mapping, name)
        except KeyError:
            where = f"database {instance.db_name!r}, " if instance.type == "SOURCE" else ""
            raise ParseError(
                f"mapping {mapping.name}: instance {name} refers to {instance.type} "
                f"{where}{instance.transformation_name!r}, which is not defined"
            ) from None
        items = definition.fields if isinstance(definition, TableDef) else definition.ports
        fields[name] = {item.name for item in items}
    for c in mapping.connectors:
        for instance, field in ((c.from_instance, c.from_field), (c.to_instance, c.to_field)):
            if instance not in fields:
                raise ParseError(f"mapping {mapping.name}: connector refers to unknown instance {instance}")
            if field not in fields[instance]:
                raise ParseError(f"mapping {mapping.name}: connector refers to unknown field {instance}.{field}")


def _put(target: dict, key, value, what: str) -> None:
    if key in target:
        raise ParseError(f"duplicate {what}: {key}")
    target[key] = value


def _int(el: ET.Element, attribute: str) -> int:
    value = el.get(attribute)
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ParseError(f"{el.tag} {el.get('NAME')}: {attribute}={value!r} is not an integer") from None
