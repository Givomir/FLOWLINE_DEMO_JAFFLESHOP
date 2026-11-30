"""Turn each target instance into one dbt model: one CTE per instance on its path.

Columns are demanded backwards from the connected target columns. An instance is
translated only for the ports that are demanded from it, so an unsupported construct
fails the model (report error plus a compile error in the SQL) only when it lies on the
path of a connected column; elsewhere it is a warning.

Supported: Source Qualifier, Expression (no variable ports), Filter, Sorter (Tier 1) and
Joiner (Tier 2).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field

from converter.dialect import cast, ident, lossy_cast, sql_type
from converter.expressions import Binary, Call, Name, Unary, parse_expression
from converter.graph import Graph
from converter.model import Folder, Instance, Mapping, Port, Transformation
from converter.references import Ref, Source, TableRef, resolve_tables
from converter.report import Issue, Unsupported
from converter.translate import condition_sql, value_sql

_TIERS = {"Aggregator": 2, "Router": 3, "Custom Transformation": 3}
_PASS_THROUGH_TYPES = {"Source Qualifier", "Expression", "Filter", "Sorter"}
# Join Type -> (first side, SQL join, second side); d = detail, m = master.
# Master Outer keeps all detail rows, Detail Outer keeps all master rows (see NOTES.md).
_JOINS = {
    "Normal Join": ("d", "inner join", "m"),
    "Master Outer Join": ("d", "left join", "m"),
    "Detail Outer Join": ("m", "left join", "d"),
    "Full Outer Join": ("d", "full outer join", "m"),
}


@dataclass
class Model:
    name: str
    mapping: str
    target: str
    instance: str
    sql: str
    issues: list[Issue]
    not_null: list[str]

    @property
    def failed(self) -> bool:
        return any(i.severity == "error" for i in self.issues)


def convert_folder(folder: Folder) -> tuple[list[Model], list[Issue]]:
    """One model per target instance, plus folder-level issues (references)."""
    tables, issues = resolve_tables(folder)
    writers = Counter(
        i.transformation_name for m in folder.mappings.values() for i in m.instances.values() if i.type == "TARGET"
    )
    models = []
    for mapping in folder.mappings.values():
        graph = Graph(folder, mapping)
        for inst in mapping.instances.values():
            if inst.type == "TARGET":
                models.append(_convert_target(_Context(folder, mapping, graph, tables), inst, writers))
    return models, issues


@dataclass
class _Context:
    folder: Folder
    mapping: Mapping
    graph: Graph
    tables: dict[tuple[str | None, str], TableRef]
    issues: list[Issue] = field(default_factory=list)
    ctes: dict[str, str] = field(default_factory=dict)
    not_null_candidates: list[tuple[str, str]] = field(default_factory=list)

    def warn(self, location: str, message: str) -> None:
        self.issues.append(Issue("warning", location, message))

    def error(self, location: str, message: str) -> None:
        self.issues.append(Issue("error", location, message))

    def relation(self, source_instance: str) -> str:
        inst = self.mapping.instances[source_instance]
        resolved = self.tables[(inst.db_name, inst.transformation_name)]
        if isinstance(resolved, Ref):
            return f"{{{{ ref('{resolved.target.lower()}') }}}}"
        if isinstance(resolved, Source):
            return f"{{{{ source('{(resolved.owner or '').lower()}', '{resolved.table.lower()}') }}}}"
        raise Unsupported(resolved.reason)

    def column(self, instance: str, port: str) -> str:
        """SQL for the upstream value that feeds `instance.port`."""
        c = self.graph.incoming(instance, port)
        if c is None:
            raise Unsupported(f"input port {port} is not connected")
        return f"{ident(c.from_instance)}.{ident(c.from_field)}"


def _convert_target(ctx: _Context, inst: Instance, writers: Counter) -> Model:
    table = ctx.folder.targets[inst.transformation_name]
    name = table.name.lower() if writers[table.name] == 1 else f"{table.name}__{inst.name}".lower()
    header = f"-- Generated from mapping {ctx.mapping.name}, target {table.name} (instance {inst.name}). Do not edit by hand.\n"
    if writers[table.name] > 1:
        ctx.error(inst.name, f"table {table.name} is written by {writers[table.name]} target instances; not supported")

    connected = ctx.graph.connected_fields(inst.name)
    for f in ctx.graph.unconnected_fields(inst.name):
        ctx.warn(f"{inst.name}.{f}", "target column is not connected; loaded as NULL")
    upstream = sorted({ctx.graph.incoming(inst.name, f).from_instance for f in connected})
    if not connected:
        ctx.error(inst.name, "no target column is connected")
    if len(upstream) > 1:
        ctx.error(inst.name, f"columns come from several instances ({', '.join(upstream)}); not supported in Tier 1")

    demand: dict[str, set[str]] = defaultdict(set)
    for f in connected:
        c = ctx.graph.incoming(inst.name, f)
        demand[c.from_instance].add(c.from_field)
    for name_ in reversed(ctx.graph.upstream(inst.name)[:-1]):
        node = ctx.mapping.instances[name_]
        if not demand[name_] or node.type == "SOURCE":
            continue
        for port in _plan(ctx, node, demand[name_]):
            c = ctx.graph.incoming(name_, port)
            if c is not None:
                demand[c.from_instance].add(c.from_field)

    select = [] if _has_errors(ctx) else _final_select(ctx, inst, table, upstream[0])
    not_null = _not_null_columns(ctx, inst)
    if _has_errors(ctx):
        sql = header + _failure_body(ctx, inst, name)
    else:
        sql = header + _assemble(ctx, select, upstream[0])
    return Model(name, ctx.mapping.name, table.name, inst.name, sql, ctx.issues, not_null)


def _has_errors(ctx: _Context) -> bool:
    return any(i.severity == "error" for i in ctx.issues)


def _plan(ctx: _Context, inst: Instance, demanded: set[str]) -> set[str]:
    """Write the instance's CTE for the demanded ports; return the input ports it reads.

    Unsupported constructs are recorded as errors and the walk goes on upstream, so
    every unsupported construct on the path is reported. When the whole instance is
    unsupported, all its connected inputs count as on the path (they shape its rows).
    """
    definition = ctx.folder.definition(ctx.mapping, inst.name)
    kind = definition.type
    try:
        if kind == "Source Qualifier":
            return _source_qualifier(ctx, inst, definition, demanded)
        if kind in ("Expression", "Filter", "Sorter"):
            upstream = ctx.graph.predecessors(inst.name)
            if len(upstream) != 1:
                raise Unsupported(f"{kind} reads from several instances ({', '.join(upstream)}); not supported in Tier 1")
            handler = {"Expression": _expression, "Filter": _filter, "Sorter": _sorter}[kind]
            lines, inputs, distinct, where = handler(ctx, inst, definition, demanded)
            for p in definition.ports:
                if p.name in inputs:
                    _check_input_default(ctx, inst, p)
            ctx.ctes[inst.name] = _select_block(lines, f"from {ident(upstream[0])}", distinct, where)
            return inputs
        if kind == "Joiner":
            return _joiner(ctx, inst, definition, demanded)
        tier = _TIERS.get(kind)
        plan = f" yet (Tier {tier})" if tier else ""
        module = definition.attributes.get("Module Identifier")
        label = f"{kind} ({module})" if module else kind
        raise Unsupported(f"{label} transformation is not supported{plan}")
    except Unsupported as e:
        ctx.error(inst.name, str(e))
        return {p.name for p in definition.ports if ctx.graph.incoming(inst.name, p.name)}


def _joiner(ctx: _Context, inst: Instance, t: Transformation, demanded: set[str]) -> set[str]:
    """Master ports have MASTER in PORTTYPE; every other port is on the detail side."""
    join_type = t.attributes.get("Join Type", "")
    if join_type not in _JOINS:
        raise Unsupported(f"join type {join_type!r} is not supported")
    if t.attributes.get("Case Sensitive String Comparison", "YES").upper() != "YES":
        raise Unsupported("Case Sensitive String Comparison = NO is not supported")
    scope = t.attributes.get("Transformation Scope", "All Input")
    if scope != "All Input":
        raise Unsupported(f"Transformation Scope {scope!r} is not supported")
    master = {p.name for p in t.ports if "MASTER" in p.port_type.split("/")}
    side = {p.name: "m" if p.name in master else "d" for p in t.ports}
    upstream: dict[str, set[str]] = {"d": set(), "m": set()}
    for p in t.ports:
        c = ctx.graph.incoming(inst.name, p.name)
        if c is not None:
            upstream[side[p.name]].add(c.from_instance)
    for s, label in (("d", "detail"), ("m", "master")):
        if len(upstream[s]) != 1:
            raise Unsupported(f"{label} side reads from {len(upstream[s])} instances; exactly one is supported")
    keys = _join_keys(t, master)
    inputs = set(demanded) | {p for pair in keys for p in pair}

    def column(port: str) -> str:
        c = ctx.graph.incoming(inst.name, port)
        if c is None:
            raise Unsupported(f"input port {port} is not connected")
        return f"{side[port]}.{ident(c.from_field)}"

    lines = []
    for p in t.ports:
        if p.name in demanded:
            if "OUTPUT" not in p.port_type.split("/"):
                raise Unsupported(f"port {p.name} is not an output port")
            lines.append(f"{column(p.name)} as {ident(p.name)}")
    on = "\n        and ".join(f"{column(d)} = {column(m)}" for d, m in keys)
    first, join, second = _JOINS[join_type]
    relation = {s: f"{ident(upstream[s].pop())} as {s}" for s in ("d", "m")}
    from_ = f"from {relation[first]}\n    {join} {relation[second]}\n        on {on}"
    for p in t.ports:
        if p.name in inputs:
            _check_input_default(ctx, inst, p)
    ctx.ctes[inst.name] = _select_block(lines, from_)
    return inputs


def _join_keys(t: Transformation, master: set[str]) -> list[tuple[str, str]]:
    """(detail port, master port) pairs from a condition of `=` comparisons joined with AND."""
    text = t.attributes.get("Join Condition", "").strip()
    if not text:
        raise Unsupported("no join condition")
    ports = {p.name.upper(): p for p in t.ports}
    keys = []

    def walk(node) -> None:
        if isinstance(node, Binary) and node.op == "AND":
            walk(node.left)
            walk(node.right)
            return
        if not isinstance(node, Binary) or node.op != "=":
            raise Unsupported(
                f"join condition {text!r}: only equality comparisons combined with AND are supported"
            )
        if not (isinstance(node.left, Name) and isinstance(node.right, Name)):
            raise Unsupported(f"join condition {text!r}: operands must be plain port names")
        pair = []
        for operand in (node.left, node.right):
            p = ports.get(operand.name.upper())
            if p is None:
                raise Unsupported(f"join condition: unknown port {operand.name}")
            pair.append(p)
        a, b = pair
        if (a.name in master) == (b.name in master):
            raise Unsupported(f"join condition {a.name} = {b.name} must compare a master and a detail port")
        if a.datatype != b.datatype:
            raise Unsupported(
                f"join condition {a.name} = {b.name}: different datatypes ({a.datatype} and {b.datatype}); "
                "Informatica requires the same datatype"
            )
        detail, master_port = (b, a) if a.name in master else (a, b)
        keys.append((detail.name, master_port.name))

    walk(parse_expression(text))
    return keys


def _source_qualifier(ctx: _Context, inst: Instance, t: Transformation, demanded: set[str]) -> set[str]:
    for attribute in ("Sql Query", "User Defined Join", "Source Filter", "Pre SQL", "Post SQL"):
        if t.attributes.get(attribute, "").strip():
            raise Unsupported(f"Source Qualifier attribute '{attribute}' is not supported")
    if len(inst.associated_sources) != 1:
        raise Unsupported(f"Source Qualifier with {len(inst.associated_sources)} associated sources is not supported")
    source = inst.associated_sources[0]
    distinct = t.attributes.get("Select Distinct", "NO").upper() == "YES"
    ports = set(demanded)
    if distinct:  # the distinct applies to every port the SQ sends anywhere
        ports |= {p.name for p in t.ports if ctx.graph.outgoing(inst.name, p.name)}
    fields = {f.name: f for f in ctx.folder.definition(ctx.mapping, source).fields}
    lines = []
    for p in t.ports:
        if p.name not in ports:
            continue
        c = ctx.graph.incoming(inst.name, p.name)
        if c is None or c.from_instance != source:
            raise Unsupported(f"port {p.name} is not connected to the associated source {source}")
        f = fields[c.from_field]
        lines.append(f"{cast(ident(f.name), sql_type(f.datatype, f.precision, f.scale))} as {ident(p.name)}")
    ctx.ctes[inst.name] = _select_block(lines, f"from {ctx.relation(source)}", distinct)
    return set()


def _expression(ctx, inst, t: Transformation, demanded):
    used: set[str] = set()
    lines = []
    error_defaults = []
    for p in t.ports:
        if p.name not in demanded:
            continue
        try:
            if p.port_type == "INPUT/OUTPUT":
                if p.expression not in (None, p.name):
                    raise Unsupported(f"input/output port {p.name} has an expression")
                sql = ctx.column(inst.name, p.name)
                used.add(p.name)
            elif p.port_type == "OUTPUT":
                if not p.expression:
                    raise Unsupported(f"output port {p.name} has no expression")
                sql, _ = value_sql(parse_expression(p.expression), _resolver(ctx, inst, t, used))
                if p.default_value and not p.default_value.upper().startswith("ERROR("):
                    error_defaults.append(f"{p.name}={p.default_value}")
            else:
                raise Unsupported(f"port {p.name} ({p.port_type}) cannot feed a target")
        except Unsupported as e:
            ctx.error(f"{inst.name}.{p.name}", str(e))
            used |= _referenced_inputs(ctx, inst, t, p)
            continue
        lines.append(f"{sql} as {ident(p.name)}")
    if error_defaults:
        ctx.warn(inst.name, "output default values apply only on transformation errors and are not translated: "
                 + ", ".join(error_defaults))
    for p in t.ports:
        if p.name in demanded or p.port_type not in ("OUTPUT", "LOCAL VARIABLE"):
            continue
        if p.port_type == "LOCAL VARIABLE":
            ctx.warn(f"{inst.name}.{p.name}", "variable port not converted (not on the path of a connected column)")
            continue
        try:
            value_sql(parse_expression(p.expression or ""), _resolver(ctx, inst, t, set()))
        except Unsupported as e:
            ctx.warn(f"{inst.name}.{p.name}", f"not converted (not on the path of a connected column): {e}")
    return lines, used, False, None


def _filter(ctx, inst, t: Transformation, demanded):
    used = set(demanded)
    text = t.attributes.get("Filter Condition", "").strip()
    where = None
    if text:
        try:
            where = condition_sql(parse_expression(text), _resolver(ctx, inst, t, used))
        except Unsupported as e:
            ctx.error(inst.name, f"filter condition: {e}")
            used |= _referenced_inputs(ctx, inst, t, Port("condition", "OUTPUT", "", 0, 0, text, None))
    lines = [f"{ctx.column(inst.name, p.name)} as {ident(p.name)}" for p in t.ports if p.name in demanded]
    return lines, used, False, where


def _sorter(ctx, inst, t: Transformation, demanded):
    distinct = t.attributes.get("Distinct", "NO").upper() == "YES"
    ports = set(demanded)
    if distinct:  # the distinct applies to every port that reaches the sorter
        ports |= {p.name for p in t.ports if ctx.graph.incoming(inst.name, p.name)}
    lines = [f"{ctx.column(inst.name, p.name)} as {ident(p.name)}" for p in t.ports if p.name in ports]
    return lines, ports, distinct, None


def _resolver(ctx: _Context, inst: Instance, t: Transformation, used: set[str]):
    ports = {p.name.upper(): p for p in t.ports}

    def resolve(name: str) -> tuple[str, str]:
        p = ports.get(name.upper())
        if p is None:
            raise Unsupported(f"unknown port {name}")
        if p.port_type == "LOCAL VARIABLE":
            raise Unsupported(f"refers to variable port {p.name} (variable ports are Tier 3)")
        if "INPUT" not in p.port_type.split("/"):
            raise Unsupported(f"refers to output port {p.name}")
        sql = ctx.column(inst.name, p.name)
        used.add(p.name)
        return sql, p.datatype

    return resolve


def _check_input_default(ctx: _Context, inst: Instance, p: Port) -> None:
    """An input default replaces NULL inputs; ERROR(...) rejects the row instead."""
    value = p.default_value
    if value is None or value.upper() == "NULL" or "INPUT" not in p.port_type.split("/"):
        return
    if value.upper().startswith("ERROR("):
        ctx.warn(f"{inst.name}.{p.name}", f"default {value} rejects rows with a NULL input in Informatica; "
                 "rows are kept and a not_null test is generated where the value reaches the target")
        ctx.not_null_candidates.append((inst.name, p.name))
        return
    ctx.error(f"{inst.name}.{p.name}", f"default value {value} replaces NULL inputs; not supported")


def _referenced_inputs(ctx: _Context, inst: Instance, t: Transformation, start: Port) -> set[str]:
    """Connected input ports that `start` reads, directly or through variable ports.

    Used to keep walking upstream after an error. If an expression cannot be parsed,
    every connected input counts.
    """
    ports = {p.name.upper(): p for p in t.ports}
    connected = {p.name for p in t.ports if ctx.graph.incoming(inst.name, p.name)}
    found: set[str] = set()
    seen: set[str] = set()
    stack = [start]
    while stack:
        p = stack.pop()
        if p.name in seen:
            continue
        seen.add(p.name)
        if "INPUT" in p.port_type.split("/"):
            found.add(p.name)
            continue
        try:
            names = _names(parse_expression(p.expression or ""))
        except Unsupported:
            return connected
        stack += [ports[n.upper()] for n in names if n.upper() in ports]
    return found & connected


def _names(node) -> set[str]:
    if isinstance(node, Name):
        return {node.name}
    if isinstance(node, Unary):
        return _names(node.operand)
    if isinstance(node, Binary):
        return _names(node.left) | _names(node.right)
    if isinstance(node, Call):
        return set().union(*(_names(a) for a in node.args)) if node.args else set()
    return set()


def _final_select(ctx: _Context, inst: Instance, table, upstream: str) -> list[str]:
    lines = []
    for f in table.fields:
        try:
            target_type = sql_type(f.datatype, f.precision, f.scale)
        except Unsupported as e:
            ctx.error(f"{inst.name}.{f.name}", str(e))
            continue
        c = ctx.graph.incoming(inst.name, f.name)
        if c is None:
            lines.append(f"{cast('null', target_type)} as {ident(f.name)}")
            continue
        source_port = _port(ctx, c.from_instance, c.from_field)
        reason = lossy_cast(source_port, f) if source_port else None
        if reason:
            ctx.warn(f"{inst.name}.{f.name}", f"cast can lose data: {reason}")
        lines.append(f"{cast(f'{ident(upstream)}.{ident(c.from_field)}', target_type)} as {ident(f.name)}")
    return lines


def _port(ctx: _Context, instance: str, name: str) -> Port | None:
    definition = ctx.folder.definition(ctx.mapping, instance)
    if isinstance(definition, Transformation):
        return next((p for p in definition.ports if p.name == name), None)
    return None


def _not_null_columns(ctx: _Context, target: Instance) -> list[str]:
    """Target columns that carry, unchanged, an input value with an ERROR(...) default."""
    columns = set()
    for instance, port in ctx.not_null_candidates:
        found = set()
        stack = [(instance, port)] if _is_pass_through(ctx, instance, port) else []
        while stack:
            i, p = stack.pop()
            for c in ctx.graph.outgoing(i, p):
                if c.to_instance == target.name:
                    found.add(c.to_field.lower())
                elif c.to_instance in ctx.ctes and _is_pass_through(ctx, c.to_instance, c.to_field):
                    stack.append((c.to_instance, c.to_field))
        if not found:
            ctx.warn(f"{instance}.{port}", "no target column carries this value unchanged; no not_null test generated")
        columns |= found
    return sorted(columns)


def _is_pass_through(ctx: _Context, instance: str, port: str) -> bool:
    definition = ctx.folder.definition(ctx.mapping, instance)
    if not isinstance(definition, Transformation) or definition.type not in _PASS_THROUGH_TYPES:
        return False
    p = next((p for p in definition.ports if p.name == port), None)
    return p is not None and p.port_type == "INPUT/OUTPUT" and p.expression in (None, p.name)


def _select_block(lines: list[str], from_: str, distinct: bool = False, where: str | None = None) -> str:
    out = "    select distinct\n" if distinct else "    select\n"
    out += ",\n".join(f"        {line}" for line in lines) + "\n"
    out += f"    {from_}\n"
    if where:
        out += f"    where {where}\n"
    return out


def _assemble(ctx: _Context, select: list[str], upstream: str) -> str:
    ctes = [f"{ident(name)} as (\n{ctx.ctes[name]})" for name in ctx.graph.order() if name in ctx.ctes]
    body = "\nwith\n\n" + ",\n\n".join(ctes) + "\n\n"
    body += "select\n" + ",\n".join(f"    {line}" for line in select) + "\n"
    return body + f"from {ident(upstream)}\n"


def _failure_body(ctx: _Context, inst: Instance, name: str) -> str:
    errors = [i for i in ctx.issues if i.severity == "error"]
    lines = ["-- CONVERSION FAILED: this model cannot be converted faithfully; see conversion_report.md."]
    lines += [f"-- ERROR {i.location}: {_one_line(i.message)}" for i in errors]
    for source in ctx.graph.upstream(inst.name):
        if ctx.mapping.instances[source].type == "SOURCE":
            try:
                lines.append(f"-- depends_on: {ctx.relation(source)}")
            except Unsupported:
                pass  # already reported; an unresolved table has no relation to depend on
    first = errors[0]
    message = f"converter: model {name}: {first.location}: {_one_line(first.message)}"
    if len(errors) > 1:
        message += f" (and {len(errors) - 1} more)"
    message += "; see conversion_report.md"
    message = message.replace("\\", "\\\\").replace('"', '\\"').replace("{", "(").replace("}", ")")
    lines.append(f'{{% if execute %}}{{{{ exceptions.raise_compiler_error("{message}") }}}}{{% endif %}}')
    lines.append("select 1 as conversion_failed")
    return "\n".join(lines) + "\n"


def _one_line(text: str) -> str:
    return " ".join(text.split())
