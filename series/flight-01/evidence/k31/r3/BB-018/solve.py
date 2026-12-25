"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def adjust_index(index, length, stride, default):
    if index is None:
        return default
    if index < 0:
        index += length
    if index < 0:
        return -1 if stride < 0 else 0
    if index >= length:
        return length - 1 if stride < 0 else length
    return index


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    length = size(start, stop, step)

    for left, right, stride in request["slices"]:
        stride = 1 if stride is None else stride
        if stride > 0:
            first = adjust_index(left, length, stride, 0)
            last = adjust_index(right, length, stride, length)
            sliced_length = (last - first - 1) // stride + 1 if first < last else 0
        else:
            first = adjust_index(left, length, stride, length - 1)
            last = adjust_index(right, length, stride, -1)
            sliced_length = (first - last - 1) // (-stride) + 1 if first > last else 0
        start += step * first
        step *= stride
        length = sliced_length

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += length
        values.append(str(start + step * pos) if 0 <= pos < length else None)
    return {"count": length, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
