"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = max(0, ceil((stop - start) / step))
    # The sequence is start + step * i for 0 <= i < n.
    for left, right, stride in request["slices"]:
        first, last, stride = slice(left, right, stride).indices(n)
        # Ceiling division; len(range(...)) would overflow on huge sequences.
        n = max(0, -((first - last) // stride))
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
