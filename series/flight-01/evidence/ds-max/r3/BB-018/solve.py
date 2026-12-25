"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def initial_count(start, stop, step):
    return max(0, ceil((stop - start) / step))


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = initial_count(start, stop, step)
    first = start
    delta = step

    for begin, end, stride in request["slices"]:
        step_slice = 1 if stride is None else stride
        a, b, c = slice(begin, end, step_slice).indices(n)
        first = first + a * delta
        delta = delta * c
        n = len(range(a, b, c))

    values = []
    for at in request["at"]:
        pos = at + n if at < 0 else at
        if 0 <= pos < n:
            values.append(str(first + delta * pos))
        else:
            values.append(None)

    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
