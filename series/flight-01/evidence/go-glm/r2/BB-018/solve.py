"""Sample arithmetic progressions for a chart.

The progression is never materialized. It is carried as an exact
(start, step, count) triple; every slice rewrites that triple using the
same index normalization a Python sequence slice performs.
"""
import json
import sys
from fractions import Fraction
from math import ceil


def clamped(index, length, stride):
    """Clamp one explicit slice boundary the way a Python sequence does."""
    if index < 0:
        index += length
    if stride > 0:
        if index < 0:
            return 0
        return index if index < length else length
    if index < 0:
        return -1
    return index if index < length else length - 1


def apply_slice(start, step, count, begin, end, stride):
    """Apply one [begin, end, stride] slice; returns (start, step, count)."""
    if count == 0:
        return start, step, 0
    if stride > 0:
        first = 0 if begin is None else clamped(begin, count, stride)
        last = count if end is None else clamped(end, count, stride)
        if first >= last:
            return start + first * step, step * stride, 0
        taken = -(-(last - first) // stride)
    else:
        first = count - 1 if begin is None else clamped(begin, count, stride)
        last = -1 if end is None else clamped(end, count, stride)
        if first <= last:
            return start + first * step, step * stride, 0
        taken = -(-(first - last) // -stride)
    return start + first * step, step * stride, taken


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    # Terms are start + i*step for every i with i < (stop - start) / step,
    # which holds for a positive and for a negative step alike.
    count = max(0, ceil((stop - start) / step))
    for begin, end, stride in request["slices"]:
        start, step, count = apply_slice(start, step, count, begin, end, stride)
    values = []
    for position in request["at"]:
        where = position + count if position < 0 else position
        if 0 <= where < count:
            values.append(str(start + step * where))
        else:
            values.append(None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
