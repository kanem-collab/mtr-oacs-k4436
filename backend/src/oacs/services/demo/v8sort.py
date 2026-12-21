"""``Array.prototype.sort(compare)`` exactly as V8 (Node) runs it: its TimSort.

For a consistent comparator any stable sort gives the same order, and so does ``sorted()``.
The demo server's comparators are not always consistent (sorting the queue by an object-valued
field says "a before b" both ways), and then the order depends on the algorithm's steps.
Python 3.13 changed how ``sorted()`` finds runs, so this follows V8's array-sort.tq instead.
"""

from collections.abc import Callable
from typing import Any

Compare = Callable[[Any, Any], float]

_MIN_GALLOP = 7
# Below this length V8 sorts by binary insertion alone (measured on Node 25).
_SHORT = 8


def _min_run_length(n: int) -> int:
    r = 0
    while n >= 64:
        r |= n & 1
        n >>= 1
    return n + r


class _Sort:
    def __init__(self, a: list[Any], cmp: Compare) -> None:
        self.a = a
        self.cmp = cmp
        self.min_gallop = _MIN_GALLOP
        self.runs: list[list[int]] = []  # [base, length]

    # ------------------------------------------------------------ runs

    def binary_insertion_sort(self, low: int, start_arg: int, high: int) -> None:
        a, cmp = self.a, self.cmp
        start = start_arg + 1 if low == start_arg else start_arg
        while start < high:
            left, right = low, start
            pivot = a[start]
            while left < right:
                mid = left + ((right - left) >> 1)
                if cmp(pivot, a[mid]) < 0:
                    right = mid
                else:
                    left = mid + 1
            a[left + 1 : start + 1] = a[left:start]
            a[left] = pivot
            start += 1

    def count_and_make_run(self, low: int, high: int) -> int:
        a, cmp = self.a, self.cmp
        low_plus_one = low + 1
        if low_plus_one == high:
            return 1
        run_length = 2
        element_low = a[low]
        element_low_plus_one = a[low_plus_one]
        is_descending = cmp(element_low_plus_one, element_low) < 0
        previous = element_low_plus_one
        idx = low_plus_one + 1
        while idx < high:
            current = a[idx]
            order = cmp(current, previous)
            if is_descending:
                if order >= 0:
                    break
            elif order < 0:
                break
            previous = current
            run_length += 1
            idx += 1
        if is_descending:
            a[low : low + run_length] = a[low : low + run_length][::-1]
        return run_length

    # ------------------------------------------------------------ galloping

    def gallop_left(self, arr: list[Any], key: Any, base: int, length: int, hint: int) -> int:
        cmp = self.cmp
        last_ofs, offset = 0, 1
        if cmp(arr[base + hint], key) < 0:
            max_ofs = length - hint
            while offset < max_ofs:
                if cmp(arr[base + hint + offset], key) >= 0:
                    break
                last_ofs = offset
                offset = (offset << 1) + 1
            offset = min(offset, max_ofs)
            last_ofs += hint
            offset += hint
        else:
            max_ofs = hint + 1
            while offset < max_ofs:
                if cmp(arr[base + hint - offset], key) < 0:
                    break
                last_ofs = offset
                offset = (offset << 1) + 1
            offset = min(offset, max_ofs)
            last_ofs, offset = hint - offset, hint - last_ofs
        last_ofs += 1
        while last_ofs < offset:
            m = last_ofs + ((offset - last_ofs) >> 1)
            if cmp(arr[base + m], key) < 0:
                last_ofs = m + 1
            else:
                offset = m
        return offset

    def gallop_right(self, arr: list[Any], key: Any, base: int, length: int, hint: int) -> int:
        cmp = self.cmp
        last_ofs, offset = 0, 1
        if cmp(key, arr[base + hint]) < 0:
            max_ofs = hint + 1
            while offset < max_ofs:
                if cmp(key, arr[base + hint - offset]) >= 0:
                    break
                last_ofs = offset
                offset = (offset << 1) + 1
            offset = min(offset, max_ofs)
            last_ofs, offset = hint - offset, hint - last_ofs
        else:
            max_ofs = length - hint
            while offset < max_ofs:
                if cmp(key, arr[base + hint + offset]) < 0:
                    break
                last_ofs = offset
                offset = (offset << 1) + 1
            offset = min(offset, max_ofs)
            last_ofs += hint
            offset += hint
        last_ofs += 1
        while last_ofs < offset:
            m = last_ofs + ((offset - last_ofs) >> 1)
            if cmp(key, arr[base + m]) < 0:
                offset = m
            else:
                last_ofs = m + 1
        return offset

    # ------------------------------------------------------------ merging

    def merge_low(self, base_a: int, length_a: int, base_b: int, length_b: int) -> None:
        a, cmp = self.a, self.cmp
        temp = a[base_a : base_a + length_a]
        dest, cursor_temp, cursor_b = base_a, 0, base_b
        a[dest] = a[cursor_b]
        dest += 1
        cursor_b += 1

        def succeed() -> None:
            if length_a > 0:
                a[dest : dest + length_a] = temp[cursor_temp : cursor_temp + length_a]

        def copy_b() -> None:
            a[dest : dest + length_b] = a[cursor_b : cursor_b + length_b]
            a[dest + length_b] = temp[cursor_temp]

        length_b -= 1
        if length_b == 0:
            return succeed()
        if length_a == 1:
            return copy_b()
        min_gallop = self.min_gallop
        while True:
            wins_a = wins_b = 0
            while True:
                if cmp(a[cursor_b], temp[cursor_temp]) < 0:
                    a[dest] = a[cursor_b]
                    dest += 1
                    cursor_b += 1
                    wins_b += 1
                    length_b -= 1
                    wins_a = 0
                    if length_b == 0:
                        return succeed()
                    if wins_b >= min_gallop:
                        break
                else:
                    a[dest] = temp[cursor_temp]
                    dest += 1
                    cursor_temp += 1
                    wins_a += 1
                    length_a -= 1
                    wins_b = 0
                    if length_a == 1:
                        return copy_b()
                    if wins_a >= min_gallop:
                        break
            min_gallop += 1
            first = True
            while wins_a >= _MIN_GALLOP or wins_b >= _MIN_GALLOP or first:
                first = False
                min_gallop = max(1, min_gallop - 1)
                self.min_gallop = min_gallop
                wins_a = self.gallop_right(temp, a[cursor_b], cursor_temp, length_a, 0)
                if wins_a > 0:
                    a[dest : dest + wins_a] = temp[cursor_temp : cursor_temp + wins_a]
                    dest += wins_a
                    cursor_temp += wins_a
                    length_a -= wins_a
                    if length_a == 1:
                        return copy_b()
                    if length_a == 0:
                        return succeed()
                a[dest] = a[cursor_b]
                dest += 1
                cursor_b += 1
                length_b -= 1
                if length_b == 0:
                    return succeed()
                wins_b = self.gallop_left(a, temp[cursor_temp], cursor_b, length_b, 0)
                if wins_b > 0:
                    a[dest : dest + wins_b] = a[cursor_b : cursor_b + wins_b]
                    dest += wins_b
                    cursor_b += wins_b
                    length_b -= wins_b
                    if length_b == 0:
                        return succeed()
                a[dest] = temp[cursor_temp]
                dest += 1
                cursor_temp += 1
                length_a -= 1
                if length_a == 1:
                    return copy_b()
            min_gallop += 1
            self.min_gallop = min_gallop

    def merge_high(self, base_a: int, length_a: int, base_b: int, length_b: int) -> None:
        a, cmp = self.a, self.cmp
        temp = a[base_b : base_b + length_b]
        dest = base_b + length_b - 1
        cursor_temp = length_b - 1
        cursor_a = base_a + length_a - 1
        a[dest] = a[cursor_a]
        dest -= 1
        cursor_a -= 1

        def succeed() -> None:
            if length_b > 0:
                start = dest - (length_b - 1)
                a[start : start + length_b] = temp[0:length_b]

        def copy_a() -> None:
            d = dest - length_a
            c = cursor_a - length_a
            a[d + 1 : d + 1 + length_a] = a[c + 1 : c + 1 + length_a]
            a[d] = temp[cursor_temp]

        length_a -= 1
        if length_a == 0:
            return succeed()
        if length_b == 1:
            return copy_a()
        min_gallop = self.min_gallop
        while True:
            wins_a = wins_b = 0
            while True:
                if cmp(temp[cursor_temp], a[cursor_a]) < 0:
                    a[dest] = a[cursor_a]
                    dest -= 1
                    cursor_a -= 1
                    wins_a += 1
                    length_a -= 1
                    wins_b = 0
                    if length_a == 0:
                        return succeed()
                    if wins_a >= min_gallop:
                        break
                else:
                    a[dest] = temp[cursor_temp]
                    dest -= 1
                    cursor_temp -= 1
                    wins_b += 1
                    length_b -= 1
                    wins_a = 0
                    if length_b == 1:
                        return copy_a()
                    if wins_b >= min_gallop:
                        break
            min_gallop += 1
            first = True
            while wins_a >= _MIN_GALLOP or wins_b >= _MIN_GALLOP or first:
                first = False
                min_gallop = max(1, min_gallop - 1)
                self.min_gallop = min_gallop
                k = self.gallop_right(a, temp[cursor_temp], base_a, length_a, length_a - 1)
                wins_a = length_a - k
                if wins_a > 0:
                    dest -= wins_a
                    cursor_a -= wins_a
                    a[dest + 1 : dest + 1 + wins_a] = a[cursor_a + 1 : cursor_a + 1 + wins_a]
                    length_a -= wins_a
                    if length_a == 0:
                        return succeed()
                a[dest] = temp[cursor_temp]
                dest -= 1
                cursor_temp -= 1
                length_b -= 1
                if length_b == 1:
                    return copy_a()
                k = self.gallop_left(temp, a[cursor_a], 0, length_b, length_b - 1)
                wins_b = length_b - k
                if wins_b > 0:
                    dest -= wins_b
                    cursor_temp -= wins_b
                    a[dest + 1 : dest + 1 + wins_b] = temp[
                        cursor_temp + 1 : cursor_temp + 1 + wins_b
                    ]
                    length_b -= wins_b
                    if length_b == 1:
                        return copy_a()
                    if length_b == 0:
                        return succeed()
                a[dest] = a[cursor_a]
                dest -= 1
                cursor_a -= 1
                length_a -= 1
                if length_a == 0:
                    return succeed()
            min_gallop += 1
            self.min_gallop = min_gallop

    def merge_at(self, i: int) -> None:
        runs = self.runs
        base_a, length_a = runs[i]
        base_b, length_b = runs[i + 1]
        runs[i] = [base_a, length_a + length_b]
        del runs[i + 1]
        k = self.gallop_right(self.a, self.a[base_b], base_a, length_a, 0)
        base_a += k
        length_a -= k
        if length_a == 0:
            return
        length_b = self.gallop_left(
            self.a, self.a[base_a + length_a - 1], base_b, length_b, length_b - 1
        )
        if length_b == 0:
            return
        if length_a <= length_b:
            self.merge_low(base_a, length_a, base_b, length_b)
        else:
            self.merge_high(base_a, length_a, base_b, length_b)

    def _invariant(self, n: int) -> bool:
        if n < 2:
            return True
        r = self.runs
        return r[n - 2][1] > r[n - 1][1] + r[n][1]

    def merge_collapse(self) -> None:
        r = self.runs
        while len(r) > 1:
            n = len(r) - 2
            if not self._invariant(n + 1) or not self._invariant(n):
                if r[n - 1][1] < r[n + 1][1]:
                    n -= 1
                self.merge_at(n)
            elif r[n][1] <= r[n + 1][1]:
                self.merge_at(n)
            else:
                break

    def merge_force_collapse(self) -> None:
        r = self.runs
        while len(r) > 1:
            n = len(r) - 2
            if n > 0 and r[n - 1][1] < r[n + 1][1]:
                n -= 1
            self.merge_at(n)

    def run(self) -> None:
        length = len(self.a)
        if length < 2:
            return
        if length < _SHORT:
            # Short arrays: binary insertion over the whole array, no run detection.
            self.binary_insertion_sort(0, 0, length)
            return
        remaining = length
        low = 0
        min_run = _min_run_length(length)
        while remaining != 0:
            current = self.count_and_make_run(low, low + remaining)
            if current < min_run:
                forced = min(min_run, remaining)
                self.binary_insertion_sort(low, low + current, low + forced)
                current = forced
            self.runs.append([low, current])
            self.merge_collapse()
            low += current
            remaining -= current
        self.merge_force_collapse()


def js_sort[T](items: list[T], compare: Callable[[T, T], float]) -> list[T]:
    """A sorted copy of ``items``, in the order ``items.sort(compare)`` gives in Node."""
    out = list(items)
    _Sort(out, compare).run()
    return out
