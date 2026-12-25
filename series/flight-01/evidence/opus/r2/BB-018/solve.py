"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = max(0, ceil((stop - start) / step))

    # The current sequence is elements first, first + stride, ... (n of them)
    # of the original progression.
    first, stride = 0, 1
    for begin, end, by in request["slices"]:
        low, high, by = slice(begin, end, by).indices(n)
        # len(range(...)) overflows on huge sequences, so count directly.
        n = max(0, -((low - high) // by))
        first += low * stride
        stride *= by

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        inside = 0 <= pos < n
        values.append(str(start + step * (first + stride * pos)) if inside else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
