"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil(Fraction(stop - start, step)))


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = size(start, stop, step)
    for bounds in request["slices"]:
        left, right, stride = slice(*bounds).indices(n)
        n = size(left, right, stride)
        start += left * step
        step *= stride

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
