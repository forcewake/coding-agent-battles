"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil

# Counts and positions can be far longer than the default int <-> str limit.
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)


def clamp(index, n, low, high):
    """Resolve one slice bound the way slice.indices does."""
    if index < 0:
        return max(index + n, low)
    return min(index, high)


def cut(n, begin, end, stride):
    """Return (first index, stride, length) of a slice of n elements."""
    if stride is None:
        stride = 1
    if stride > 0:
        low, high = 0, n
        first = low if begin is None else clamp(begin, n, low, high)
        last = high if end is None else clamp(end, n, low, high)
        count = -((first - last) // stride)
    else:
        low, high = -1, n - 1
        first = high if begin is None else clamp(begin, n, low, high)
        last = low if end is None else clamp(end, n, low, high)
        count = -((last - first) // -stride)
    return first, stride, max(0, count)


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    # The sequence is start + step * i for 0 <= i < n.
    n = max(0, ceil((stop - start) / step))
    for begin, end, stride in request["slices"]:
        first, stride, n = cut(n, begin, end, stride)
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
