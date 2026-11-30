"""Plain objects for a parsed PowerCenter export. No conversion semantics here."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Field:
    """A column of a source or target definition."""

    name: str
    datatype: str
    precision: int
    scale: int


@dataclass(frozen=True)
class TableDef:
    """A source or target definition. `owner` is None for targets."""

    name: str
    owner: str | None
    db_name: str | None
    fields: tuple[Field, ...]


@dataclass(frozen=True)
class Port:
    """A TRANSFORMFIELD. Empty EXPRESSION and DEFAULTVALUE are stored as None.

    `expression_type` is EXPRESSIONTYPE as written (GROUPBY marks Aggregator group-by ports).
    """

    name: str
    port_type: str
    datatype: str
    precision: int
    scale: int
    expression: str | None
    default_value: str | None
    expression_type: str | None = None


@dataclass(frozen=True)
class Transformation:
    """A transformation definition, scoped to one mapping. Ports keep document order."""

    name: str
    type: str
    ports: tuple[Port, ...]
    attributes: dict[str, str]


@dataclass(frozen=True)
class Instance:
    """A node of the mapping. Its definition is named by `transformation_name`."""

    name: str
    type: str
    transformation_name: str
    transformation_type: str
    db_name: str | None
    associated_sources: tuple[str, ...]
    attributes: dict[str, str]


@dataclass(frozen=True)
class Connector:
    """A field-to-field link between two instances."""

    from_instance: str
    from_field: str
    to_instance: str
    to_field: str


@dataclass(frozen=True)
class Mapping:
    name: str
    transformations: dict[str, Transformation]
    instances: dict[str, Instance]
    connectors: tuple[Connector, ...]


@dataclass(frozen=True)
class Folder:
    name: str
    sources: dict[tuple[str | None, str], TableDef]
    targets: dict[str, TableDef]
    mappings: dict[str, Mapping]

    def definition(self, mapping: Mapping, instance_name: str) -> TableDef | Transformation:
        """Return the definition behind an instance of `mapping`. Raises KeyError."""
        instance = mapping.instances[instance_name]
        if instance.type == "SOURCE":
            return self.sources[(instance.db_name, instance.transformation_name)]
        if instance.type == "TARGET":
            return self.targets[instance.transformation_name]
        return mapping.transformations[instance.transformation_name]
