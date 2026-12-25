"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def initial_size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def slice_shape(n, begin, end, stride):
    """Return (first_index, index_step, count) matching Python's slice.indices."""
    if stride > 0:
        if begin is None:
            first = 0
        else:
            first = begin + n if begin < 0 else begin
            first = max(0, min(first, n))
        if end is None:
            last = n
        else:
            last = end + n if end < 0 else end
            last = max(0, min(last, n))
        count = (last - first + stride - 1) // stride if last > first else 0
    else:
        step_abs = -stride
        if begin is None:
            first = n - 1
        else:
            first = begin + n if begin < 0 else begin
            first = max(-1, min(first, n - 1))
        if end is None:
            last = -1
        else:
            last = end + n if end < 0 else end
            last = max(-1, min(last, n - 1))
        count = (first - last + step_abs - 1) // step_abs if first > last else 0
    return first, stride, count


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    n = initial_size(start, stop, step)

    for begin, end, stride in request["slices"]:
        stride = 1 if stride is None else stride
        first, index_step, new_n = slice_shape(n, begin, end, stride)
        if new_n:
            start = start + first * step
            step = step * index_step
        n = new_n

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += n
        values.append(str(start + pos * step) if 0 <= pos < n else None)
    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
