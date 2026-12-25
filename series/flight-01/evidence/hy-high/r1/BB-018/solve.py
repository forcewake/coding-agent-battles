"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def count_steps(distance, stride):
    """Number of nonnegative k with k * stride < distance (stride > 0)."""
    if distance <= 0:
        return 0
    return ceil(distance / stride)


def apply_slice(start, step, n, triple):
    left, right, stride = triple
    stride = 1 if stride is None else stride
    if stride > 0:
        if left is None:
            first = 0
        else:
            first = left + n if left < 0 else left
            first = min(max(first, 0), n)
        if right is None:
            last = n
        else:
            last = right + n if right < 0 else right
            last = min(max(last, 0), n)
        m = count_steps(last - first, stride)
    else:
        if left is None:
            first = n - 1
        else:
            first = left + n if left < 0 else left
            first = min(max(first, -1), n - 1)
        if right is None:
            last = -1
        else:
            last = right + n if right < 0 else right
            last = min(max(last, -1), n - 1)
        m = count_steps(first - last, -stride)
    return start + first * step, step * stride, m


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = count_steps(stop - start, step) if step > 0 else count_steps(start - stop, -step)
    for triple in request["slices"]:
        start, step, n = apply_slice(start, step, n, triple)
    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
