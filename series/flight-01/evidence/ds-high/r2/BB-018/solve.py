"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def apply_slice(start, step, n, left, right, stride):
    if stride is None:
        stride = 1
    if stride > 0:
        if left is None:
            first = 0
        else:
            first = left
            if first < 0:
                first += n
            if first < 0:
                first = 0
            elif first > n:
                first = n
        if right is None:
            last = n
        else:
            last = right
            if last < 0:
                last += n
            if last < 0:
                last = 0
            elif last > n:
                last = n
        if first >= last:
            return start, step * stride, 0
        count = (last - first + stride - 1) // stride
        return start + first * step, step * stride, count

    if left is None:
        first = n - 1
    else:
        first = left
        if first < 0:
            first += n
        if first < 0:
            first = -1
        elif first >= n:
            first = n - 1
    if right is None:
        last = -1
    else:
        last = right
        if last < 0:
            last += n
        if last < 0:
            last = -1
        elif last >= n:
            last = n - 1
    if first <= last:
        return start, step * stride, 0
    count = (first - last + (-stride) - 1) // (-stride)
    return start + first * step, step * stride, count


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = size(start, stop, step)
    for left, right, stride in request["slices"]:
        start, step, count = apply_slice(start, step, count, left, right, stride)

    values = []
    for pos in request["at"]:
        index = pos + count if pos < 0 else pos
        if 0 <= index < count:
            values.append(str(start + step * index))
        else:
            values.append(None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
