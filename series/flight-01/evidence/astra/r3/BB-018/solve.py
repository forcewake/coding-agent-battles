"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction


def size(start, stop, step):
    # Ceiling division also works for negative steps and arbitrary-size integers.
    return max(0, -((start - stop) // step))


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    indices = range(size(start, stop, step))
    for left, right, stride in request["slices"]:
        indices = indices[left:right:stride]

    # len(range(...)) can overflow for lengths larger than sys.maxsize.
    n = size(indices.start, indices.stop, indices.step)
    values = []
    for pos in request["at"]:
        if -n <= pos < n:
            values.append(str(start + step * indices[pos]))
        else:
            values.append(None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
