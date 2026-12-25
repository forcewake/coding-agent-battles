"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def apply_slice(first, difference, length, begin, end, stride):
    if stride > 0:
        start = 0 if begin is None else begin
        if start < 0:
            start += length
        start = min(max(start, 0), length)

        stop = length if end is None else end
        if stop < 0:
            stop += length
        stop = min(max(stop, 0), length)
    else:
        start = length - 1 if begin is None else begin
        if begin is not None and start < 0:
            start += length
        start = min(max(start, -1), length - 1)

        stop = -1 if end is None else end
        if end is not None and stop < 0:
            stop += length
        stop = min(max(stop, -1), length - 1)

    count = max(0, -((start - stop) // stride))
    return first + difference * start, difference * stride, count


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    first = start
    difference = step
    count = size(start, stop, step)

    for left, right, stride in request["slices"]:
        first, difference, count = apply_slice(
            first, difference, count, left, right, stride
        )

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += count
        values.append(str(first + difference * pos) if 0 <= pos < count else None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
