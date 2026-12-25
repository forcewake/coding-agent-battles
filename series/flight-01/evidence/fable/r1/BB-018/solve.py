"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil

if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)  # counts and values may be arbitrarily long


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def resolve(begin, end, stride, n):
    """Mirror slice(begin, end, stride).indices(n), plus the resulting length."""
    if stride > 0:
        lower, upper = 0, n
        first_default, last_default = lower, upper
    else:
        lower, upper = -1, n - 1
        first_default, last_default = upper, lower

    def clamp(index, default):
        if index is None:
            return default
        if index < 0:
            return max(index + n, lower)
        return min(index, upper)

    first, last = clamp(begin, first_default), clamp(end, last_default)
    if stride > 0:
        count = (last - first + stride - 1) // stride
    else:
        count = (first - last - stride - 1) // -stride
    return first, max(0, count)


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = size(start, stop, step)
    # The sequence is always start, start + step, ... with exactly n elements.
    for begin, end, stride in request["slices"]:
        if stride is None:
            stride = 1
        first, n = resolve(begin, end, stride, n)
        start += first * step
        step *= stride

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(Fraction(start + step * pos)) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
