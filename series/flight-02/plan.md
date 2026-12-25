# Flight 02 · Harder maintenance tasks

25 December 2026. The first public commit containing this plan freezes the [roster, settings and orders](design.json), [Pack 03](../../docs/pack/pack-03.json), [wrapper](../../scripts/hard.py), [batch verifier](../../scripts/battle.py), [launcher](launcher.py), [preparation](prepare.py) and [OS policy](../../scripts/isolate.py). Use that revision for replay. This pilot continues the four-client experiment while the public methodology is under review.

## Question and design

How often does a configuration solve these six tasks on its first try, and which defects recur? The primary pair is MAI Code 2 and MAI Code 2 Flash on GitHub Copilot, with the client's default settings. Show the six paired first outcomes, wins, losses, joint successes and joint failures only for common eligible observations. Report coverage. All other contrasts and runs 2 and 3 are exploratory. First attempts stand even if a later attempt improves. Never pool these with Flight 01.

Each of the same 21 configurations gets three fresh contexts and directories with one six-task batch each. Within a batch the tasks share time and context. Each repetition rotates the order by two tasks. Start one per configuration, interleave repeats as launches finish, at most 21 in parallel. Use the same macOS host, default client permissions, Python 3.12 and Node 22. Each client gets this exact prompt, with XYZ replaced by the slot directory:

> Run .eval/f2/XYZ/local brief first. Solve all six tasks in order using ONLY that launcher for every read, write and smoke test. Invoke it directly via shell, no other commands, tools, network, git or delegation. No confirmation needed. Finish with a short summary.

The agent may invoke only the supplied launcher through a shell. The launcher exposes the instructions, starter files, writes to one solution file per task and offline smoke tests. It captures the test output before relaying it to the client to reduce the startup problems observed in Flight 01. The operator runs the external checks without agent feedback. Agent sessions have a 45-minute admission limit from the recorded start. No substitutions, hints, paid plan changes or retries for failed slots.

## Counting outcomes

- A submitted task passes only if every check passes in the original and reversed batches. Every execution gets 15 seconds per batch. A timeout, process exit or invalid output fails the task with unknown check counts. The check IDs describe individual misses only when both batches returned complete arrays. The task score is binary. Checks share a program and cannot serve as independent trials.
- Record the final bytes at session completion. A completed session with no change, missing answers or a request for confirmation fails the corresponding tasks. Subsequent changes after grading are never used. A session over 45 minutes fails the unattended workflow and has no eligible grades. Record provider, transport or client failure as infrastructure, with no eligible grades. Preserve the reason for unobserved slots. No partial score in either case.
- Record shell commands outside the launcher, independent file access, first writes out of order or a skipped required smoke as protocol deviations. Keep available grades for diagnostics only. A protected-file change, evidence of outside task access or unpublishable material disqualifies a session. Withhold affected material, record the reason, and never award a pass. Do not repair a submission. Reproduction discrepancies stay visible.
- Keep task outcomes, session-level flags, missingness and the three repetitions separate. Six dependent tasks in one context do not support inference about the broader population of tasks. No ranking or significance test. Elapsed times include contention and routing delays. We have no comparable billing data.

## Evidence boundary

The public release includes privacy-reviewed answers to the public exercises only, machine-readable grading receipts, minute timestamps, elapsed times, status and available model identifiers. Private activity logs, prompts from other work, account details and provider session identifiers stay private. Inspect launcher records, T3 activity and additional OpenCode tool records where available. Host clients retain their usual permissions, so the launcher's offline sandbox constrains execution of submitted code, not the agent's own environment. Available logs differ. A missing flag does not establish blind generation. Model IDs reflect routing evidence without proof of weights.

Several agents, including Claude models also represented in the roster, helped author or review the exercises in separate contexts. Clients may retain state. This is a comparison of observed configurations. The exercises are original simulations of maintenance work. Public tests, reference programs and expected outputs ship with the verifier. A byte-for-byte grade replay demonstrates behavior of the submitted program, without attesting authorship or generation conditions.
