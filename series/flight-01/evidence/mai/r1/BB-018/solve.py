"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    if (step > 0 and start >= stop) or (step < 0 and start <= stop):
        return 0
    return max(0, ceil((stop - start) / step))


def slice_length(n, begin, end, stride):
    if stride > 0:
        lower = 0 if begin is None else begin
        upper = n if end is None else end
        if begin is not None and lower < 0:
            lower += n
        if end is not None and upper < 0:
            upper += n
        lower = min(n, max(0, lower))
        upper = min(n, max(0, upper))
        return lower, upper, max(0, (upper - lower + stride - 1) // stride)

    lower = n - 1 if begin is None else begin
    upper = -1 if end is None else end
    if begin is not None and lower < 0:
        lower += n
    if end is not None and upper < 0:
        upper += n
    lower = min(n - 1, max(-1, lower))
    upper = min(n - 1, max(-1, upper))
    distance = -stride
    return lower, upper, max(0, (lower - upper + distance - 1) // distance)


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = size(start, stop, step)
    for begin, end, stride in request["slices"]:
        first, _, count = slice_length(count, begin, end, stride)
        start += step * first
        step *= stride

    values = []
    for position in request["at"]:
        if position < 0:
            position += count
        values.append(str(start + step * position) if 0 <= position < count else None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
