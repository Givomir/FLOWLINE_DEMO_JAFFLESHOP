"""Compact builders for model objects in tests."""

from converter.model import Connector, Field, Folder, Instance, Mapping, Port, TableDef, Transformation


def table(name, *fields, owner=None, db=None):
    """Fields are names (varchar2(10)) or (name, datatype, precision, scale) tuples."""
    built = tuple(Field(f, "varchar2", 10, 0) if isinstance(f, str) else Field(*f) for f in fields)
    return TableDef(name, owner, db, built)


def transformation(name, type_, *ports, **attributes):
    return Transformation(name, type_, tuple(ports), dict(attributes))


def port(name, port_type="INPUT/OUTPUT", datatype="string", expression=None, default=None, precision=10, scale=0,
         expression_type=None):
    return Port(name, port_type, datatype, precision, scale, expression, default, expression_type)


def source_instance(name, table_name, db="DB"):
    return Instance(name, "SOURCE", table_name, "Source Definition", db, (), {})


def target_instance(name, table_name):
    return Instance(name, "TARGET", table_name, "Target Definition", None, (), {})


def instance(name, transformation_name=None, type_="Expression", sources=()):
    return Instance(name, "TRANSFORMATION", transformation_name or name, type_, None, tuple(sources), {})


def connect(source: str, target: str) -> Connector:
    """connect("A.X", "B.Y")"""
    (fi, ff), (ti, tf) = source.split("."), target.split(".")
    return Connector(fi, ff, ti, tf)


def mapping(name, transformations=(), instances=(), connectors=()):
    return Mapping(
        name,
        {t.name: t for t in transformations},
        {i.name: i for i in instances},
        tuple(connectors),
    )


def folder(sources=(), targets=(), mappings=()):
    return Folder(
        "F",
        {(s.db_name, s.name): s for s in sources},
        {t.name: t for t in targets},
        {m.name: m for m in mappings},
    )
