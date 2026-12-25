"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction


def ceil_fraction(value):
    return -((-value.numerator) // value.denominator)


def slice_bounds(begin, end, stride, n):
    if stride > 0:
        if begin is None:
            start = 0
        else:
            start = begin
            if start < 0:
                start += n
            if start < 0:
                start = 0
            elif start > n:
                start = n

        if end is None:
            stop = n
        else:
            stop = end
            if stop < 0:
                stop += n
            if stop < 0:
                stop = 0
            elif stop > n:
                stop = n

        count = 0 if start >= stop else (stop - start + stride - 1) // stride
        return start, count
    else:
        if begin is None:
            start = n - 1
        else:
            start = begin
            if start < 0:
                start += n
            if start < 0:
                start = -1
            elif start >= n:
                start = n - 1

        if end is None:
            stop = -1
        else:
            stop = end
            if stop < 0:
                stop += n
            if stop < 0:
                stop = -1
            elif stop >= n:
                stop = n - 1

        count = 0 if start <= stop else (start - stop + (-stride) - 1) // (-stride)
        return start, count


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = max(0, ceil_fraction((stop - start) / step))

    for left, right, stride in request["slices"]:
        if count == 0:
            continue
        stride_value = 1 if stride is None else stride
        start_index, new_count = slice_bounds(left, right, stride_value, count)
        if new_count == 0:
            start, step, count = Fraction(0), Fraction(1), 0
        else:
            start = start + step * start_index
            step = step * stride_value
            count = new_count

    values = []
    for position in request["at"]:
        index = position + count if position < 0 else position
        if 0 <= index < count:
            values.append(str(start + step * index))
        else:
            values.append(None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
