"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def slice_progression(first, step, count, left, right, stride):
    stride = 1 if stride is None else stride

    if stride > 0:
        if left is None:
            start_index = 0
        else:
            start_index = left + count if left < 0 else left
        if start_index < 0:
            start_index = 0
        elif start_index > count:
            start_index = count

        if right is None:
            stop_index = count
        else:
            stop_index = right + count if right < 0 else right
        if stop_index < 0:
            stop_index = 0
        elif stop_index > count:
            stop_index = count

        if stop_index > start_index:
            new_count = (stop_index - start_index + stride - 1) // stride
        else:
            new_count = 0
    else:
        if left is None:
            start_index = count - 1
        else:
            start_index = left + count if left < 0 else left
        if start_index < 0:
            start_index = -1
        elif start_index >= count:
            start_index = count - 1

        if right is None:
            stop_index = -1
        else:
            stop_index = right + count if right < 0 else right
        if stop_index < 0:
            stop_index = -1
        elif stop_index >= count:
            stop_index = count - 1

        magnitude = -stride
        if start_index > stop_index:
            new_count = (start_index - stop_index + magnitude - 1) // magnitude
        else:
            new_count = 0

    new_first = first + step * start_index
    new_step = step * stride
    return new_first, new_step, new_count


def sample(request):
    range_start, range_stop, range_step = map(Fraction, request["range"])
    first = range_start
    step = range_step
    count = size(range_start, range_stop, range_step)

    for left, right, stride in request["slices"]:
        first, step, count = slice_progression(first, step, count, left, right, stride)

    values = []
    for position in request["at"]:
        pos = position + count if position < 0 else position
        if 0 <= pos < count:
            values.append(str(Fraction(first + step * pos)))
        else:
            values.append(None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
