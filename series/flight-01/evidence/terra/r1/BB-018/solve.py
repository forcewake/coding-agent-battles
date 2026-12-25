"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def sample(request):
    start, stop, step = map(Fraction, request['range'])
    count = max(0, ceil((stop - start) / step))
    for left, right, stride in request['slices']:
        first, end, stride = slice(left, right, stride).indices(count)
        if stride > 0:
            count = max(0, (end - first + stride - 1) // stride)
        else:
            count = max(0, (first - end - stride - 1) // (-stride))
        start += first * step
        step *= stride
    values = []
    for pos in request['at']:
        if pos < 0:
            pos += count
        values.append(str(start + step * pos) if 0 <= pos < count else None)
    return {'count': count, 'values': values}


if __name__ == '__main__':
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
