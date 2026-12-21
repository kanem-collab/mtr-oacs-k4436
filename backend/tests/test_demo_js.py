"""JavaScript semantics the demo port relies on, checked against values Node gives."""

import math

import pytest

from oacs.services.demo import js
from oacs.services.demo.v8sort import js_sort


@pytest.mark.parametrize(
    ("value", "text"),
    [
        (1.0, "1"),
        (-0.0, "0"),
        (0.1 + 0.2, "0.30000000000000004"),
        (1e-7, "1e-7"),
        (1.5e-5, "0.000015"),
        (123456789012345680000.0, "123456789012345680000"),
        (1e21, "1e+21"),
        (2.5e25, "2.5e+25"),
        (math.nan, "NaN"),
        (-math.inf, "-Infinity"),
    ],
)
def test_number_to_string(value: float, text: str) -> None:
    assert js.number_to_string(value) == text


def test_stringify_matches_json_stringify() -> None:
    value = {"b": 1.0, "10": "x", "a": [None, js.UNDEFINED, math.nan], "2": {}, "u": js.UNDEFINED}
    # Index-like keys first, ascending; undefined left out of objects, null in arrays.
    assert js.stringify(value) == '{"2":{},"10":"x","b":1,"a":[null,null,null]}'
    assert js.stringify({"s": 'é\n\u2028"<'}) == '{"s":"é\\n\u2028\\"<"}'
    assert js.stringify({"a": [1, {}], "b": []}, indent=2) == (
        '{\n  "a": [\n    1,\n    {}\n  ],\n  "b": []\n}'
    )
    assert js.stringify("\ud800") == '"\\ud800"'


@pytest.mark.parametrize(
    ("value", "number"),
    [
        ("", 0.0),
        ("  12 ", 12.0),
        ("0x10", 16.0),
        ("1e3", 1000.0),
        (".5", 0.5),
        (None, 0.0),
        (True, 1.0),
        (["7"], 7.0),
        ([], 0.0),
    ],
)
def test_to_number(value: object, number: float) -> None:
    assert js.to_number(value) == number


@pytest.mark.parametrize("value", ["abc", "1_000", "-0x10", js.UNDEFINED, {}, ["1", "2"]])
def test_to_number_nan(value: object) -> None:
    assert math.isnan(js.to_number(value))


def test_rounding_and_fixed() -> None:
    assert js.js_round(2.5) == 3
    assert js.js_round(-2.5) == -2
    assert js.js_round(0.49999999999999994) == 0
    assert js.to_fixed(0.125, 2) == "0.13"  # exact binary half rounds up, unlike format()
    assert js.to_fixed(1.005, 2) == "1.00"  # 1.005 is just below the half
    assert js.to_fixed(-0.001, 2) == "-0.00"


def test_truthiness_and_comparison() -> None:
    assert js.truthy({}) and js.truthy([]) and not js.truthy("") and not js.truthy(math.nan)
    assert js.less_than("10", 9) is False
    assert js.less_than("2", "10") is False
    assert js.less_than(None, 1) is True
    assert js.less_than({}, {}) is False
    assert js.strict_equals(1, 1.0) and not js.strict_equals(1, True)


def test_slice_coerces_bounds() -> None:
    items = list(range(5))
    assert js.slice_list(items, 1.5, 3.9) == [1, 2]
    assert js.slice_list(items, math.nan, math.nan) == []
    assert js.slice_list(items, -2) == [3, 4]
    assert js.slice_list(items, math.inf) == []


# Orders from Node 25 ([...].sort(compare)), including comparators that are not consistent.
@pytest.mark.parametrize(
    ("items", "compare", "expected"),
    [
        (["a", "b", "c"], "obj", ["b", "a", "c"]),
        ([3, 2, 1], "num", [1, 2, 3]),
        (list(range(10)), "always", list(range(9, -1, -1))),
    ],
)
def test_js_sort_matches_v8(items: list[object], compare: str, expected: list[object]) -> None:
    shared = object()
    values = {"a": shared, "b": object(), "c": shared}

    def obj(x: object, y: object) -> int:
        # The queue sorted by an object field: equal objects 0, any other pair "x first".
        return 0 if values[str(x)] is values[str(y)] else -1

    comparators = {
        "obj": obj,
        "num": lambda x, y: x - y,
        "always": lambda x, y: -1,
    }
    assert js_sort(items, comparators[compare]) == expected


def test_js_sort_is_stable() -> None:
    pairs = [(i % 3, i) for i in range(200)]
    assert js_sort(pairs, lambda x, y: x[0] - y[0]) == sorted(pairs, key=lambda p: p[0])
