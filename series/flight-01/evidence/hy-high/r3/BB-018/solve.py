"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = size(start, stop, step)
    for begin, end, stride in request["slices"]:
        b, e, k = slice(begin, end, stride).indices(n)
        start = start + b * step
        step = step * k
        n = max(0, ceil(Fraction(e - b, k)))

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + pos * step) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
