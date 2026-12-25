"""Sample arithmetic progressions for a chart without enumeration."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def positive_slice_index(index, length, default, is_stop):
    if index is None:
        return default
    if index < 0:
        index += length
    if index < 0:
        return 0
    if index > length:
        return length
    return index


def negative_slice_start(index, length):
    if index is None:
        return length - 1
    if index < 0:
        index += length
    if index < 0:
        return -1
    if index >= length:
        return length - 1
    return index


def negative_slice_stop(index, length):
    if index is None:
        return -1
    if index < 0:
        index += length
    if index < 0:
        return -1
    if index >= length:
        return length - 1
    return index


def slice_length(start, stop, stride):
    if stride > 0:
        if stop <= start:
            return 0
        return (stop - start - 1) // stride + 1
    distance = -stride
    if start <= stop:
        return 0
    return (start - stop - 1) // distance + 1


def sample(request):
    start, stop, step = map(Fraction, request["range"])

    for left, right, stride in request["slices"]:
        length = size(start, stop, step)

        if stride > 0:
            sliced_start = positive_slice_index(left, length, 0, False)
            sliced_stop = positive_slice_index(right, length, length, True)
        else:
            sliced_start = negative_slice_start(left, length)
            sliced_stop = negative_slice_stop(right, length)

        count = slice_length(sliced_start, sliced_stop, stride)
        start = start + sliced_start * step
        step *= stride
        stop = start + count * step

    count = size(start, stop, step)
    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += count
        values.append(str(start + step * pos) if 0 <= pos < count else None)

    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
