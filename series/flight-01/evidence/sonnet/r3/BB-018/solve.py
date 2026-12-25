"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def sliced_length(begin, end, stride):
    """len(range(begin, end, stride)) without the sys.maxsize limit of len."""
    if stride > 0:
        return max(0, (end - begin + stride - 1) // stride)
    return max(0, (begin - end - stride - 1) // -stride)


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = size(start, stop, step)
    for left, right, stride in request["slices"]:
        begin, end, stride = slice(left, right, stride).indices(n)
        start += step * begin
        step *= stride
        n = sliced_length(begin, end, stride)

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
