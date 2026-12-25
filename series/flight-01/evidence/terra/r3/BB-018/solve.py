import json
import sys
from fractions import Fraction
from math import ceil


def sample(request):
    start, stop, step = map(Fraction, request['range'])
    n = max(0, ceil((stop - start) / step))
    for left, right, stride in request['slices']:
        left, right, stride = slice(left, right, stride).indices(n)
        if stride > 0:
            count = max(0, (right - left + stride - 1) // stride)
        else:
            count = max(0, (left - right - stride - 1) // (-stride))
        start += left * step
        step *= stride
        n = count
    values = []
    for pos in request['at']:
        if pos < 0:
            pos += n
        values.append(str(start + step * pos) if 0 <= pos < n else None)
    return {'count': n, 'values': values}


if __name__ == '__main__':
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
