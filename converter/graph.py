"""Instance graph and field-level lineage of one mapping."""

from __future__ import annotations

from converter.model import Connector, Folder, Mapping, TableDef


class GraphError(Exception):
    """The mapping is not a valid data flow (cycle, two inputs into one field)."""


class Graph:
    def __init__(self, folder: Folder, mapping: Mapping) -> None:
        self.folder = folder
        self.mapping = mapping
        self._incoming: dict[tuple[str, str], Connector] = {}
        self._outgoing: dict[tuple[str, str], list[Connector]] = {}
        self._predecessors: dict[str, list[str]] = {name: [] for name in mapping.instances}
        for c in mapping.connectors:
            key = (c.to_instance, c.to_field)
            if key in self._incoming:
                raise GraphError(f"mapping {mapping.name}: two connectors into {c.to_instance}.{c.to_field}")
            self._incoming[key] = c
            self._outgoing.setdefault((c.from_instance, c.from_field), []).append(c)
            if c.from_instance not in self._predecessors[c.to_instance]:
                self._predecessors[c.to_instance].append(c.from_instance)
        self._order = self._topological_order()

    def incoming(self, instance: str, field: str) -> Connector | None:
        return self._incoming.get((instance, field))

    def outgoing(self, instance: str, field: str) -> list[Connector]:
        return list(self._outgoing.get((instance, field), []))

    def predecessors(self, instance: str) -> list[str]:
        return list(self._predecessors[instance])

    def order(self) -> list[str]:
        """All instances, upstream first; ties keep document order."""
        return list(self._order)

    def upstream(self, instance: str) -> list[str]:
        """`instance` and everything it reads from, in topological order."""
        seen = {instance}
        stack = [instance]
        while stack:
            for p in self._predecessors[stack.pop()]:
                if p not in seen:
                    seen.add(p)
                    stack.append(p)
        return [name for name in self._order if name in seen]

    def connected_fields(self, instance: str) -> list[str]:
        """Fields of the instance's definition that have an incoming connector."""
        return [f for f in self._field_names(instance) if (instance, f) in self._incoming]

    def unconnected_fields(self, instance: str) -> list[str]:
        return [f for f in self._field_names(instance) if (instance, f) not in self._incoming]

    def _field_names(self, instance: str) -> list[str]:
        definition = self.folder.definition(self.mapping, instance)
        items = definition.fields if isinstance(definition, TableDef) else definition.ports
        return [item.name for item in items]

    def _topological_order(self) -> list[str]:
        position = {name: i for i, name in enumerate(self.mapping.instances)}
        remaining = {name: len(preds) for name, preds in self._predecessors.items()}
        successors: dict[str, list[str]] = {name: [] for name in self.mapping.instances}
        for name, preds in self._predecessors.items():
            for p in preds:
                successors[p].append(name)
        ready = sorted((n for n, k in remaining.items() if k == 0), key=position.get)
        order: list[str] = []
        while ready:
            name = ready.pop(0)
            order.append(name)
            for s in successors[name]:
                remaining[s] -= 1
                if remaining[s] == 0:
                    ready.append(s)
            ready.sort(key=position.get)
        if len(order) != len(position):
            stuck = sorted(set(position) - set(order), key=position.get)
            raise GraphError(f"mapping {self.mapping.name}: cycle through {', '.join(stuck)}")
        return order
