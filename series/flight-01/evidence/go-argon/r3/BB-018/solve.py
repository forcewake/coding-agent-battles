"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction


def initial_size(start: Fraction, stop: Fraction, step: Fraction) -> int:
    q = (stop - start) / step
    if q <= 0:
        return 0
    return (q.numerator - 1) // q.denominator + 1


def adjust_slice(
    n: int, begin: int | None, end: int | None, stride: int | None
) -> tuple[int, int, int]:
    s = 1 if stride is None else stride
    if n == 0:
        return 0, s, 0
    if s > 0:
        if begin is None:
            i = 0
        else:
            i = begin + n if begin < 0 else begin
            if i < 0:
                i = 0
            elif i > n:
                i = n
        if end is None:
            j = n
        else:
            j = end + n if end < 0 else end
            if j < 0:
                j = 0
            elif j > n:
                j = n
        if i >= j:
            return 0, s, 0
        return i, s, (j - i - 1) // s + 1

    if begin is None:
        i = n - 1
    else:
        i = begin + n if begin < 0 else begin
        if i < 0:
            i = -1
        elif i >= n:
            i = n - 1
    if end is None:
        j = -1
    else:
        j = end + n if end < 0 else end
        if j < 0:
            j = -1
        elif j >= n:
            j = n - 1
    if i <= j:
        return 0, s, 0
    return i, s, (i - j - 1) // (-s) + 1


def sample(request: dict) -> dict:
    first, stop, step = map(Fraction, request["range"])
    n = initial_size(first, stop, step)

    for begin, end, stride in request["slices"]:
        if n == 0:
            break
        offset, s, n = adjust_slice(n, begin, end, stride)
        first = first + offset * step
        step = step * s

    values = []
    for pos in request["at"]:
        idx = pos + n if pos < 0 else pos
        values.append(str(first + step * idx) if 0 <= idx < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
