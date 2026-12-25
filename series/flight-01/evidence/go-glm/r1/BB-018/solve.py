"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def length(start, stop, step):
    """Number of terms start + k*step that stay strictly inside (stop, start]."""
    return max(0, ceil((stop - start) / step))


def slice_indices(n, begin, end, stride):
    """The resolved (first, last) index pair of slice(begin, end, stride) for length n."""
    if stride > 0:
        first = 0 if begin is None else begin
        last = n if end is None else end
        if begin is not None and first < 0:
            first += n
        first = min(max(first, 0), n)
        if end is not None and last < 0:
            last += n
        last = min(max(last, 0), n)
    else:
        first = n - 1 if begin is None else begin
        last = -1 if end is None else end
        if begin is not None and first < 0:
            first += n
        first = min(max(first, -1), n - 1)
        if end is not None and last < 0:
            last += n
        last = min(max(last, -1), n - 1)
    return first, last


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    for begin, end, stride in request["slices"]:
        n = length(start, stop, step)
        stride = 1 if stride is None else stride
        first, last = slice_indices(n, begin, end, stride)
        start, stop = start + step * first, start + step * last
        step *= stride
    n = length(start, stop, step)
    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
