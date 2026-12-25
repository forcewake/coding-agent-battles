"""Account for omitted bounds when traversing in reverse."""
import json
import sys
from fractions import Fraction
from math import ceil


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = max(0, ceil((stop - start) / step))
    for left, right, stride in request["slices"]:
        stride = stride or 1

        def bound(index, default):
            if index is None:
                return default
            return max(0, n + index) if index < 0 else min(n, index)

        a = bound(left, 0 if stride > 0 else n - 1)
        b = bound(right, n if stride > 0 else -1)
        start += step * a
        step *= stride
        n = max(0, ceil(Fraction(b - a, stride)))

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
