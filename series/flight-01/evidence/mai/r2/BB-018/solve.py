"""Sample arithmetic progressions for a chart."""
import json
import sys
from fractions import Fraction
from math import ceil


def size(start, stop, step):
    return max(0, ceil((stop - start) / step))


def range_size(start, stop, step):
    if step > 0:
        return max(0, (stop - start + step - 1) // step)
    return max(0, (start - stop - step - 1) // -step)


def normalize_slice(begin, end, stride, length):
    step = 1 if stride is None else stride

    if step < 0:
        lower, upper = -1, length - 1
        start = upper if begin is None else begin
        stop = lower if end is None else end
    else:
        lower, upper = 0, length
        start = lower if begin is None else begin
        stop = upper if end is None else end

    if begin is not None:
        if start < 0:
            start += length
        start = min(max(start, lower), upper)
    if end is not None:
        if stop < 0:
            stop += length
        stop = min(max(stop, lower), upper)

    return start, stop, step


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = size(start, stop, step)

    for begin, end, stride in request["slices"]:
        index_start, index_stop, index_step = normalize_slice(
            begin, end, stride, count
        )
        next_count = range_size(index_start, index_stop, index_step)
        if next_count:
            start += index_start * step
        step *= index_step
        count = next_count

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += count
        values.append(str(start + step * pos) if 0 <= pos < count else None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
