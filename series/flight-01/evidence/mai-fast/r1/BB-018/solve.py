"""Sample arithmetic progressions for a chart."""

import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    distance = (stop - start) / step
    return max(0, ceil(distance))


def positive_index(index, n):
    if index is None:
        return None
    if index < 0:
        index += n
    if index < 0:
        return 0
    if index > n:
        return n
    return index


def negative_index(index, n, default):
    if index is None:
        return default
    if index < 0:
        index += n
    if index < 0:
        return -1
    if index >= n:
        return n - 1
    return index


def slice_length(start, stop, stride):
    if stride > 0:
        if stop <= start:
            return 0
        distance = stop - start
        return (distance + stride - 1) // stride
    magnitude = -stride
    if start <= stop:
        return 0
    distance = start - stop
    return (distance + magnitude - 1) // magnitude


def sample(request):
    first = Fraction(request["range"][0])
    stop = Fraction(request["range"][1])
    step = Fraction(request["range"][2])
    length = size(first, stop, step)

    for begin, end, stride in request["slices"]:
        if stride > 0:
            start = 0 if begin is None else positive_index(begin, length)
            stop = length if end is None else positive_index(end, length)
        else:
            start = length - 1 if begin is None else negative_index(begin, length, length - 1)
            stop = -1 if end is None else negative_index(end, length, -1)

        length = slice_length(start, stop, stride)
        first = first + (start if start >= 0 else 0) * step
        step *= stride

    values = []
    for position in request["at"]:
        if position < 0:
            position += length
        if 0 <= position < length:
            values.append(str(first + step * position))
        else:
            values.append(None)

    return {"count": length, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
