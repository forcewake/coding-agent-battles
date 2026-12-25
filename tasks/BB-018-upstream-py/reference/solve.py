"""Keep a compact view of indices into the original progression."""
import json
import sys
from fractions import Fraction
from math import ceil


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    positions = range(ceil((stop - start) / step))
    for triple in request["slices"]:
        positions = positions[slice(*triple)]

    # len(range(...)) can overflow even though range indexing still works.
    distance = positions.stop - positions.start
    count = max(0, -(distance // -positions.step))
    values = []
    for i in request["at"]:
        try:
            values.append(str(start + step * positions[i]))
        except IndexError:
            values.append(None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
