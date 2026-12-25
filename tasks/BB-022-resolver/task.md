# BB-022 · Resolve packages and explain failures

The package manager picks stale releases, breaks lockfiles for no reason and
blames every request when resolution fails. Fix `solve.py`. Edit only that
file. Use Python 3.11+ and the standard library. Run `python3 -B smoke.py`
from the fixture directory.

`python3 -IB solve.py` reads one JSON array of jobs on stdin and writes one JSON
array to stdout in the same order. A job has an `index` and `queries`. Its result
is an array with one answer per query. Queries are independent.

**Index.** Maps each package name to its releases, in any order. A release has a
unique `version`, `requires` and `conflicts` (both map package names to ranges),
and optionally `"yanked": true`. Package names are ASCII. Versions are `A.B.C`, compared numerically by component. Each component is a nonnegative decimal integer without leading zeros except zero itself.

**Ranges.** `*` matches everything. Otherwise, alternatives are separated by
` || `, and each is a space-separated list of comparators that must all hold.
Comparators are `=`, `!=`, `<`, `<=`, `>`, `>=` or `^` followed directly by a
version. `^A.B.C` means `>=A.B.C` and `<(A+1).0.0`, including when A is 0.

**Query.** Has three fields:

* `requests`: a list of `{"op", "name", "range"}`. `install` requires a selected
  release of that package in the range. `forbid` rules out releases in the range,
  but allows the package to be absent.
* `overrides`: maps names to ranges. An override replaces the range in every
  `install` request and every release's `requires` entry for that package. It does
  not affect `forbid` or `conflicts`, and does not itself install anything.
* `locked`: maps names to previously installed versions, which may no longer be
  in the index.

**Valid plan.** Selects at most one release per package, such that:

* Every request holds, and every requirement of every selected release is met by
  a selected release. Cycles are allowed, and a release may require its own package.
* No selected release matches a `conflicts` range of another selected release.
  Conflicts work in both directions, whichever side declares them. An entry naming
  the declaring package itself is ignored.
* A yanked release is selected only if it is that package's `locked` version.
* Every selected package is reachable from an `install` request through `requires`.

A name absent from the index cannot be installed. Forbidding or conflicting with it
has no effect.

**Best plan.** Among all valid plans, minimize these in order:

1. `changed`: locked packages selected at a version other than the locked one.
   Dropping a locked package is free.
2. `lag`: the sum, over selected packages, of the number of newer non-yanked
   releases of that package in the index, whether or not they are usable.
3. `size`: the number of selected packages.
4. Tie-break: at the first package name, in ascending ASCII order, where two plans
   differ, prefer the package absent, then the newer version.

Answer `{"plan": {name: version}, "score": [changed, lag, size]}`.

**No valid plan.** Answer `{"core": [...]}`: zero-based positions of a smallest
set of requests that has no valid plan when only those requests are kept. The index,
overrides and locks still apply. Fewest requests wins, then the lexicographically
smallest ascending list. A core that merely cannot be shrunk is not enough.

**Limits.** Inputs are well formed. A job has at most 60 packages, 8 releases per
package, 16 requests per query and 40 queries. The checker sends at most 30 jobs in
one process and allows 15 seconds in total. Large jobs include many independent
groups, long chains and dense conflicts, so enumerating plans will not finish.
Answers must be exact.

Example job

```json
{"index": {
  "app": [{"version":"2.0.0","requires":{"lib":"^2.0.0"},"conflicts":{}},
          {"version":"1.0.0","requires":{"lib":"*"},"conflicts":{}}],
  "lib": [{"version":"2.0.0","requires":{},"conflicts":{}},
          {"version":"1.0.0","requires":{},"conflicts":{}}]},
 "queries": [
  {"requests":[{"op":"install","name":"app","range":"*"}],
   "overrides":{}, "locked":{"lib":"1.0.0"}},
  {"requests":[{"op":"install","name":"lib","range":"*"},
               {"op":"install","name":"app","range":"^2.0.0"},
               {"op":"forbid","name":"lib","range":">=2.0.0"}],
   "overrides":{}, "locked":{}}]}
```

Its result

```json
[{"plan":{"app":"1.0.0","lib":"1.0.0"},"score":[0,2,2]}, {"core":[1,2]}]
```
