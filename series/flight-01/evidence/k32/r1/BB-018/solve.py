"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def apply_slice(start, step, n, left, right, stride):
    stride = 1 if stride is None else stride
    if stride > 0:
        lo = 0 if left is None else left + n
        if left is not None and left >= 0:
            lo = left
        if lo < 0:
            lo = 0
        if lo > n:
            lo = n

        hi = n if right is None else right + n
        if right is not None and right >= 0:
            hi = right
        if hi < 0:
            hi = 0
        if hi > n:
            hi = n

        if lo < hi:
            count = (hi - lo - 1) // stride + 1
        else:
            count = 0
    else:
        back = -stride
        if left is None:
            lo = n - 1
        elif left < 0:
            lo = left + n
            if lo < 0:
                lo = -1
        else:
            lo = left if left < n else n - 1

        if right is None:
            hi = -1
        elif right < 0:
            hi = right + n
            if hi < 0:
                hi = -1
        else:
            hi = right if right < n else n - 1

        if lo > hi:
            count = (lo - hi - 1) // back + 1
        else:
            count = 0

    return start + lo * step, step * stride, count


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = size(start, stop, step)
    for left, right, stride in request["slices"]:
        start, step, n = apply_slice(start, step, n, left, right, stride)

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
