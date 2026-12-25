# Methodology

This document has two parts that must not be confused:

- **Part A: historical records.** What the already-published material is, including its defects: the legacy series (A1), two retrospective extracts (A2) and two planned pilots conducted before adoption (A3 and A4). Nothing in Part A is a promise.
- **Part B: prospective policy.** Rules for new preregistered reports only. Nothing in Part A satisfies Part B, and nothing in Part A is retrofitted to look as if it does.

A reader should be able to tell, for any number on the site, which part governs it.

## Terms

| Term | Meaning |
|---|---|
| Configuration | One scaffold (CLI agent) at a stated version, one model, one provider or endpoint, and all settings that change behaviour (reasoning effort, tool list, permission mode, budget caps). The unit being compared. Round pages also call it a lane. |
| Task | A fixture, a task statement and a verifier, identified by task ID and repository commit. |
| Attempt | One invocation of one configuration on one task from a fresh workspace, with no human input after launch. |
| Cell | One configuration on one task. A cell can hold several attempts. |
| Series | A set of cells run under one frozen protocol. Results are only compared within a series. |
| Verdict | The verifier's exit status on the attempt's final workspace. It is not a quality judgement. |
| Preregistered | The series definition (B1.2) was committed to this repository before the first attempt. |

## Part A: historical records

### A1. The legacy series (June 2026)

The legacy series is the 12 scenarios `BB-001` to `BB-012` run with six configurations: 72 published outcomes, 70 PASS and 2 FAIL. All runs are dated 2026-06-22 and were produced on one host. It stays published as a historical record. It is frozen: its outcomes are not edited, pooled with later series, or used to rank configurations.

The series was audited on 2026-12-25. [`docs/audit/legacy-reconciliation.md`](docs/audit/legacy-reconciliation.md) holds the findings and `python3 scripts/verify_legacy.py` re-checks them. The verdicts hold up. The cost total and the execution score do not. Published values were left as they are; corrections are published beside them.

#### What was compared

- **Model and scaffold are confounded.** Four configurations share GLM-5.2 under different scaffolds; Codex CLI uses GPT-5.5; Antigravity `agy` uses a Gemini label. No model was held constant across all scaffolds and no scaffold across all models, so no difference can be attributed to a scaffold alone or a model alone.
- **Settings differ between configurations.** Codex and Pi ran at `xhigh` reasoning effort and one configuration had a 3.00 USD budget cap (`scripts/run_remaining_suite.py`). The reasoning setting of the other configurations was not recorded. All 12 Codex logs show it loading skills from the operator’s plugin cache. The evidence does not establish equivalent context for other configurations.
- **One served model is unconfirmed.** Every committed `agy-cli.log` records that the requested model ID was not in local configuration and was resolved through a default. The label shown for that configuration is the requested label, not a confirmed served model.
- **Scaffold versions are not recorded per attempt.** `agent-meta.txt` holds the command line but no version. Versions appear only in an earlier results file that was later removed from the tree.

#### How outcomes were produced

- **One retained outcome per cell.** The current extract cannot measure variance across repeated runs.
- **The published outcomes for BB-001 and BB-003 are re-runs.** Earlier runs were deleted from the tree and survive only in git history (commit `562d61c`). They had the same verdicts but a different fastest configuration in both scenarios. The legacy series therefore does not report first attempts for those two scenarios.
- **The verifier ran inside the agent's workspace.** `verify.py` and the tests were visible to and writable by the agent, and there were no hidden tests. The audit found that no run changed them, but the protocol did not prevent it.
- **Both failures are no-change attempts.** In BB-005 and BB-009 the `agy` attempt exited with status 0 and an empty diff, and its log ends while waiting on a command. FAIL is the right verdict for the tool as run. It says little about the model's ability to solve the task.

#### What the scores mean

- **The outcome is near ceiling.** 70 of 72 passed, and five configurations passed 12 of 12. The task set does not separate these configurations.
- **Twelve tasks give wide intervals.** A 95% Wilson interval for 12 of 12 is roughly 76% to 100%; for 10 of 12 it is roughly 55% to 95%. These overlap. The paired comparison between `agy` and any other configuration rests on two discordant tasks.
- **The patch score is the verdict.** It is 100 for PASS and 0 for FAIL. No patch was reviewed against the rubric in `docs/metrics.md`.
- **The execution score is the verdict plus speed.** The formula actually applied is 90 for PASS or 20 for FAIL, plus up to 10 points for speed. It measures neither process nor quality.
  - `red✓` was set true for all 72 rows. The harness captured the failing baseline once per scenario; the agent did not.
  - `smoke✓` was copied from the verdict. Only BB-001, BB-003 and BB-005 have a smoke step in their verifier, so 53 of the 70 flags have nothing behind them.
  - The speed term is scaled between the fastest and slowest run of the scenario. It is not a percentile, and in BB-009 the fastest run is a failed one.
  - `processBest` names one configuration in five scenarios where two or three share the top score.
- **Wall-clock time is confounded.** Attempts ran concurrently on one host, and log timestamps confirm overlapping runs. The concurrency used is not recorded. Times include provider latency and contention, and the speed term inherits this.
- **Difficulty labels are not calibrated.** Labels L0 to L4 were assigned by the author. Several fixtures are much smaller than their titles suggest; `BB-006`, titled as a React UI task, is a dependency-free module with a Node test, as its own task file states.

#### Telemetry and cost

- **Raw token counters back 24 of 72 rows.** How far each configuration's token figures can be checked against committed agent output:

  | Configuration | Rows | Checkable here |
  |---|---:|---|
  | Claude Code, Pi | 24 | Yes. Published tokens match raw agent output. |
  | Codex | 12 | Partly. Input plus output matches the agent log; cached and reasoning counts have no raw source. |
  | OpenCode, MiMo | 24 | No. Sanitized extracts of local stores that are not public. |
  | `agy` | 12 | No data. Published as `n/a`. |

- **The published Codex cost is too high.** It charges reasoning tokens twice; they are already part of the output tokens.

  | | Published | Corrected |
  |---|---:|---:|
  | Codex, 12 runs | $5.870167 | $5.267197 |
  | All configurations with cost data, 60 runs | $8.174332 | $7.571362 |

  The cheapest configuration in each scenario does not change.
- **Costs are list-price estimates, not invoices.** They use a price table captured in June 2026, which the audit did not check against vendor price lists. Aggregate cost covers 60 of 72 attempts.
- **"Native" cost is not a bill.** The Claude Code value is the tool's own estimate at prices that are not the GLM-5.2 price. For Pi and MiMo, `0.0` means no price was reported, not that the run was free.
- **Token totals are not comparable across configurations.** Cache reads dominate some totals, and providers account for cache and reasoning tokens differently. All 12 OpenCode rows list fewer tokens than their total; the gap is probably reasoning tokens, but no raw source confirms it.

#### Audit material

- `scripts/verify_legacy.py` pins the committed evidence and fails if evidence and published data disagree in a new way. Its success message is `PASS WITH KNOWN DEFECTS`.
- The claim ledger checks that the dashboard agrees with committed files. It does not check that the files are right.
- The LLM reviews under `docs/audit/` are opinions on the publication.
- Consistency is not authenticity. The operator produced both the evidence and the numbers, and the audit was not an independent replication.

#### Privacy defects

The 12 legacy `agents/agy/agy-cli.log` files contained the operator's email address, local paths and project, conversation, trace and response identifiers. They are redacted in the current tree with bracketed labels. Git history was not rewritten, so earlier commits still contain the original values.

No other legacy path was reviewed to the same standard, and no guarantee is given for any of them. Report a leak through the correction form without quoting the value.

### A2. Retrospective extracts (December 2026)

Two rounds were imported in December 2026 from work that had already been run. They are described in [`docs/rounds/README.md`](docs/rounds/README.md).

| Round | Shape | Assessment | Repairs |
|---|---|---|---|
| `field-14` | 14 tasks × 6 configurations | 12 tasks by machine check. The other 2 are memo tasks, each with a final blinded rubric score. | None recorded |
| `browser-3` | 3 tasks × 3 configurations | Machine check | Two separate Playwright repair attempts, shown apart from first results |

Both rounds share these limits:

- **Not preregistered.** Tasks, configurations and scoring were not committed here before the runs. Part B does not apply and is not claimed.
- **No raw material is public.** Submissions and agent sessions are not disclosed. What is published is an extract of recorded outcomes.
- **Arithmetic replay only.** `python3 scripts/build_logbook.py --check` confirms that published totals and pages follow from the extract. It cannot confirm that the extract matches what the agents did. Evidence level: public extract (B7).
- **Descriptive evidence.** The rounds record what was observed. They publish no ranking and support none.
- **Rubric results are opinions.** The full 14-task summary includes the two memo scores. Choose automated tasks only to exclude both opinions and their resource usage.
- **Repairs are not first results.** A repair attempt never replaces or improves the first result of its cell.
- **No pooling.** The two rounds are not combined with each other or with the legacy series.

### A3. Flight 01 · planned pilot before policy adoption

The [plan](series/flight-01/plan.md) was committed on the public pull request branch before the first dispatch. The [amendment](series/flight-01/amendment.md) changed the exploratory roster after the start. The logbook records [withdrawn routes](series/flight-01/withdrawn.json) and keeps all attempts for the active roster. This pilot predates the merge that would activate Part B. It used the following design.

- **Unit.** A session covers six tasks in one context. A task result is one cell in that session. There were three scheduled sessions per configuration with a rotated task order. Six outcomes in a session share one time budget, and repeated tasks share an underlying problem.
- **Scope.** The planned contrast covers only four original tasks, paired on the first attempt. Two separate adapters use previously published upstream bugs. Other configurations and repeats are descriptive.
- **Eligibility.** Both first sessions of the planned pair departed from the launcher instructions. The strict comparison has zero observations. Later attempts cannot repair it. The explorer preserves the raw grades and identifies flagged sessions.
- **Visibility.** OS restrictions covered smoke tests and external grading. Host clients retained their own policies, accounts and access. The operator inspected the available tool events. Coverage differs by client. Silence cannot prove independence, identical environments or blind generation.
- **Evidence.** The [report and files](series/flight-01/README.md) support replay of recorded grades. Authorship, actual model weights, generation-time access and provider billing remain outside that guarantee. Some participating model families helped author tasks or review the method in separate sessions.
- **Corrections.** An [exploratory rerun of the booking judge](tasks/booking-review.md) changes one rule on the existing files. The planned scores still use the frozen judge. The study cannot show how an agent would respond to a corrected prompt.

### A4. Flight 02 · Harder maintenance tasks

The [frozen plan](series/flight-02/plan.md) carries over the 21 active configurations from A3. Each gets three fresh six-task batches with rotating order. A [post-hoc amendment](series/flight-02/amendment.md) removed the agent deadline after 61 of 63 session reports. The viewer preserves the original 45-minute rule alongside the amended results. Both views allow 15 seconds per execution batch. A process failure gives no individual check counts. The [report](docs/hard/README.md) records provider failures separately from sessions in which the agent returned without making changes. Flagged sessions remain available for diagnosis.

The primary comparison covers the six first-run task pairs for MAI Code 2 and MAI Code 2 Flash only if both sessions are eligible. Multiple checks share one program. Multiple tasks share one session. Totals across checks, runs and pilots cannot establish a general ranking. [Audit and replay](series/flight-02/README.md) describe the evidence boundary.

## Part B: prospective policy for new reports

**Scope.** Part B applies only to reports whose series definition is preregistered after Part B is adopted, that is, after the commit that merges it into the default branch. It does not apply to the legacy series (A1), the retrospective extracts (A2) or the pilots (A3 and A4), and it makes no claim about them. A report that was not preregistered can be published only as a retrospective extract, with the limits listed in A2 stated on its page.

### B1. Series and freezing

1. Every new report belongs to a named series with its own task list, configuration list and protocol. Series are never pooled, and a headline never mixes series.
2. Before the first attempt, the series definition is committed: task IDs at a repository commit, the exact prompt, the verifier, the timebox, all configurations with their settings, the number of attempts per cell, the primary comparisons, and the rules for invalid attempts (B4).
3. Any later change to prompt, verifier, fixture, harness or configuration creates a new series or a labelled repair (B4). It never alters recorded results.

### B2. Fair paired design

1. Every configuration in a series runs every task in that series. A missing cell is reported as missing, with the reason.
2. Held identical across configurations: task commit, prompt bytes, verifier, timebox, host class, network policy, starting workspace.
3. Declared per configuration: scaffold name and version, model ID as requested and as reported by the provider or scaffold, provider or endpoint, reasoning effort, tool list, permission mode, budget caps, and any non-default setting. If the served model cannot be confirmed, the report says so.
4. A comparison is described by what differs. If both scaffold and model differ, the result is a configuration result and is not worded as a model or scaffold result. A single-factor claim (for example, reasoning effort on versus off) requires that everything else in B2.3 is identical.
5. Execution order is randomized or interleaved across configurations. Concurrency is fixed for the series and recorded. If attempts ran in parallel, latency is flagged as measured under contention.
6. The verdict comes from a verifier and tests taken from the task commit, not from files the agent could have modified. Changes to protected files are detected and reported.

### B3. Evidence per attempt

Each attempt publishes:

- the series, task, configuration and attempt number, with start and end time;
- the prompt and the redacted command line;
- the scaffold version and the model identity as reported;
- the full change set, including new files;
- the agent's log and the verifier's log;
- the exit status of agent and verifier, and whether the timebox was hit;
- a failure category when not PASS: wrong change, no change, timeout, protected-file change, or infrastructure;
- telemetry with its source and status (B6).

Attempts are stored as one machine-readable record each. Every table, chart and aggregate is derived from those records and must be reproducible from them.

### B4. First attempt, invalid attempts, repairs

1. **Attempt 1 is the headline.** Any headline rate is computed from first attempts only.
2. **Records are append-only.** A failed, embarrassing or superseded attempt is never deleted, overwritten or moved out of the published tree.
3. **Invalid attempts.** An attempt may be marked invalid only for a cause declared in advance in the series definition and unrelated to the configuration's ability, such as a provider outage, a failed login, or a harness crash before the agent started. The evidence for the cause is published. An invalid attempt stays visible, is excluded from rates, and is counted in a separate column. An agent that stops early or changes nothing is a failure, not an invalid attempt.
4. **Replacement.** An invalid first attempt is replaced by the next valid attempt, which is labelled as a replacement.
5. **Repairs.** Any attempt made after the operator saw results and changed something (prompt, settings, harness, fixture) is a repair. Repairs are reported in their own column, with what changed and why, and never enter the first-attempt rate.
6. **Repetitions.** When a series declares several attempts per cell, all are reported. The per-cell result is the count of passes out of attempts, not the best one.

### B5. Uncertainty

1. Rates are always shown with their counts (`x / n`) and an interval. The interval method is named; the default for a single proportion is the 95% Wilson interval.
2. Comparisons between two configurations are paired by task. The report gives the number of tasks where only one of the two passed, in each direction, and an exact paired test on those counts.
3. Tasks are the unit of analysis. Repeated attempts on one task do not count as independent tasks.
4. Two configurations are described as different only if the declared primary comparison supports it. Otherwise the wording is "not distinguished by this series". No ordinal ranking is published for configurations that are not distinguished.
5. Primary comparisons are declared before running. Everything else is labelled exploratory.
6. Per-task results are always shown beside any aggregate.

### B6. Telemetry, cost and latency

Every telemetry value carries one of four statuses:

| Status | Meaning | Treatment |
|---|---|---|
| Measured | Reported by the provider or scaffold for this attempt, with the raw record or a sanitized extract published | Used as is |
| Estimated | Computed from measured quantities and a stated assumption, such as a list price | Shown with the assumption; never called billed cost |
| Unavailable | No reliable source | Shown as unavailable; never zero, never inferred from transcript size |
| Not comparable | Measured, but defined differently from the other configurations | Shown per configuration; excluded from cross-configuration ranking |

Rules:

1. Any aggregate states its coverage (how many attempts it includes). A configuration with incomplete coverage is not ranked on that metric.
2. Cross-configuration comparisons use only tasks where all compared configurations have a value.
3. Token counts are published by component (input, cached input, output, reasoning). A single total is not compared across providers.
4. Cost is published as billed cost when measured, and separately as a list-price estimate with the price table, its source and its capture date. The two are never summed or mixed in one column.
5. Cost and time of failed and invalid attempts are published. Cost per passed task includes the cost of failed attempts.
6. Latency is wall-clock time of the agent process, reported as median and range, with the concurrency level. It is not presented as model speed.
7. No composite score may contain a term that is a restatement of the verdict, and no term may be filled with a constant.

### B7. Evidence boundaries

A result supports a statement of this form only: *this configuration, at these versions, on these tasks, on these dates, under this protocol*. It does not support claims about a model in other scaffolds, a scaffold with other models, other languages or repository sizes, or current behaviour after a version change.

Every published claim is backed by one of three evidence levels, and says which:

1. **Public and replayable:** raw artifacts are in this repository.
2. **Public extract:** a sanitized extract is here; the raw source is not.
3. **Operator-attested:** stated by the operator without public artifacts. Never used for a headline.

A passing verifier means the task's tests passed. It is not evidence of code quality, security or maintainability. Rubric scores and LLM reviews are opinions; they are labelled as such, attributed to their author or model, and kept out of the verdict.

### B8. Privacy and redaction

1. Published artifacts contain no credentials, tokens, account identifiers, email addresses, machine names or absolute paths from the operator's environment, and no raw provider databases.
2. Redaction replaces the value with a visible marker and is described in the report. Redaction must not change anything that bears on the verdict or the metrics.
3. Fixtures contain only content the submitter has the right to publish.
4. A leak found after publication is handled as a correction (B9). Removing a value from the current tree does not remove it from git history; the correction note says whether history was rewritten.

### B9. Corrections

1. Errors are corrected in the open: a dated entry states what was wrong, what changed, which numbers moved, and links the commit.
2. The earlier value stays recoverable. Corrections change derived summaries or add annotations; they do not edit attempt records, except to redact under B8.
3. A defect that invalidates comparisons (for example, a broken verifier) is handled by marking the affected cells and, if needed, running a new series, not by silently re-running cells.
4. Anyone may dispute a result with the result correction form; see `CONTRIBUTING.md`.
5. This section is the one part of Part B that also covers Part A: errors in the legacy series, retrospective extracts and pilots are annotated beside the published value, as the Codex cost is in A1, and never rewritten in place.
