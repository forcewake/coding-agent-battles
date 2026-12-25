"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    for left, right, stride in request["slices"]:
        n = size(start, stop, step)

        def boundary(index, default):
            if index is None:
                return default
            if index < 0:
                index += n
            if index >= n:
                return stop
            return start + max(index, 0) * step

        start, stop = boundary(left, start), boundary(right, stop)
        step *= stride or 1

    n = size(start, stop, step)
    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
