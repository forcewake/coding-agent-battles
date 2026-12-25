"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def length_of(start, stop, step):
    return max(0, ceil((stop - start) / step))


def apply_slice(start, step, count, left, right, stride):
    st = 1 if stride is None else stride
    if st > 0:
        if left is None:
            begin = 0
        else:
            begin = left + count if left < 0 else left
            if begin < 0:
                begin = 0
            elif begin > count:
                begin = count
        if right is None:
            end = count
        else:
            end = right + count if right < 0 else right
            if end < 0:
                end = 0
            elif end > count:
                end = count
        if begin >= end:
            return start, step, 0
        new_count = (end - begin - 1) // st + 1
    else:
        if left is None:
            begin = count - 1
        else:
            begin = left + count if left < 0 else left
            if begin < -1:
                begin = -1
            elif begin >= count:
                begin = count - 1
        if right is None:
            end = -1
        else:
            end = right + count if right < 0 else right
            if end < -1:
                end = -1
            elif end >= count:
                end = count - 1
        if begin <= end:
            return start, step, 0
        new_count = (begin - end - 1) // (-st) + 1
    return start + begin * step, step * st, new_count


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = length_of(start, stop, step)
    for left, right, stride in request["slices"]:
        start, step, count = apply_slice(start, step, count, left, right, stride)
    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += count
        values.append(str(start + step * pos) if 0 <= pos < count else None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
