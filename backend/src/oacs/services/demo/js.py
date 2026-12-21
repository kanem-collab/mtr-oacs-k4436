"""JavaScript value semantics, so the demo routes answer exactly as the Node demo server did.

The demo data files and responses were written by ``JSON.stringify`` and read by code that leans
on JavaScript's coercions (truthiness, ``Number()``, ``String()``, ``<`` on mixed types,
``Math.round``). Porting that code literally keeps the responses byte for byte the same, which
the web client and the files shared with the demo server rely on.

``UNDEFINED`` stands for a missing property: it is left out of objects when serialised, as
``JSON.stringify`` leaves out ``undefined``.
"""

import json
import math
import re
from collections.abc import Callable, Iterable, Mapping
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final
from urllib.parse import quote

_encode_string: Callable[[str], str] = json.encoder.encode_basestring


class _Undefined:
    """JavaScript's ``undefined``: a property that is not there."""

    _instance: "_Undefined | None" = None

    def __new__(cls) -> "_Undefined":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self) -> str:
        return "UNDEFINED"

    def __bool__(self) -> bool:
        return False


UNDEFINED: Final = _Undefined()

# JavaScript's String.prototype.trim() set: WhiteSpace and LineTerminator.
_JS_WHITESPACE = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009"
    "\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"
)
_MAX_SAFE_INT = 2**53
_LONE_SURROGATE = re.compile("[\ud800-\udfff]")
_INDEX_MAX = 2**32 - 2


# ---------------------------------------------------------------------------- access


def get(obj: Any, key: str) -> Any:
    """``obj[key]`` (or ``obj?.[key]``): ``UNDEFINED`` when obj is not an object or lacks it."""
    if isinstance(obj, dict):
        return obj.get(key, UNDEFINED)
    return UNDEFINED


def nullish(value: Any) -> bool:
    """``value == null``: null or undefined."""
    return value is None or value is UNDEFINED


def coalesce(value: Any, default: Any) -> Any:
    """``value ?? default``."""
    return default if nullish(value) else value


def truthy(value: Any) -> bool:
    """JavaScript truthiness: objects and arrays are true even when empty."""
    if value is None or value is UNDEFINED or value is False:
        return False
    if value is True:
        return True
    if isinstance(value, int):
        return value != 0
    if isinstance(value, float):
        return not (value == 0 or math.isnan(value))
    if isinstance(value, str):
        return value != ""
    return True


def or_(value: Any, default: Any) -> Any:
    """``value || default``."""
    return value if truthy(value) else default


# ---------------------------------------------------------------------------- coercion


def trim(text: str) -> str:
    """``String.prototype.trim``."""
    return text.strip(_JS_WHITESPACE)


_DECIMAL_LITERAL = re.compile(r"[+-]?(?:\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)")
_RADIX_LITERAL = re.compile(r"0([xXoObB])([0-9a-fA-F]+)")
_RADIX = {"x": 16, "o": 8, "b": 2}


def _string_to_number(text: str) -> float:
    s = trim(text)
    if not s:
        return 0.0
    if s in ("Infinity", "+Infinity"):
        return math.inf
    if s == "-Infinity":
        return -math.inf
    if _DECIMAL_LITERAL.fullmatch(s):
        return float(s)
    radix = _RADIX_LITERAL.fullmatch(s)
    if radix:
        base = _RADIX[radix.group(1).lower()]
        try:
            return float(int(radix.group(2), base))
        except ValueError:
            return math.nan
    return math.nan


def to_number(value: Any) -> float:
    """``Number(value)``."""
    if value is UNDEFINED:
        return math.nan
    if value is None or value is False:
        return 0.0
    if value is True:
        return 1.0
    if isinstance(value, int | float):
        return float(value)
    if isinstance(value, str):
        return _string_to_number(value)
    return _string_to_number(to_string(value)) if isinstance(value, list) else math.nan


def number_to_string(x: float) -> str:
    """``Number.prototype.toString()`` for a double (ECMA-262 Number::toString)."""
    if math.isnan(x):
        return "NaN"
    if math.isinf(x):
        return "Infinity" if x > 0 else "-Infinity"
    if x == 0:
        return "0"
    if x < 0:
        return "-" + number_to_string(-x)
    if x.is_integer() and x < _MAX_SAFE_INT:
        return str(int(x))
    if not x.is_integer() and x >= 1e-4:
        return repr(x)  # Python and JavaScript agree on these (all below 2**53).
    _, digit_tuple, exponent = Decimal(repr(x)).normalize().as_tuple()
    digits = "".join(map(str, digit_tuple))
    assert isinstance(exponent, int)  # noqa: S101 - finite
    k = len(digits)
    n = k + exponent
    if k <= n <= 21:
        return digits + "0" * (n - k)
    if 0 < n <= 21:
        return digits[:n] + "." + digits[n:]
    if -6 < n <= 0:
        return "0." + "0" * (-n) + digits
    e = n - 1
    exp = f"e{'+' if e >= 0 else '-'}{abs(e)}"
    return (digits if k == 1 else digits[0] + "." + digits[1:]) + exp


def to_string(value: Any) -> str:
    """``String(value)``."""
    if value is UNDEFINED:
        return "undefined"
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return value
    if isinstance(value, int):
        return number_to_string(float(value)) if abs(value) > _MAX_SAFE_INT else str(value)
    if isinstance(value, float):
        return number_to_string(value)
    if isinstance(value, list | tuple):
        return ",".join("" if nullish(v) else to_string(v) for v in value)
    return "[object Object]"


def property_key(value: Any) -> str:
    """The key an object stores ``value`` under (``obj[value]``)."""
    return to_string(value)


def add(a: Any, b: Any) -> Any:
    """``a + b``: a string (or object) operand concatenates, anything else adds as numbers."""
    pa, pb = _to_primitive(a), _to_primitive(b)
    if isinstance(pa, str) or isinstance(pb, str):
        return to_string(pa) + to_string(pb)
    if type(pa) is int and type(pb) is int:
        return pa + pb
    return to_number(pa) + to_number(pb)


def js_round(x: float) -> float:
    """``Math.round``: halves go up, towards +Infinity."""
    if math.isnan(x) or math.isinf(x):
        return x
    floor = math.floor(x)
    return float(floor + 1 if x - floor >= 0.5 else floor)


def js_max(*values: float) -> float:
    """``Math.max``: NaN wins."""
    if any(math.isnan(v) for v in values):
        return math.nan
    return max(values) if values else -math.inf


def js_min(*values: float) -> float:
    """``Math.min``: NaN wins."""
    if any(math.isnan(v) for v in values):
        return math.nan
    return min(values) if values else math.inf


def to_fixed(x: float, digits: int) -> str:
    """``Number.prototype.toFixed``: ties round away from zero, on the exact binary value."""
    if math.isnan(x):
        return "NaN"
    if abs(x) >= 1e21 or math.isinf(x):
        return number_to_string(x)
    quantum = Decimal(1).scaleb(-digits)
    text = str(Decimal(abs(x)).quantize(quantum, rounding=ROUND_HALF_UP))
    return ("-" + text) if x < 0 else text


def is_finite(x: float) -> bool:
    """``Number.isFinite`` on a number."""
    return not (math.isnan(x) or math.isinf(x))


def is_integer(x: float) -> bool:
    """``Number.isInteger`` on a number."""
    return is_finite(x) and x.is_integer()


def to_int_or_infinity(x: float) -> float:
    """ToIntegerOrInfinity, as ``Array.prototype.slice`` applies to its bounds."""
    if math.isnan(x):
        return 0
    if math.isinf(x):
        return x
    return float(math.trunc(x))


def slice_list[T](items: list[T], start: float, end: float | None = None) -> list[T]:
    """``Array.prototype.slice(start, end)`` with JavaScript's coercion of the bounds."""
    n = len(items)

    def bound(value: float) -> int:
        v = to_int_or_infinity(value)
        if v < 0:
            return int(max(n + v, 0)) if not math.isinf(v) else 0
        return int(min(v, n))

    lo = bound(start)
    hi = n if end is None else bound(end)
    return items[lo:hi] if hi > lo else []


# ---------------------------------------------------------------------------- comparison


def strict_equals(a: Any, b: Any) -> bool:
    """``a === b``."""
    if a is UNDEFINED or b is UNDEFINED or a is None or b is None:
        return a is b
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, int | float) and isinstance(b, int | float):
        return a == b  # NaN != NaN
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    return a is b


def _to_primitive(value: Any) -> Any:
    if isinstance(value, dict | list | tuple):
        return to_string(value)
    return value


def _utf16(text: str) -> bytes:
    return text.encode("utf-16-be", "surrogatepass")


def less_than(a: Any, b: Any) -> bool:
    """``a < b``, including JavaScript's coercion of mixed types."""
    pa, pb = _to_primitive(a), _to_primitive(b)
    if isinstance(pa, str) and isinstance(pb, str):
        if pa.isascii() and pb.isascii():
            return pa < pb
        return _utf16(pa) < _utf16(pb)  # JavaScript compares UTF-16 code units
    na, nb = to_number(pa), to_number(pb)
    if math.isnan(na) or math.isnan(nb):
        return False
    return na < nb


# ---------------------------------------------------------------------------- dates and URLs


def iso_now() -> str:
    """``new Date().toISOString()``: UTC, milliseconds, ``Z``."""
    now = datetime.now(UTC)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def now_ms() -> int:
    """``Date.now()``."""
    return int(datetime.now(UTC).timestamp() * 1000)


def encode_uri_component(text: str) -> str:
    """``encodeURIComponent``."""
    return quote(text, safe="-_.!~*'()")


# ---------------------------------------------------------------------------- JSON


def _reject_constant(name: str) -> Any:
    raise ValueError(f"not JSON: {name}")


def parse(text: str) -> Any:
    """``JSON.parse``: NaN and Infinity are not JSON."""
    return json.loads(text, parse_constant=_reject_constant)


def _is_index_key(key: str) -> bool:
    if not key or not key.isdigit() or not key.isascii():
        return False
    if len(key) > 1 and key[0] == "0":
        return False
    return int(key) <= _INDEX_MAX


def object_keys(obj: Mapping[Any, Any]) -> list[Any]:
    """Keys in JavaScript's property order: array-index keys ascending, then insertion order."""
    keys = list(obj)
    if not any(isinstance(k, str) and k[:1].isdigit() for k in keys):
        return keys
    index = sorted((k for k in keys if isinstance(k, str) and _is_index_key(k)), key=int)
    if not index:
        return keys
    chosen = set(index)
    return index + [k for k in keys if k not in chosen]


def object_entries(obj: Mapping[Any, Any]) -> list[tuple[Any, Any]]:
    """``Object.entries``."""
    return [(k, obj[k]) for k in object_keys(obj)]


def _skip(value: Any) -> bool:
    return value is UNDEFINED or callable(value)


def _encode(value: Any, out: list[str], indent: str | None, level: int) -> None:
    if value is None or value is UNDEFINED:
        out.append("null")
    elif value is True:
        out.append("true")
    elif value is False:
        out.append("false")
    elif isinstance(value, str):
        out.append(_encode_string(value))
    elif isinstance(value, int):
        out.append(to_string(value))
    elif isinstance(value, float):
        out.append(number_to_string(value) if is_finite(value) else "null")
    elif isinstance(value, dict):
        _encode_object(value, out, indent, level)
    elif isinstance(value, list | tuple):
        _encode_array(value, out, indent, level)
    else:
        raise TypeError(f"cannot serialise {type(value).__name__}")


def _encode_object(value: dict[Any, Any], out: list[str], indent: str | None, level: int) -> None:
    entries = [(k, value[k]) for k in object_keys(value) if not _skip(value[k])]
    if not entries:
        out.append("{}")
        return
    if indent is None:
        out.append("{")
        for i, (k, v) in enumerate(entries):
            if i:
                out.append(",")
            out.append(_encode_string(property_key(k)))
            out.append(":")
            _encode(v, out, None, 0)
        out.append("}")
        return
    inner = "\n" + indent * (level + 1)
    out.append("{")
    for i, (k, v) in enumerate(entries):
        out.append("," + inner if i else inner)
        out.append(_encode_string(property_key(k)))
        out.append(": ")
        _encode(v, out, indent, level + 1)
    out.append("\n" + indent * level + "}")


def _encode_array(value: Iterable[Any], out: list[str], indent: str | None, level: int) -> None:
    items = list(value)
    if not items:
        out.append("[]")
        return
    if indent is None:
        out.append("[")
        for i, v in enumerate(items):
            if i:
                out.append(",")
            _encode(None if callable(v) else v, out, None, 0)
        out.append("]")
        return
    inner = "\n" + indent * (level + 1)
    out.append("[")
    for i, v in enumerate(items):
        out.append("," + inner if i else inner)
        _encode(None if callable(v) else v, out, indent, level + 1)
    out.append("\n" + indent * level + "]")


def stringify(value: Any, indent: int | None = None) -> str:
    """``JSON.stringify(value, null, indent)``: same text, key order and number format."""
    out: list[str] = []
    _encode(value, out, " " * indent if indent else None, 0)
    text = "".join(out)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        # A lone surrogate (from a "\\udXXX" escape in the data) is written as an escape again.
        text = _LONE_SURROGATE.sub(lambda m: f"\\u{ord(m.group()):04x}", text)
    return text
