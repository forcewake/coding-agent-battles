# Contributing

This repository is a public logbook of coding-agent comparisons. Its value depends on results that a stranger can check. Read `METHODOLOGY.md` first. Part A describes what is already published and its defects: the legacy series, two retrospective extracts and a pilot that predates adoption of Part B. Part B sets the rules for new preregistered reports, and only for those.

## What is welcome

- **Corrections** to any published number, label or claim.
- **Disputes** about a verdict, a verifier or a task.
- **New tasks** that separate configurations better than the current ones.
- **New reports**: a complete series, or additional configurations run under an existing series definition.
- **Tooling** that makes results easier to verify: validation, exports, redaction checks.

## Submit a configuration

Use the [community guide](community/README.md) to create and validate a data-only entry. Read the [Flight 01 record](series/flight-01/README.md) for examples of a withheld inference and a grader correction. A contribution has its own plan and review. A successful format check never adds results to the site automatically.

## Checks

Run these from the repository root before opening a pull request. Use Python 3.11+ and Node.js 20+. These checks run offline with no third-party packages.

```bash
python3 scripts/check_public_data.py        # scan exercises, exports and selected legacy logs for identifiers
python3 scripts/battle.py self-test         # calibrate the public exercises
python3 scripts/build_logbook.py --check    # generated round pages match their source data
python3 scripts/community.py validate       # validate contributor extracts offline
python3 scripts/build_pilot.py --check      # verify digests, records and exports without executing submissions
python3 scripts/verify_legacy.py            # legacy evidence still matches the audit
python3 -m unittest discover -s tests
node --test tests/*.test.cjs
```

CI runs the same commands on every pull request, along with JavaScript syntax checks. See [the workflow](.github/workflows/verify.yml).

What a green run means:

- CI validates data and generated outputs. It does not run any agent, so it cannot confirm that a recorded outcome is what an agent produced.
- `verify_legacy.py` reports `PASS WITH KNOWN DEFECTS`. The defects are listed in `docs/audit/legacy-reconciliation.md` and stay in the published numbers on purpose.
- If you change source data under `docs/rounds/`, rebuild with `python3 scripts/build_logbook.py` and commit the generated files in the same pull request.

For Flight 01, run `python3 scripts/build_pilot.py` to rebuild from the published evidence. A proposed correction must preserve the original evidence and explain any revised outcome alongside it. Do not execute contributed or pilot solutions in a PR workflow.

Other limits

- The original June runner scripts predate [Pack 01](tasks/pack-01.md). They contain a fixed run date and call scaffold CLIs that must already be installed and authenticated. There is no one-command reproduction of any round.
- The repository has no licence file. Until the owner adds one, the terms for reuse and for contributions are undefined; raise this in an issue before investing significant work.

Do not describe a command or behaviour in documentation unless you ran it and it is committed.

## Reporting an error or disputing a result

Open an issue with the **Result correction or dispute** form. It asks for:

1. the claim, quoted, with the file or page where it appears;
2. the evidence that contradicts it: a path in this repository, or commands that show the discrepancy;
3. the correction you propose.

Before filing, check `docs/audit/legacy-reconciliation.md`. Defects already listed there, such as the Codex cost double-count and the execution score, do not need a new issue unless you have new evidence.

What can be settled depends on the round:

| Round | What a dispute can establish |
|---|---|
| Legacy series | Anything checkable against committed workspaces, patches and logs. Token figures for OpenCode and MiMo have no raw source here. |
| `field-14`, `browser-3` | Arithmetic and consistency of the published extract. Raw submissions and sessions are not public, so the outcome of an attempt cannot be re-examined from this repository. |
| New preregistered reports | Anything in the attempt records. |

How corrections are made (`METHODOLOGY.md` B9):

- The earlier value stays recoverable. The correction is published beside it with a date, a reason and the commit.
- Attempt records and legacy outcomes are not edited, except to redact private data.
- A change to legacy data must update `scripts/verify_legacy.py` and `docs/audit/legacy-reconciliation.md` in the same pull request.

**Private data.** If the problem is a leaked credential or personal identifier, do not quote the value. Name the file and the kind of data. The 12 legacy `agy` logs are redacted in the current tree only; git history is unchanged, and other legacy paths carry no guarantee.

## Submitting a task

Use [Pack 01](tasks/pack-01.md) as a worked example. Include a realistic partial fix that passes smoke and fails at least one critical external check.

A task submission contains:

- a fixture small enough to review in full, with only content you have the right to publish;
- a task statement that states the required behaviour without describing the fix;
- a verifier that exits zero only when the requirements are met, plus a committed log showing it fails on the untouched fixture;
- a reference change that makes the verifier pass, to show the task is solvable and the verifier is sound;
- a note on what the task is meant to discriminate, and any known ways to pass without solving it.

Preferred properties: the verifier checks behaviour that the task statement requires and nothing else; passing requires more than satisfying visible assertions literally; the task name describes the fixture as it is.

Changing a task that already has published results means a new task revision. Existing results stay tied to the old revision.

## Submitting a report

A new report is accepted only if it was preregistered and meets `METHODOLOGY.md` Part B. Before opening a pull request, confirm each item.

Work that was already run cannot be submitted as a report. It can be offered as a retrospective extract, which must state the limits in `METHODOLOGY.md` A2 on its page and publish no ranking; see `docs/rounds/README.md`.

**Protocol**

- [ ] The series definition was committed before the first attempt, and the commit is linked.
- [ ] Every configuration ran every task, or missing cells are listed with reasons.
- [ ] Prompt, verifier, timebox and task commit are identical across configurations.
- [ ] Each configuration states scaffold version, requested and reported model, provider, reasoning effort, tools, permission mode and caps.
- [ ] Execution order and concurrency are stated.
- [ ] The verdict was produced from the task's own verifier and tests, not from files the agent could modify.

**Attempts**

- [ ] Every attempt is included, including failed, invalid and repair attempts. Nothing was deleted or overwritten.
- [ ] First attempts are identified, and headline rates use only them.
- [ ] Each invalid attempt cites a cause declared in the series definition, with evidence.
- [ ] Each repair states what changed and why.
- [ ] Each attempt has its change set (including new files), agent log, verifier log, exit statuses and failure category.

**Numbers**

- [ ] Every rate shows its counts and an interval, and names the method.
- [ ] Comparisons are paired by task and report discordant counts.
- [ ] No ranking is given for configurations the series does not distinguish.
- [ ] Every telemetry value has a status (measured, estimated, unavailable, not comparable) and a source.
- [ ] No missing value is shown as zero or estimated from transcript size.
- [ ] Billed cost and list-price estimates are in separate columns, with the price source and date.
- [ ] Every aggregate can be recomputed from the attempt records in the pull request.

**Wording**

- [ ] Claims are limited to the configurations, versions, tasks and dates tested.
- [ ] Each claim states its evidence level (public and replayable, public extract, operator-attested).
- [ ] Rubric scores and LLM reviews are labelled as opinions and attributed.

**Privacy**

- [ ] No credentials, tokens, account identifiers, email addresses, machine names or absolute local paths appear in any file, including logs.
- [ ] Redactions are marked visibly and described.
- [ ] `python3 scripts/check_public_data.py` passes.
- [ ] You have the right to publish everything in the pull request.

State any conflict of interest in the pull request, for example employment by or sponsorship from a vendor whose product is compared.

## What will be declined

- Results from a private or undisclosed task set.
- Reports that omit attempts, or present a re-run or repair as a first attempt.
- Retrospective work presented as a preregistered report, or with a ranking.
- Summaries without per-attempt records.
- Cost or token figures without a source, or with gaps filled in.
- Edits that change published outcomes of the legacy series, retrospective extracts or the frozen pilot. Publish corrections alongside the original record.
- Rankings or headlines that the data does not support under `METHODOLOGY.md` B5.

## Review

A maintainer checks that CI passes, that the checklist holds, that aggregates follow from the attempt records, and that the wording stays within the evidence. Review is of the record, not a replication: acceptance means the report is complete and internally consistent, not that the maintainers reproduced it. Reports say whether anyone has independently replicated them.

## Changes to these rules

Changes to `METHODOLOGY.md` are proposed by pull request with a rationale. They apply to series preregistered after the change is merged. Earlier series keep the rules they were run under, and each report states which version of the methodology it followed.
