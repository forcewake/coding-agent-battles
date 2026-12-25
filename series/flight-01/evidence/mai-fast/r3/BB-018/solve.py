"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def slice_indices(n, left, right, stride):
    if stride > 0:
        start = 0 if left is None else left
        stop = n if right is None else right

        if start < 0:
            start += n
        if start < 0:
            start = 0
        elif start > n:
            start = n

        if stop < 0:
            stop += n
        if stop < 0:
            stop = 0
        elif stop > n:
            stop = n
    else:
        start = n - 1 if left is None else left

        if start < 0:
            start += n
        if start < 0:
            start = -1
        elif start >= n:
            start = n - 1

        if right is None:
            stop = -1
        else:
            stop = right
            if stop < 0:
                stop += n
            if stop < 0:
                stop = -1
            elif stop >= n:
                stop = n - 1

    length = max(0, -((- (stop - start)) // stride))
    return start, stop, length


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = size(start, stop, step)

    for left, right, stride in request["slices"]:
        sliced_start, _, sliced_length = slice_indices(n, left, right, stride)
        start += sliced_start * step
        step *= stride
        n = sliced_length

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
