# Provenance

This exercise reproduces a defect fixed in [sindresorhus/slugify](https://github.com/sindresorhus/slugify). `slugifyWithCounter()` could return one slug for two different inputs. For example, `foo`, `foo`, `foo 2` returned `foo-2` twice.

| Revision | Commit |
| --- | --- |
| Before | [`2acf5b3cadf7faed3928536d051104502ae2b667`](https://github.com/sindresorhus/slugify/tree/2acf5b3cadf7faed3928536d051104502ae2b667) |
| After | [`6d9750130927ac1ef478d277a53d14244a5d54a1`](https://github.com/sindresorhus/slugify/commit/6d9750130927ac1ef478d277a53d14244a5d54a1), pull request [#82](https://github.com/sindresorhus/slugify/pull/82) by Mochammad Fadhlan Al-Ghiffari |

## What is adapted

The starter, partial fix, reference, brief and smoke test were written for this repository. They contain no copied upstream source and need no upstream package.

Four checks adapt the input sequences and results in the upstream regression test: `generated-then-literal`, `literal-then-generated`, `skip-several-taken-suffixes` and `case-insensitive-collision`. The other twelve are original.

- **Interface.** A JSON event list replaces the JavaScript function. A `reset` event stands for the counter's `reset()` method, and `preserveCase: true` for `lowercase: false`.
- **Slugs.** Only ASCII letters and digits survive. Transliteration, splitting of camel case, contraction handling and the other options are left out.
- **Numbering.** The brief asks for the lowest unused suffix. Upstream also has an older rule, present in both revisions. Once its counter for `foo` exceeds 2, a new slug made of `foo` and numeric suffixes gets a number even if it is unused. `foo`, `foo 2`, `foo`, `foo 5` ends in `foo-5-1` upstream and `foo-5` here. No check depends on this difference.

## Check the upstream behavior

This downloads both revisions and their two runtime dependencies from GitHub and npm. It is optional and grading never uses it. With `git`, `npm` and Node.js 20+, run it from this directory.

```sh
task=$PWD
work=$(mktemp -d)
git clone -q https://github.com/sindresorhus/slugify.git "$work/repo"
for rev in 2acf5b3cadf7faed3928536d051104502ae2b667 6d9750130927ac1ef478d277a53d14244a5d54a1; do
  mkdir "$work/$rev"
  git -C "$work/repo" archive "$rev" | tar -x -C "$work/$rev"
  (cd "$work/$rev" && npm install --omit=dev --ignore-scripts --no-audit --no-fund --silent)
  echo "$rev"
  node --input-type=module - "$work/$rev/index.js" "$task/cases.json" <<'JS'
import { readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
const [upstream, cases] = process.argv.slice(2);
const { slugifyWithCounter } = await import(pathToFileURL(upstream));
const failed = JSON.parse(readFileSync(cases, 'utf8')).filter(({ input, expected }) => {
  const slugify = slugifyWithCounter();
  const actual = [];
  for (const event of input) {
    if (event.type === 'reset') slugify.reset();
    else actual.push(slugify(event.text, { decamelize: false, lowercase: !event.preserveCase }));
  }
  return JSON.stringify(actual) !== JSON.stringify(expected);
});
console.log(failed.length, 'differ', failed.map(c => c.id).join(' '));
JS
done
```

Checked in December 2026 with `@sindresorhus/transliterate` 2.3.1 and `escape-string-regexp` 5.0.0. The earlier revision differs on all nine critical checks and no others, exactly like the starter. The later revision matches all sixteen.

A separate comparison used 20,000 generated event lists. With only the older numbering rule removed from each upstream copy, the starter matched the earlier revision and the reference matched the later one on every list.

## Upstream licence

slugify is distributed under the [MIT licence](https://github.com/sindresorhus/slugify/blob/6d9750130927ac1ef478d277a53d14244a5d54a1/license), reproduced below for the adapted examples. The contact address in the copyright line is omitted because this repository's public-data check rejects email addresses.

> MIT License
>
> Copyright (c) Sindre Sorhus (https://sindresorhus.com)
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
