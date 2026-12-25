# BB-018 · Upstream regression and adaptation

This exercise reproduces [more-itertools #1128](https://github.com/more-itertools/more-itertools/pull/1128), merged on 17 March 2026. A reverse slice of a descending `numeric_range` could produce an empty sequence. The upstream [regression test](https://github.com/more-itertools/more-itertools/blob/3bbe636e23bdfa359d80e6851e0c37abbc860d4c/tests/test_more.py#L2846-L2892) checks the result for a range from 10 down to 0 in steps of −2. The parent revision returned `[]` and the fixed revision returned `[2, 4, 6, 8, 10]`.

| Revision | SHA-256 of `more_itertools/more.py` | Fixed regression test | Matching BB-018 control |
|---|---|---|---|
| [First parent](https://github.com/more-itertools/more-itertools/commit/1c21c3ae9c7991b73044fe16807b70d1cac61e0b) | `ad220813c9c668f1752b069e83e6be1dc8464599c8d0fc21e77c14f5832c141f` | Fails | Starter, all 16 outputs |
| [Merge](https://github.com/more-itertools/more-itertools/commit/3bbe636e23bdfa359d80e6851e0c37abbc860d4c) | `bdf3c9361d11776b6dccf3780b997d47d2b4bf1e63e9a58c069d5050345b11b1` | Passes | Reference, all 16 outputs |

**Attribution.** The upstream library is [MIT licensed](https://github.com/more-itertools/more-itertools/blob/3bbe636e23bdfa359d80e6851e0c37abbc860d4c/LICENSE), copyright 2012 Erik Rose. The fix was contributed by bysiber. No upstream source or test files are bundled. The links describe the upstream licence only.

**Adaptation.** Original code here exposes a JSON sampling interface for exact rational values. The starter applies forward bounds during reverse traversal. The reference slices an integer index range. Expected values were obtained from the fixed revision with `Fraction` inputs. The first reversal uses the upstream regression's numbers. Additional cases exercise explicit bounds, chained views, precision and sizes beyond the platform limit of `len()`. The count uses the direct length method in the upstream probe to avoid that platform limit. These exercises do not evaluate the rest of the upstream API or require patching its repository.

## Reproduce the comparison

Only this optional source audit needs network access. Run from this directory in a disposable environment. Review both pinned revisions before running upstream code. Tested with CPython 3.14.5. The ordinary exercise uses only the standard library and runs offline.

```sh
set -eu
before=1c21c3ae9c7991b73044fe16807b70d1cac61e0b
after=3bbe636e23bdfa359d80e6851e0c37abbc860d4c
work=$(mktemp -d)
for rev in "$before" "$after"; do
  curl -fsSL "https://codeload.github.com/more-itertools/more-itertools/tar.gz/$rev" -o "$work/$rev.tgz"
  tar -xzf "$work/$rev.tgz" -C "$work"
  src="$work/more-itertools-$rev"
  shasum -a 256 "$src/more_itertools/more.py"
  python3 -IB - "$src" "$before" <<'PY'
import json, subprocess, sys
from fractions import Fraction
from pathlib import Path
src = Path(sys.argv[1])
sys.path.insert(0, str(src))
from more_itertools import numeric_range
variant = "fixture" if src.name.endswith(sys.argv[2]) else "reference"
cases = json.loads(Path("cases.json").read_text())
inputs = [row["input"] for row in cases]
outputs = json.loads(subprocess.check_output(
    [sys.executable, "-IB", variant + "/solve.py"],
    input=json.dumps(inputs), text=True))
for row, observed in zip(cases, outputs, strict=True):
    req = row["input"]
    seq = numeric_range(*map(Fraction, req["range"]))
    for triple in req["slices"]:
        seq = seq[slice(*triple)]
    values = []
    for index in req["at"]:
        try:
            values.append(str(seq[index]))
        except IndexError:
            values.append(None)
    assert observed == {"count": seq.__len__(), "values": values}, row["id"]
    if variant == "reference":
        assert observed == row["expected"], row["id"]
print(variant, len(outputs), "upstream matches")
PY
done
# Exercise the very same upstream test against both code revisions.
cp "$work/more-itertools-$after/tests/test_more.py" "$work/more-itertools-$before/tests/test_more.py"
testcase=tests.test_more.NumericRangeTests.test_get_item_by_slice
if (cd "$work/more-itertools-$before" && python3 -B -m unittest "$testcase") > "$work/old-result" 2>&1; then
  echo "Unexpected pass on the parent revision"
  exit 1
fi
grep -F 'AssertionError: numeric_range(2.0, 12.0, 2.0) != numeric_range(10.0, 0.0, 2.0)' "$work/old-result"
(cd "$work/more-itertools-$after" && python3 -B -m unittest "$testcase")
```
