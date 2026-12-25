"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    if step > 0:
        return max(0, ceil((stop - start) / step))
    return max(0, ceil((start - stop) / -step))


def normalize_index(value, length, default, lower, upper):
    if value is None:
        return default
    if value < 0:
        value += length
    return min(max(value, lower), upper)


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = size(start, stop, step)
    for left, right, stride in request["slices"]:
        if stride > 0:
            first = normalize_index(left, count, 0, 0, count)
            last = normalize_index(right, count, count, 0, count)
            next_count = max(0, (last - first + stride - 1) // stride)
        else:
            first = normalize_index(left, count, count - 1, -1, count - 1)
            last = normalize_index(right, count, -1, -1, count - 1)
            width = -stride
            next_count = max(0, (first - last + width - 1) // width)
        start = start + step * first
        step *= stride
        count = next_count
        stop = start + step * count

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += count
        values.append(str(start + step * pos) if 0 <= pos < count else None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
