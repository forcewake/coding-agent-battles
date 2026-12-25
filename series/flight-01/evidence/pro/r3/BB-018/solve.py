"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    start, stop = start, start + size(start, stop, step) * step
    for left, right, stride in request["slices"]:
        n = size(start, stop, step)
        stride = stride if stride is not None else 1
        if stride < 0:
            def clamp(index, default):
                if index is None:
                    return default
                if index < 0:
                    index += n
                return min(max(index, -1), n - 1)

            lo = clamp(left, n - 1)
            hi = clamp(right, -1)
            count = max(0, (lo - hi - 1) // (-stride) + 1)
            old_step = step
            start = start + lo * old_step
            stop = start + count * stride * old_step
            step = old_step * stride
        else:
            def boundary(index, default):
                if index is None:
                    return default
                if index < 0:
                    index += n
                return start + min(max(index, 0), n) * step

            lo = boundary(left, start)
            hi = boundary(right, stop)
            step = step * stride
            count = max(0, ceil((hi - lo) / step))
            start = lo
            stop = start + count * step

    n = size(start, stop, step)
    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
