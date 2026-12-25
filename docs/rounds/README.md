# December 2026 extracts

Start with [field tasks](field-14/round.json) or [browser lab](browser-3/round.json). Download each series separately. The [field JSONL](field-14/attempts.jsonl) and [browser JSONL](browser-3/attempts.jsonl) are the source records. Each line describes one attempt. The [field CSV](field-14/attempts.csv), [browser CSV](browser-3/attempts.csv) and viewer data are deterministic derivatives.

## Scope of the evidence

These two historical series were assembled after the work. Neither was preregistered here. The operator retained the input snapshots, checks and solutions privately. This extract exposes check outcomes, task descriptions and measurements. It supports recalculation. It cannot independently establish provenance or rerun the private tasks. A digest lets the operator compare a later copy with the original.

| Set | Collection | Conditions |
|---|---|---|
| Field tasks | DeepSeek low, high, max and MAI xhigh on 15 December. Hy4 high and none on 25 December. | Same task snapshots and check sets. Earlier submissions were regraded, with existing memo judgments retained. Six brief bug reports or requests and eight specified tasks. |
| Browser lab | Hy4 high, Hy4 none and DeepSeek high on 25 December. | Same inputs. Screenshot reading was allowed without OCR. Agents could not run a browser while writing code. Evaluation used Chromium 159 and Python Playwright 1.62. |

Each assignment used a separate copy of the inputs. Hidden checks and references were withheld. Agent tasks overlapped. A launcher rule was monitored but filesystem isolation was incomplete. A Git summary in the high spreadsheet run reached outside its task directory. The none workshop run attempted a Git diff that failed. A none transcript run listed the project root. There is no basis for certifying the absence of all cross-task access. The reported all-pass counts measure the output. They do not certify compliance with tool rules.

On the field set, release communication and weekend product selection were evaluated against eight criteria each by blinded model review. These are judgments. Two readers assessed the additional Hy4 none memos independently. The operator resolved one disagreement per memo. The other twelve tasks used automated checks. The viewer can exclude both memos and their usage. The browser set is automated.

A Playwright submission must first work on three healthy variants. A failure at that gate earns zero and leaves mutation detection unproven. The two Hy4 repair sessions each received their first submission and the initial runtime failure. The first submissions used an unsupported assertion argument. After repair, high cleared the gate and detected all twelve mutations. None still required visibility of an empty history list. No repairs enter first-attempt aggregates.

## Read a record

| Field | Meaning |
|---|---|
| `id`, `task`, `lane` | Stable series, task, configuration and attempt number. Join to `tasks` and `lanes` in the matching round file. |
| `attempt`, `parent` | 1 and null for a first submission. 2 and the exact first ID for a targeted repair. Adding the two times and estimates gives cumulative effort, excluding the gap. |
| `failed` | Check IDs without credit. All other IDs listed for the task received credit. Intersect with `critical` to count critical misses. Check IDs may describe several assertions. |
| `ms`, `calls`, `tools` | Elapsed agent time in milliseconds, recorded model calls and tool actions. Provider latency and local contention are included. Grader time is excluded. |
| `uncached`, `cached`, `output`, `reasoning` | Recorded token counts. Output includes reasoning exactly once. Cache writes were zero. Tokenizers and counters vary across clients. |
| `usd` | Nominal USD estimate as a nine-place decimal string. No billing data or quota deductions are available. |
| `outside_launcher`, `git_summary` | Shell calls flagged for launcher review and whether a Git diff command was observed, regardless of exit code. Counts can include directory listings. Null means no comparable review. |
| `prompt_sha256`, `result_sha256`, `freeze_sha256` | SHA-256 of the normalized runner prompt template, the JSON pair of changed-file digests and deleted filenames, and the task freeze manifest. The latter is stored per task. The prompt template alone does not identify a task. |

In CSV, failed check IDs are space separated, null is blank, and `passed`, `total`, `critical_failed` and `clean` are derived. A clean task has zero failed checks. One defect can affect several checks. For example, an amendment past the cutoff affected both the workbook and the brief in the proposal case. Treat each task as a pair when comparing configurations.

## Recompute estimates

Each configuration supplies `rates` in USD per million tokens, in the order uncached input, cache reads and output. Multiply each by its corresponding counter, sum, and divide by one million. The [builder](../../scripts/build_logbook.py) checks every row with decimal arithmetic. The viewer totals integer billionths of a dollar before rounding.

- OpenCode Go uses the operator's recorded [model catalogue](https://models.dev/api.json) rates. Hy4 Flash uses 0.070 / 0.003 / 0.281, DeepSeek V4.1 Flash uses 0.15 / 0.003 / 0.60. OpenCode recorded reasoning separately, so it was added once to ordinary output in this export. The free route was not tested.
- GitHub Copilot uses the recorded AI Credit equivalents for MAI Code 2. At $0.01 per credit, 50 / 2.5 / 250 credits per million become 0.50 / 0.025 / 2.50 USD. The output count already included reasoning.

These are historical assumptions. Provider aliases and the exact served weights cannot be independently verified. Subscription economics, setup, review and evaluation costs are excluded.

## Rebuild or dispute

Run `python3 scripts/build_logbook.py --check` from the repository root. Remove `--check` to rebuild generated files. The builder checks matrix coverage, schema, counters, pricing, parentage and the recorded SHA-256 snapshots. A snapshot only detects drift relative to this publication. For a discrepancy, cite a row ID and check ID in a [correction request](https://github.com/forcewake/coding-agent-battles/issues/new?template=result-correction.yml). Keep the original result visible and date the correction.
