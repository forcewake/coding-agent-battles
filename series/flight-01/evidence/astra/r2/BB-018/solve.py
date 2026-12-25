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
        # Exact ceiling division works for either sign of stride, even
        # when the length is too large for len(range(...)).
        count = max(0, -((left - right) // stride))
        if not count:
            break
        start += left * step
        if count > 1:
            step *= stride

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += count
        values.append(str(start + step * pos) if 0 <= pos < count else None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
