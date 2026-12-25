"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    # The progression is (first value, step, length); it is never materialized.
    n = max(0, ceil((stop - start) / step))
    for left, right, stride in request["slices"]:
        # slice.indices applies Python's own rules and accepts big integers.
        begin, end, stride = slice(left, right, stride).indices(n)
        # len(range(...)) overflows for huge ranges, so count by hand.
        span = end - begin if stride > 0 else begin - end
        count = max(0, (span + abs(stride) - 1) // abs(stride))
        if count:
            start += step * begin
        # The step only matters with two or more elements; don't let it grow.
        step = step * stride if count > 1 else Fraction(1)
        n = count

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
