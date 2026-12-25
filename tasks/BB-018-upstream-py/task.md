# BB-018 · Repair sliced numeric ranges

A chart samples an arithmetic progression without materializing it. Reverse
slices sometimes produce empty charts or the wrong endpoints. Fix only
`solve.py`, using Python 3.11+ and the standard library. Run
`python3 -B smoke.py` from the directory containing the files.

`python3 -IB solve.py` reads one JSON array of requests from stdin and writes
one JSON array of results to stdout in request order. Each request contains:

- `range` — `[start, stop, step]` as strings accepted by `fractions.Fraction`.
  Begin at start and add step while strictly below stop for a positive step,
  or strictly above stop for a negative step.
- `slices` — zero or more `[begin, end, stride]` triples of integers or null.
  Apply each to the previous result, exactly as a Python sequence slice.
  Null means omitted. All inputs are valid and no step or stride is zero.
- `at` — integer positions to sample from the final sequence. Negative
  positions count from its end.

Return `{"count": N, "values": [...]}` per request. N is the exact integer
length. Give one value per position in order using `str(Fraction(value))`
or JSON null for an out-of-range position. Keep exact arithmetic. A sequence
can have more than 10²⁵ elements. Work must scale with slices and samples,
without enumerating or storing the progression.

For example, `{"range":["7","0","-2"],"slices":[[null,null,-1]],"at":[0,-1,4]}`
yields `{"count":4,"values":["1","7",null]}`.
