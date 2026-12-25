"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def sample(request):
    first, stop, step = map(Fraction, request["range"])
    # The sequence is first + step * i for 0 <= i < n. len(range(...)) would
    # overflow on huge sizes, so the length is tracked as a plain integer.
    n = size(first, stop, step)
    for left, right, stride in request["slices"]:
        begin, end, stride = slice(left, right, stride).indices(n)
        direction = 1 if stride > 0 else -1
        n = max(0, (end - begin + stride - direction) // stride)
        first += step * begin
        step *= stride

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(first + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    # Exact values may be longer than Python's default int/str conversion limit.
    sys.set_int_max_str_digits(0)
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
