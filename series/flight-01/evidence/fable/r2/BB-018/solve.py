"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def resolve(begin, end, stride, n):
    """Mirror slice(begin, end, stride).indices(n) for integers of any size."""
    if stride is None:
        stride = 1
    if stride > 0:
        lower, upper = 0, n
        default_begin, default_end = lower, upper
    else:
        lower, upper = -1, n - 1
        default_begin, default_end = upper, lower

    def clamp(index, default):
        if index is None:
            return default
        if index < 0:
            return max(index + n, lower)
        return min(index, upper)

    return clamp(begin, default_begin), clamp(end, default_end), stride


def span(first, last, stride):
    """Length of range(first, last, stride) without building it."""
    if stride > 0:
        return (last - first + stride - 1) // stride if first < last else 0
    return (first - last - stride - 1) // -stride if first > last else 0


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = size(start, stop, step)
    for begin, end, stride in request["slices"]:
        first, last, stride = resolve(begin, end, stride, n)
        n = span(first, last, stride)
        start += first * step
        step *= stride

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
