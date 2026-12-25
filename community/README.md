# Submit a configuration

Use this inbox for **contributor extracts** from public exercises. One JSON file covers one configuration and every planned attempt. The validator reads data offline. It never runs the entrant's code, downloads artifacts or adds a score to the site.

## Before running

Read the [contribution checklist](../CONTRIBUTING.md) and commit a [series plan](../templates/series.md) before the first attempt. Include the task revision, settings, schedule, budget, invalid causes, evidence policy and comparison rules. A new configuration needs a plan that includes it. Keep exploratory runs separate.

From the repository root, create a working file outside the checkout. Python 3.11+ is sufficient.

```sh
python3 scripts/community.py init ../entry.json --series trial --config node-agent \
  --pack pack-01 --pack pack-02 --repeats 3
```

This creates 18 pending slots for six tasks. Omit the pack flags to use Pack 01 alone. The command refuses to overwrite a file. Use short lowercase slugs for the series and configuration.

Fill in the full 40-character plan commit, the per-attempt timebox in seconds and the fixed concurrency. Every setting needs a short public label. Record the scaffold in `agent` and its version in `version`. Use `none` for explicitly disabled settings and `unknown` for missing information. Put exact command details and price tables in the plan. List only preregistered infrastructure causes under `invalid_reasons`. The available codes are `provider-outage`, `login-failed` and `harness-startup`.

## Record every attempt

Give each attempt a clean [workspace](../tasks/pack-01.md). Review submissions and follow the isolation instructions before grading. Preserve the actual JSON receipt even if grading fails. Copy its complete object into the matching row's `receipt` field. Keep the two pack digests unchanged.

| Outcome | Reason | Receipt and verifier exit |
|---|---|---|
| `pass` | `null` | Passing receipt and 0 |
| `fail` | `wrong-change` or `no-change` | Failing receipt and 1 |
| `fail` without a score | `timeout`, `protected-file-change`, `execution-error` or `no-change` | No receipt. Exit 2 if the verifier refused a submission, otherwise null if unrun |
| `invalid` | A declared infrastructure cause with supporting evidence | No grade or verifier run |
| `missing` | Short public explanation | Leave all run fields at their initial values |

- For each attempted run, record UTC times such as `2026-01-02T03:04:05.123Z`, the reported model and the agent exit code. Keep the last two null if unavailable. Hash the sanitized agent or launcher log and, whenever grading ran, the verifier log. Use lowercase SHA-256 of the exact evidence bytes. Each receipt already includes the solution digest.
- The draft lists planned attempts in order for each task. Keep every failure even if a later repetition passes. Add extra rows after the planned slots with consecutive numbers for that task. A `replacement` names its invalid `parent` by attempt number. A `repair` names its original pass or failure and explains the `change`. Preserve the original.
- Keep unknown metrics `unavailable` with null value and source, including on invalid runs. For known values provide a short source label. Token components are nonnegative integers. Dollar amounts are decimal strings, e.g. `"0.014"`. Use `measured` or `not-comparable` for token components and billed USD. Only `estimated_usd` takes `estimated`, with a source pointing to the assumptions in the plan.

## Validate and submit

```sh
python3 scripts/community.py validate ../entry.json
python3 scripts/check_public_data.py ../entry.json
```

After review, add the file as `community/submissions/trial--node-agent.json`, using your own `series--config.json` pair. Run `python3 scripts/community.py validate` with no arguments to check the whole inbox. Exit 2 signals a rejected extract. Filenames, settings and evidence must exclude machine names, private paths, URLs, credentials and account or session IDs. The privacy scan is heuristic. Inspect decoded strings manually too.

In the PR, link the plan and public evidence, describe exclusions and redactions, and declare relevant conflicts. Never include a private session dump. Maintainers must compare the declared plan, actual chronology, settings, source, sanitized logs, receipt replay and licence terms. JSON validation checks consistency with this checkout and other submitted files in the same series. It cannot authenticate the agent, verify a digest against an absent artifact, detect an unreported run or prove preregistration. The extract alone cannot satisfy [Part B](../METHODOLOGY.md#part-b-prospective-policy-for-new-reports).
