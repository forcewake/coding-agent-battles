"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def normalize_slice(begin, end, stride, length):
    step = 1 if stride is None else stride

    if step > 0:
        if begin is None:
            first = 0
        elif begin < 0:
            first = length + begin
            if first < 0:
                first = 0
        else:
            first = begin
            if first > length:
                first = length

        if end is None:
            last = length
        elif end < 0:
            last = length + end
            if last < 0:
                last = 0
        else:
            last = end
            if last > length:
                last = length

        if first >= last:
            return 0, 0, step
        count = (last - first + step - 1) // step
        return first, count, step

    distance = -step
    if begin is None:
        first = length - 1
    else:
        first = length + begin if begin < 0 else begin
        if first < 0:
            first = -1
        elif first >= length:
            first = length - 1

    if end is None:
        last = -1
    else:
        last = length + end if end < 0 else end
        if last < 0:
            last = -1
        elif last >= length:
            last = length - 1

    if first <= last:
        return 0, 0, step
    count = (first - last + distance - 1) // distance
    return first, count, step


def sample(request):
    first, stop, step = map(Fraction, request["range"])
    n = max(0, ceil((stop - first) / step))

    for begin, end, stride in request["slices"]:
        index, count, stride_value = normalize_slice(begin, end, stride, n)
        first = first + step * index
        step = step * stride_value
        n = count

    values = []
    for position in request["at"]:
        if position < 0:
            position += n
        if 0 <= position < n:
            values.append(str(first + step * position))
        else:
            values.append(None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
