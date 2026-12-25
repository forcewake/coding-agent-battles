"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def progression_length(start, stop, step):
    return max(0, ceil((stop - start) / step))


def normalize_slice(left, right, stride, length):
    factor = 1 if stride is None else stride

    if factor > 0:
        if left is None:
            first = 0
        else:
            first = left
            if first < 0:
                first += length
                if first < 0:
                    first = 0
            elif first >= length:
                first = length

        if right is None:
            boundary = length
        else:
            boundary = right
            if boundary < 0:
                boundary += length
                if boundary < 0:
                    boundary = 0
            elif boundary >= length:
                boundary = length

        if first >= boundary:
            return 0, 0, factor
        count = (boundary - first + factor - 1) // factor
        return first, count, factor

    jump = -factor
    if left is None:
        first = length - 1
    else:
        first = left
        if first < 0:
            first += length
            if first < 0:
                first = -1
        elif first >= length:
            first = length - 1

    if right is None:
        boundary = -1
    else:
        boundary = right
        if boundary < 0:
            boundary += length
            if boundary < 0:
                boundary = -1
        elif boundary >= length:
            boundary = length - 1

    if first <= boundary:
        return 0, 0, factor
    count = (first - boundary + jump - 1) // jump
    return first, count, factor


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    length = progression_length(start, stop, step)

    for left, right, stride in request["slices"]:
        if length == 0:
            continue
        first, count, factor = normalize_slice(left, right, stride, length)
        if count:
            start = start + step * first
        else:
            start = Fraction(0)
        step *= factor
        length = count

    values = []
    for position in request["at"]:
        index = position + length if position < 0 else position
        if 0 <= index < length:
            values.append(str(start + step * index))
        else:
            values.append(None)
    return {"count": length, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
