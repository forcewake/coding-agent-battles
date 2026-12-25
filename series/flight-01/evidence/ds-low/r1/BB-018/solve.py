"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def initial_size(start, stop, step):
    if step > 0:
        if start >= stop:
            return 0
        return ceil((stop - start) / step)
    if start <= stop:
        return 0
    return ceil((start - stop) / (-step))


def apply_slice(base, step, count, left, right, stride):
    stride = 1 if stride is None else stride
    if count == 0:
        return base, step * stride, 0
    if stride > 0:
        if left is None:
            start = 0
        else:
            start = left
            if start < 0:
                start += count
                if start < 0:
                    start = 0
            elif start >= count:
                start = count
        if right is None:
            stop = count
        else:
            stop = right
            if stop < 0:
                stop += count
                if stop < 0:
                    stop = 0
            elif stop > count:
                stop = count
        if start >= stop:
            new_count = 0
        else:
            new_count = (stop - start + stride - 1) // stride
        return base + start * step, step * stride, new_count

    if left is None:
        start = count - 1
    else:
        start = left
        if start < 0:
            start += count
            if start < 0:
                start = -1
        elif start >= count:
            start = count - 1
    if right is None:
        stop = -1
    else:
        stop = right
        if stop < 0:
            stop += count
            if stop < 0:
                stop = -1
        elif stop >= count:
            stop = count - 1
    if start <= stop:
        new_count = 0
    else:
        new_count = (start - stop - 1) // (-stride) + 1
    return base + start * step, step * stride, new_count


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    base = start
    count = initial_size(start, stop, step)
    for left, right, stride in request["slices"]:
        base, step, count = apply_slice(base, step, count, left, right, stride)
    values = []
    for pos in request["at"]:
        index = pos + count if pos < 0 else pos
        if 0 <= index < count:
            values.append(str(base + step * index))
        else:
            values.append(None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
