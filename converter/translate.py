"""Print an Informatica expression tree as DuckDB SQL.

Informatica has no boolean port type: a comparison used as a value is 1, 0 or NULL,
and a number used as a condition is true when it is not 0. The translator therefore
tracks a kind per subexpression: number, string, date, boolean or null.

Anything outside Tier 1 raises Unsupported with the reason.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from converter import dialect
from converter.expressions import Binary, Call, Name, Node, Null, Number, Param, Star, String, Unary
from converter.report import Unsupported

# name -> (SQL reference, Informatica port datatype)
Resolver = Callable[[str], tuple[str, str]]

_KINDS = {
    "string": "string", "nstring": "string", "text": "string", "ntext": "string",
    "decimal": "number", "double": "number", "real": "number",
    "integer": "number", "small integer": "number", "bigint": "number",
    "date/time": "date",
}
_AGGREGATES = {"SUM", "MAX", "MIN", "COUNT", "AVG", "FIRST", "LAST", "MEDIAN", "PERCENTILE", "STDDEV", "VARIANCE"}
_IIF_DEFAULTS = {"number": "0", "string": "''", "date": "null"}
# Binding strength of the printed SQL; higher binds tighter.
_LEVEL = {"OR": 1, "AND": 2, "NOT": 3, "=": 4, "<>": 4, "<": 4, "<=": 4, ">": 4, ">=": 4,
          "||": 5, "+": 6, "-": 6, "*": 7, "/": 7, "%": 7}
_ATOM = 9


@dataclass(frozen=True)
class _Sql:
    text: str
    kind: str
    level: int = _ATOM


def value_sql(node: Node, resolve: Resolver) -> tuple[str, str]:
    """SQL for a port value, and its kind (never boolean)."""
    sql = _Translator(resolve).value(node)
    return sql.text, sql.kind


def condition_sql(node: Node, resolve: Resolver) -> str:
    """SQL for a condition (Filter, IIF)."""
    return _Translator(resolve).condition(node).text


class _Translator:
    def __init__(self, resolve: Resolver) -> None:
        self.resolve = resolve

    def value(self, node: Node) -> _Sql:
        sql = self.any(node)
        if sql.kind == "boolean":
            return _Sql(f"cast({sql.text} as integer)", "number")
        return sql

    def condition(self, node: Node) -> _Sql:
        sql = self.any(node)
        if sql.kind == "boolean":
            return sql
        if sql.kind == "number":
            return _Sql(f"{_wrap(sql, 4)} <> 0", "boolean", 4)
        raise Unsupported(f"a {sql.kind} value cannot be used as a condition")

    def any(self, node: Node) -> _Sql:
        if isinstance(node, Number):
            return _Sql(node.text, "number")
        if isinstance(node, String):
            return _Sql("'" + node.value.replace("'", "''") + "'", "string")
        if isinstance(node, Null):
            return _Sql("null", "null")
        if isinstance(node, Name):
            sql, datatype = self.resolve(node.name)
            if datatype not in _KINDS:
                raise Unsupported(f"port {node.name} has unsupported datatype {datatype}")
            return _Sql(sql, _KINDS[datatype])
        if isinstance(node, Param):
            raise Unsupported(f"mapping parameter {node.name} is not supported (Tier 3)")
        if isinstance(node, Star):
            raise Unsupported("'*' is only valid in COUNT(*)")
        if isinstance(node, Unary):
            return self.unary(node)
        if isinstance(node, Binary):
            return self.binary(node)
        return self.call(node)

    def unary(self, node: Unary) -> _Sql:
        if node.op == "NOT":
            return _Sql(f"not {_wrap(self.condition(node.operand), _ATOM)}", "boolean", 3)
        operand = self.value(node.operand)
        _expect(operand, {"number"}, f"unary {node.op}")
        return _Sql(f"({node.op}{operand.text})", "number")

    def binary(self, node: Binary) -> _Sql:
        op = node.op
        level = _LEVEL[op]
        if op in ("AND", "OR"):
            left, right = self.condition(node.left), self.condition(node.right)
            kind = "boolean"
        else:
            left, right = self.value(node.left), self.value(node.right)
            if op in ("+", "-", "*", "/", "%"):
                kind = _same_kind(left, right, {"number"}, op)
            elif op == "||":
                kind = _same_kind(left, right, {"string"}, op)
            else:
                _same_kind(left, right, {"number", "string", "date"}, op)
                kind = "boolean"
        return _Sql(f"{_wrap(left, level)} {op.lower()} {_wrap(right, level + 1)}", kind, level)

    def call(self, node: Call) -> _Sql:
        name, args = node.name, node.args
        if name in _AGGREGATES:
            raise Unsupported(f"aggregate function {name} is only valid in an Aggregator (Tier 2)")
        if name == "IIF":
            return self.iif(args)
        if name == "ISNULL":
            (x,) = _arity(name, args, 1)
            return _Sql(f"{_wrap(self.value(x), 5)} is null", "boolean", 4)
        if name in ("UPPER", "LTRIM", "RTRIM"):
            (x,) = _arity(name, args, 1)
            sql = self.value(x)
            _expect(sql, {"string"}, name)
            return _Sql(f"{name.lower()}({sql.text})", "string")
        if name == "TRUNC":
            (x,) = _arity(name, args, 1)
            sql = self.value(x)
            if sql.kind == "date":
                return _Sql(f"date_trunc('day', {sql.text})", "date")
            _expect(sql, {"number"}, name)
            return _Sql(f"trunc({sql.text})", "number")
        if name in ("TO_CHAR", "TO_DATE"):
            x, fmt = _arity(name, args, 2)
            if not isinstance(fmt, String):
                raise Unsupported(f"{name}: the format must be a string literal")
            sql = self.value(x)
            if name == "TO_CHAR":
                _expect(sql, {"date"}, name)
                return _Sql(f"strftime({sql.text}, '{dialect.date_format(fmt.value)}')", "string")
            _expect(sql, {"string"}, name)
            return _Sql(f"strptime({sql.text}, '{dialect.date_format(fmt.value)}')", "date")
        raise Unsupported(f"function {name} is not supported")

    def iif(self, args: tuple[Node, ...]) -> _Sql:
        if len(args) not in (2, 3):
            raise Unsupported(f"IIF takes 2 or 3 arguments, got {len(args)}")
        cond = self.condition(args[0])
        then = self.value(args[1])
        if len(args) == 3:
            other = self.value(args[2])
            kinds = {then.kind, other.kind} - {"null"}
            if len(kinds) > 1:
                raise Unsupported(f"IIF branches have different types: {then.kind} and {other.kind}")
            kind = kinds.pop() if kinds else "null"
        else:
            if then.kind not in _IIF_DEFAULTS:
                raise Unsupported("IIF with 2 arguments: the type of the value is unknown, so is its default")
            other, kind = _Sql(_IIF_DEFAULTS[then.kind], then.kind), then.kind
        return _Sql(f"case when {cond.text} then {then.text} else {other.text} end", kind)


def _wrap(sql: _Sql, level: int) -> str:
    """Parenthesise `sql` if it binds less tightly than `level` requires."""
    return sql.text if sql.level >= level else f"({sql.text})"


def _arity(name: str, args: tuple[Node, ...], n: int) -> tuple[Node, ...]:
    if len(args) != n:
        raise Unsupported(f"{name} with {len(args)} arguments is not supported (expected {n})")
    return args


def _expect(sql: _Sql, kinds: set[str], what: str) -> None:
    if sql.kind not in kinds | {"null"}:
        raise Unsupported(f"{what} expects {' or '.join(sorted(kinds))}, got {sql.kind}")


def _same_kind(left: _Sql, right: _Sql, allowed: set[str], op: str) -> str:
    kinds = {left.kind, right.kind} - {"null"}
    if len(kinds) > 1 or not kinds <= allowed:
        raise Unsupported(f"operator {op} on {left.kind} and {right.kind} is not supported")
    return kinds.pop() if kinds else "null"
