"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def count_values(start, stop, step):
    """Number of terms start + k*step satisfying the stop bound."""
    if step > 0:
        diff = stop - start
    else:
        diff = start - stop
        step = -step
    return max(0, ceil(diff / step))


def adjust(index, n, default, step_sign):
    if index is None:
        return default
    index += n if index < 0 else 0
    if step_sign > 0:
        return min(max(index, 0), n)
    return min(max(index, -1), n - 1)


def sample(request):
    first, stop, step = map(Fraction, request["range"])
    n = count_values(first, stop, step)
    current = first
    delta = step

    for left, right, stride in request["slices"]:
        if stride > 0:
            begin = adjust(left, n, 0, 1)
            end = adjust(right, n, n, 1)
            n = max(0, ceil((end - begin) / stride))
        else:
            begin = adjust(left, n, n - 1, -1)
            end = adjust(right, n, -1, -1)
            n = max(0, ceil((begin - end) / (-stride)))
        current = current + begin * delta
        delta = delta * stride

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(current + delta * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
