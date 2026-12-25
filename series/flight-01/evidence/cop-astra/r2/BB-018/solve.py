"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    # Unlike len(range(...)), this also handles counts larger than sys.maxsize.
    return max(0, ceil(Fraction(stop - start, step)))


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    indices = range(size(start, stop, step))
    for bounds in request["slices"]:
        indices = indices[slice(*bounds)]

    n = size(indices.start, indices.stop, indices.step)
    values = [
        str(start + step * indices[pos]) if -n <= pos < n else None
        for pos in request["at"]
    ]
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
