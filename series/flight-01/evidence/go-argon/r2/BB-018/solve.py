"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction


def range_size(start, stop, step):
    quotient = (stop - start) / step
    if quotient.numerator <= 0:
        return 0
    return (quotient.numerator - 1) // quotient.denominator + 1


def apply_slice(first, step, n, begin, end, stride):
    s = 1 if stride is None else stride
    if n == 0:
        return first, step * s, 0

    if s > 0:
        if begin is None:
            i = 0
        else:
            i = begin + n if begin < 0 else begin
            if i < 0:
                i = 0
            elif i > n:
                i = n

        if end is None:
            j = n
        else:
            j = end + n if end < 0 else end
            if j < 0:
                j = 0
            elif j > n:
                j = n

        if i >= j:
            return first, step * s, 0
        count = (j - i - 1) // s + 1
        return first + i * step, step * s, count

    if begin is None:
        i = n - 1
    else:
        i = begin + n if begin < 0 else begin
        if i < 0:
            i = -1
        elif i >= n:
            i = n - 1

    if end is None:
        j = -1
    else:
        j = end + n if end < 0 else end
        if j < 0:
            j = -1
        elif j >= n:
            j = n - 1

    if i <= j:
        return first, step * s, 0
    count = (i - j - 1) // (-s) + 1
    return first + i * step, step * s, count


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = range_size(start, stop, step)
    first = start

    for begin, end, stride in request["slices"]:
        first, step, n = apply_slice(first, step, n, begin, end, stride)

    values = []
    for pos in request["at"]:
        idx = pos + n if pos < 0 else pos
        values.append(str(first + step * idx) if 0 <= idx < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
