"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def sliced_size(begin, end, stride):
    distance = abs(stride)
    if stride > 0 and end > begin:
        return (end - begin + distance - 1) // distance
    if stride < 0 and begin > end:
        return (begin - end + distance - 1) // distance
    return 0


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = size(start, stop, step)

    for left, right, stride in request["slices"]:
        begin, end, stride = slice(left, right, stride).indices(count)
        start += begin * step
        step *= stride
        count = sliced_size(begin, end, stride)

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += count
        values.append(str(start + step * pos) if 0 <= pos < count else None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
