"""Sample sliced arithmetic progressions without materializing them."""
import json
import sys
from fractions import Fraction
from math import ceil


def initial_count(start, stop, step):
    return max(0, ceil((stop - start) / step))


def apply_slice(base, delta, n, left, right, stride):
    step = 1 if stride is None else stride
    if step > 0:
        lower, upper = 0, n
    else:
        lower, upper = -1, n - 1

    if left is None:
        begin = upper if step < 0 else lower
    elif left < 0:
        begin = left + n
        if begin < lower:
            begin = lower
    else:
        begin = left if left < upper else upper

    if right is None:
        end = lower if step < 0 else upper
    elif right < 0:
        end = right + n
        if end < lower:
            end = lower
    else:
        end = right if right < upper else upper

    if step > 0:
        count = 0 if begin >= end else (end - begin - 1) // step + 1
    else:
        count = 0 if begin <= end else (begin - end - 1) // (-step) + 1

    if count:
        base = base + begin * delta
    delta = delta * step
    return base, delta, count


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    base = start
    delta = step
    n = initial_count(start, stop, step)

    for left, right, stride in request["slices"]:
        base, delta, n = apply_slice(base, delta, n, left, right, stride)

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        if 0 <= pos < n:
            values.append(str(base + delta * pos))
        else:
            values.append(None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
