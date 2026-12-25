"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = max(0, ceil((stop - start) / step))
    for bounds in request["slices"]:
        left, right, stride = slice(*bounds).indices(count)
        count = max(0, -((left - right) // stride))
        start += left * step
        step *= stride

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += count
        values.append(str(start + pos * step) if 0 <= pos < count else None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
