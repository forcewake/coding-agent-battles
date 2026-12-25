"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = max(0, ceil((stop - start) / step))
    positions = range(count)
    for begin, end, stride in request["slices"]:
        positions = positions[begin:end:stride]

    # range slicing and indexing support lengths larger than sys.maxsize.
    # Compute the length directly because len() has a platform limit.
    count = max(0, -((positions.start - positions.stop) // positions.step))
    values = []
    for pos in request["at"]:
        if -count <= pos < count:
            values.append(str(start + step * positions[pos]))
        else:
            values.append(None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
