"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def slice_size(begin, end, stride):
    if stride > 0:
        return max(0, (end - begin + stride - 1) // stride)
    stride = -stride
    return max(0, (begin - end + stride - 1) // stride)


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = size(start, stop, step)

    for left, right, stride in request["slices"]:
        stride = 1 if stride is None else stride
        begin, end, actual_stride = slice(left, right, stride).indices(count)
        start += begin * step
        step *= actual_stride
        count = slice_size(begin, end, actual_stride)

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += count
        values.append(str(start + step * pos) if 0 <= pos < count else None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
