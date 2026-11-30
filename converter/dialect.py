"""DuckDB-specific SQL: types, casts and date format strings."""

from __future__ import annotations

import re

from converter.model import Field, Port
from converter.report import Unsupported

_STRING_TYPES = {"varchar2", "varchar", "nvarchar2", "char", "nchar"}
_NUMBER_TYPES = {"number", "number(p,s)", "decimal", "numeric"}
_DATE_TYPES = {"date", "timestamp"}  # Oracle DATE carries a time of day.
_INTEGER_DIGITS = {"small integer": 5, "integer": 10, "bigint": 19}
_DATE_TOKENS = {"YYYY": "%Y", "HH24": "%H", "YY": "%y", "MM": "%m", "DD": "%d", "MI": "%M", "SS": "%S"}
_DATE_TOKEN = re.compile("|".join(_DATE_TOKENS) + r"|[-/:., ]", re.IGNORECASE)


def sql_type(datatype: str, precision: int, scale: int) -> str:
    """DuckDB type for an Oracle source or target column. varchar2 lengths are not kept."""
    dt = datatype.lower()
    if dt in _STRING_TYPES:
        return "varchar"
    if dt in _NUMBER_TYPES:
        if not 1 <= precision <= 38:
            raise Unsupported(f"datatype {datatype} with precision {precision} is not supported")
        return f"decimal({precision},{scale})"
    if dt in _DATE_TYPES:
        return "timestamp"
    raise Unsupported(f"datatype {datatype} is not supported")


def cast(sql: str, type_: str) -> str:
    return f"cast({sql} as {type_})"


def lossy_cast(port: Port, field: Field) -> str | None:
    """Why casting the value of `port` to the type of `field` can lose data, or None."""
    target = sql_type(field.datatype, field.precision, field.scale)
    source = port.datatype.lower()
    if target == "varchar":
        return None
    if target == "timestamp":
        return None if source == "date/time" else f"converts {source} to timestamp"
    integer_digits = field.precision - field.scale
    if source == "decimal":
        if port.scale > field.scale:
            return f"rounds decimal({port.precision},{port.scale}) to {target}"
        if port.precision - port.scale > integer_digits:
            return f"decimal({port.precision},{port.scale}) may overflow {target}"
        return None
    if source in _INTEGER_DIGITS:
        if _INTEGER_DIGITS[source] > integer_digits:
            return f"{source} may overflow {target}"
        return None
    if source in ("double", "real"):
        return f"rounds {source} to {target}"
    return f"converts {source} to {target}"


def date_format(fmt: str) -> str:
    """Translate an Informatica date format string to strftime/strptime codes."""
    out = []
    pos = 0
    while pos < len(fmt):
        m = _DATE_TOKEN.match(fmt, pos)
        if m is None:
            raise Unsupported(f"date format {fmt!r}: unsupported token at {fmt[pos:]!r}")
        out.append(_DATE_TOKENS.get(m.group().upper(), m.group()))
        pos = m.end()
    return "".join(out)
