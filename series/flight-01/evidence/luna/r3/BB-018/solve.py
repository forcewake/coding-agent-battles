"""Sample arithmetic progressions for a chart without expanding them."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    if step > 0:
        return max(0, ceil((stop - start) / step))
    return max(0, ceil((start - stop) / -step))


def slice_length(first, last, stride):
    if stride > 0:
        return max(0, (last - first + stride - 1) // stride)
    width = -stride
    return max(0, (first - last + width - 1) // width)


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = size(start, stop, step)

    for left, right, stride in request["slices"]:
        first, last, stride = slice(left, right, stride).indices(count)
        count = slice_length(first, last, stride)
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
