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
        s = stride if stride is not None else 1
        n = size(start, stop, step)
        # Clamp slice bounds exactly like CPython's PySlice_AdjustIndices.
        if left is None:
            first = n - 1 if s < 0 else 0
        else:
            first = left
            if first < 0:
                first += n
                if first < 0:
                    first = -1 if s < 0 else 0
            elif first >= n:
                first = n - 1 if s < 0 else n
        if right is None:
            last = -1 if s < 0 else n
        else:
            last = right
            if last < 0:
                last += n
                if last < 0:
                    last = -1 if s < 0 else 0
            elif last >= n:
                last = n - 1 if s < 0 else n
        count = len(range(first, last, s))
        start, stop = start + first * step, start + (first + count * s) * step
        step *= s

    n = size(start, stop, step)
    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
