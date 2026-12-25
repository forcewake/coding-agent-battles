"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def slice_position(begin, end, stride, length):
    """Return the normalized first index and resulting length of a slice."""
    if stride > 0:
        if begin is None:
            first = 0
        else:
            first = begin
            if first < 0:
                first += length
            if first < 0:
                first = 0
            elif first > length:
                first = length

        if end is None:
            last = length
        else:
            last = end
            if last < 0:
                last += length
            if last < 0:
                last = 0
            elif last > length:
                last = length

        if last > first:
            count = (last - first + stride - 1) // stride
        else:
            count = 0
    else:
        if begin is None:
            first = length - 1
        else:
            first = begin
            if first < 0:
                first += length
            if first < -1:
                first = -1
            elif first >= length:
                first = length - 1

        if end is None:
            last = -1
        else:
            last = end
            if last < 0:
                last += length
            if last < -1:
                last = -1
            elif last >= length:
                last = length - 1

        if first > last:
            distance = -stride
            count = (first - last + distance - 1) // distance
        else:
            count = 0
    return first, count


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    length = size(start, stop, step)
    for begin, end, stride in request["slices"]:
        if stride is None:
            stride = 1
        first, new_length = slice_position(begin, end, stride, length)
        start = start + first * step
        step = step * stride
        length = new_length

    values = []
    for pos in request["at"]:
        index = pos + length if pos < 0 else pos
        if 0 <= index < length:
            values.append(str(start + step * index))
        else:
            values.append(None)
    return {"count": length, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
