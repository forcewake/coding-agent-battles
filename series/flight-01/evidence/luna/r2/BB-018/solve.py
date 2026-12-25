"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def progression_size(start, stop, step):
    if step > 0:
        return max(0, ceil((stop - start) / step))
    return max(0, ceil((stop - start) / step))


def slice_indices(begin, end, stride, count):
    """Normalize a Python slice against an arbitrary-size sequence length."""
    if stride > 0:
        first = 0 if begin is None else begin
        limit = count if end is None else end
        if begin is not None and first < 0:
            first += count
        if end is not None and limit < 0:
            limit += count
        first = min(max(first, 0), count)
        limit = min(max(limit, 0), count)
        length = 0 if first >= limit else (limit - first - 1) // stride + 1
    else:
        first = count - 1 if begin is None else begin
        limit = -1 if end is None else end
        if begin is not None and first < 0:
            first += count
        if end is not None and limit < 0:
            limit += count
        first = min(max(first, -1), count - 1)
        limit = min(max(limit, -1), count - 1)
        length = 0 if first <= limit else (first - limit - 1) // (-stride) + 1
    return first, stride, length


def sample(request):
    range_start, range_stop, step = map(Fraction, request["range"])
    start = range_start
    count = progression_size(range_start, range_stop, step)

    for left, right, stride in request["slices"]:
        first, slice_step, count = slice_indices(left, right, stride, count)
        start += step * first
        step *= slice_step

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += count
        values.append(str(start + step * pos) if 0 <= pos < count else None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
