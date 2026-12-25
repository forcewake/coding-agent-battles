"""Sample arithmetic progressions for a chart."""

import json
import sys
from fractions import Fraction


def size(start, stop, step):
    return max(0, -((start - stop) // step))


def sample(request):
    start, stop, step = map(Fraction, request["range"])
    count = size(start, stop, step)
    first_index = 0
    index_step = 1

    for bounds in request["slices"]:
        if count == 0:
            break
        begin, end, stride = slice(*bounds).indices(count)
        count = size(begin, end, stride)
        first_index += begin * index_step
        index_step *= stride

    values = []
    for pos in request["at"]:
        if pos < 0:
            pos += count
        if 0 <= pos < count:
            index = first_index + pos * index_step
            values.append(str(start + step * index))
        else:
            values.append(None)
    return {"count": count, "values": values}


if __name__ == "__main__":
    # Exact output can have more digits than any individual input number.
    sys.set_int_max_str_digits(0)
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
