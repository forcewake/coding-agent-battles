"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def adjust(idx, n, negative_stride):
    """Clamp one slice endpoint exactly like Python's slice.indices."""
    if idx < 0:
        idx += n
        if idx < 0:
            idx = -1 if negative_stride else 0
    elif idx >= n:
        idx = n - 1 if negative_stride else n
    return idx


def apply_slice(value0, step, n, begin, end, stride):
    """Slice the progression (value0 + i*step for 0 <= i < n) like a list."""
    if stride is None:
        stride = 1
    if stride > 0:
        b = 0 if begin is None else adjust(begin, n, False)
        e = n if end is None else adjust(end, n, False)
        new_n = (e - b - 1) // stride + 1 if b < e else 0
    else:
        b = n - 1 if begin is None else adjust(begin, n, True)
        e = -1 if end is None else adjust(end, n, True)
        new_n = (b - e - 1) // (-stride) + 1 if b > e else 0
    first = b if new_n else 0
    return value0 + step * first, step * stride, new_n


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = max(0, ceil((stop - start) / step))
    value0 = start
    for begin, end, stride in request["slices"]:
        value0, step, n = apply_slice(value0, step, n, begin, end, stride)
    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(value0 + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
