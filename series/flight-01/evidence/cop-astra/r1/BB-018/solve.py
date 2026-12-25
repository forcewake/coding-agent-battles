"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    indices = range(max(0, ceil((stop - start) / step)))
    for bounds in request["slices"]:
        indices = indices[slice(*bounds)]

    # len(range(...)) can overflow even though range supports large indices.
    count = max(0, -((indices.start - indices.stop) // indices.step))
    values = []
    for pos in request["at"]:
        if -count <= pos < count:
            values.append(str(start + step * indices[pos]))
        else:
            values.append(None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
