"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction


def size(start, stop, step):
    # Exact ceiling division for both Fraction values and integer indices.
    return max(0, -((start - stop) // step))


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = size(start, stop, step)
    for bounds in request["slices"]:
        if count == 0:
            break
        first, limit, stride = slice(*bounds).indices(count)
        count = size(first, limit, stride)
        start += first * step
        step *= stride

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += count
        values.append(str(start + step * pos) if 0 <= pos < count else None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
