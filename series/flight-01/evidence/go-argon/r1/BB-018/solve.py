"""Sample arithmetic progressions for a chart."""

from fractions import Fraction
import json
import sys


def initial_count(start: Fraction, stop: Fraction, step: Fraction) -> int:
    diff = (stop - start) / step
    if diff <= 0:
        return 0
    return (diff.numerator + diff.denominator - 1) // diff.denominator


def adjust_slice(
    length: int, begin: int | None, end: int | None, stride: int | None
) -> tuple[int, int, int]:
    step = 1 if stride is None else stride

    if begin is None:
        start = length - 1 if step < 0 else 0
    else:
        start = begin
        if start < 0:
            start += length
            if start < 0:
                start = -1 if step < 0 else 0
        elif start >= length:
            start = length - 1 if step < 0 else length

    if end is None:
        stop = -1 if step < 0 else length
    else:
        stop = end
        if stop < 0:
            stop += length
            if stop < 0:
                stop = -1 if step < 0 else 0
        elif stop >= length:
            stop = length - 1 if step < 0 else length

    if step < 0:
        if stop < start:
            count = (start - stop - 1) // (-step) + 1
            return start, step, count
    else:
        if start < stop:
            count = (stop - start - 1) // step + 1
            return start, step, count

    return 0, step, 0


def sample(request: dict) -> dict:
    first, stop, step = map(Fraction, request["range"])
    n = initial_count(first, stop, step)

    for begin, end, stride in request["slices"]:
        if n == 0:
            break
        start_idx, eff_stride, new_n = adjust_slice(n, begin, end, stride)
        if new_n == 0:
            n = 0
            break
        first = first + start_idx * step
        step = step * eff_stride
        n = new_n

    values = []
    for pos in request["at"]:
        idx = pos + n if pos < 0 else pos
        values.append(str(first + step * idx) if 0 <= idx < n else None)

    return {"count": n, "values": values}


if __name__ == "__main__":
    json.dump([sample(item) for item in json.load(sys.stdin)], sys.stdout)
