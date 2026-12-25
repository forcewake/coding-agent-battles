"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def adjust_index(index, n, step_sign):
    if step_sign > 0:
        if index is None:
            return 0
        i = index if index >= 0 else index + n
        return 0 if i < 0 else (n if i > n else i)
    else:
        upper = n - 1
        if index is None:
            return upper
        i = index if index >= 0 else index + n
        return -1 if i < 0 else (upper if i > upper else i)


def adjust_stop(index, n, step_sign):
    if step_sign > 0:
        if index is None:
            return n
        i = index if index >= 0 else index + n
        return 0 if i < 0 else (n if i > n else i)
    else:
        if index is None:
            return -1
        upper = n - 1
        i = index if index >= 0 else index + n
        return -1 if i < 0 else (upper if i > upper else i)


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = size(start, stop, step)

    for left, right, stride in request["slices"]:
        st = 1 if stride is None else stride
        i0 = adjust_index(left, n, 1 if st > 0 else -1)
        i1 = adjust_stop(right, n, 1 if st > 0 else -1)
        m = max(0, -((i0 - i1) // st))
        start = start + i0 * step
        step = step * st
        n = m

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
