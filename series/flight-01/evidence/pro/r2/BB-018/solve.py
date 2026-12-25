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
        stride = 1 if stride is None else stride
        neg = stride < 0

        def norm(index, default):
            if index is None:
                return default
            if index < 0:
                index += n
                if index < 0:
                    return -1 if neg else 0
            if index >= n:
                return n - 1 if neg else n
            return index

        new_left = norm(left, n - 1 if neg else 0)
        new_right = norm(right, -1 if neg else n)
        start, stop = start + new_left * step, start + new_right * step
        step *= stride

    n = size(start, stop, step)
    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
