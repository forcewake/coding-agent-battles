# Flight 01 · Can an agent repeat the change?

25 December 2026 · [Current results by run](../../docs/pilot/README.md) · [CSV](../../docs/pilot/attempts.csv) · [JSON](../../docs/pilot/results.json) · [Evidence](evidence/)

**The planned comparison has zero eligible pairs out of four.** We asked whether changing Hy4 Flash from high to none changed first-run passes on four original tasks. Both first sessions broke the launcher rule. High listed the workspace. None listed it and tried a no-op edit of the launcher. The protected files were unchanged. The [plan](plan.md) excludes both sessions from the strict comparison. There is no estimate, confidence interval or significance test for that question. A later run cannot fill the gap.

## What the first runs exposed

The original diagnostic tally was 4/4 for high and 3/4 for none. [None's test suite](evidence/hy-none/r1/BB-016/tests.py) used Python's `object()` to create an unknown booking ID. Our frozen judge forbade that name without naming it in the brief. The supplied smoke test accepted the file. The judge rejected it before trying a calendar.

We [replayed every submitted suite](booking-review.json) with just that restriction lifted. None's first score changed from 0/16 to 16/16 checks. The same thing happened to high on run 3. The only first-run difference on the original tasks disappears under the revised rule. Some other suites still missed real defects. See [the revision and its limits](../../tasks/booking-review.md). This is a post-hoc check on the existing files. The original receipts stand.

## What a real miss looks like

[DeepSeek V4 Pro's second suite](evidence/pro/r2/BB-016/tests.py#L36-L46) checked a booking **inside** an existing one. It missed the opposite direction. If a room is booked from 10 to 20, a new booking from 5 to 25 covers the whole reservation. A [faulty calendar](../../tasks/BB-016-test-design/judge.py#L222-L224) checks only whether one of the new endpoints falls inside the old reservation. Neither does. The suite let that calendar pass.

The [second receipt](evidence/pro/r2/BB-016/receipt.json) shows 15/16 with a critical miss, unchanged in the correction study. The [third suite](evidence/pro/r3/BB-016/tests.py#L12-L20) checks that exact 5-to-25 case and [passes 16/16](evidence/pro/r3/BB-016/receipt.json). These were separate attempts without feedback. All three Pro runs are diagnostic because the client read launcher files directly.

## Other comparisons to inspect

- **Same grade, different failure.** MAI Code 2 and DeepSeek Flash max each passed the range task twice. MAI stumbled over an omitted stride. DeepSeek overflowed on a huge range. A [separate replay of all 12 process exits](range-exits.md) isolates the inputs and includes a command to repeat the investigation.
- **Inventory.** [MAI Code 2 Flash](evidence/mai-fast/r1/BB-013/receipt.json) missed seven checks on run 1, including a backdated retry before the cutoff. The later two runs both passed. The logbook retains all three.
- **Large ranges.** [Hy4 high](evidence/hy-high/r1/BB-018/receipt.json) returned a batch with two misses. [Hy4 none](evidence/hy-none/r1/BB-018/receipt.json) exited before returning a batch. Both fail the task. Only the first receipt can identify individual misses. BB-018 was last in run 1, fourth in run 2 and second in run 3. This design cannot separate position from repetition.
- **Interaction.** GPT-6.2 Sol [asked for confirmation](evidence/sol/r2/attempt.json) in runs 2 and 3 and submitted nothing. Those are failures under the planned unattended workflow. They tell us little about the code we might have received in an interactive session.

The [matrix](../../docs/pilot/README.md) lists first attempts and repetitions in roster order. It splits [the four original tasks](../../tasks/pack-01.md) from [two adaptations of published fixes](../../tasks/pack-02.md). A task passes only when every check succeeds in both orders. Multiple configurations clear whole columns. Six short exercises cannot support a global ranking.

## What ran

- We committed the [design](design.json) and pinned the tasks, checks, runner and rotations at [92f8aa5](https://github.com/forcewake/coding-agent-battles/commit/92f8aa5b777a7ed29c5d9a9b1f3660dea5739580) at 14:55:52 UTC. The first dispatch followed at 14:56:11 UTC.
- The [scope amendment](amendment.md) at [8a8ca9e](https://github.com/forcewake/coding-agent-battles/commit/8a8ca9e75ee06fb3cf10cb33b2ad28d1c12b7229) at 15:01:06 UTC followed some early returns. The first of eight added configurations was dispatched at 15:01:24 UTC. These additions are exploratory. [Nine withdrawn routes](withdrawn.json) account for fourteen unsuccessful starts, all before any submission. They have no grades. No scored sessions were removed.
- The [active roster](roster.json) has 21 configurations across four clients. Each gets three fresh contexts and directories. Each context gets one 30-minute budget for six tasks, with the order rotated by two places on each repeat. A new run starts when its preceding run has finished. Launches overlap across configurations. For Hy4 we dispatched high first in run 1 and none first in runs 2 and 3. The last two requests in this pair were nearly simultaneous.
- The operator inspected the available request and activity records. Published start times are truncated to UTC minutes. Times above come from operator records. Raw logs remain private. Provider queues, inherited client state and host load vary. Compare elapsed times only as session descriptions. We have no comparable billing data.
- The [pilot](../../METHODOLOGY.md#a3-flight-01--planned-pilot-before-policy-adoption) took place before adoption of the prospective policy. Agents helped author and review the tasks in separate contexts. Public tasks and prior upstream fixes may be familiar to participants.

## How to read an attempt

Each `evidence/<configuration>/r<run>/attempt.json` records client observations and lists missing files. Each submitted task has the exact editable file and a receipt. A [receipt](evidence/hy-high/r1/BB-013/receipt.json) binds its results to the task and solution digests. No private work tasks, session exports or account identifiers are needed to regrade the files.

- `complete` means the session ended with no observed instruction violation. It says nothing about whether the code passed. `protocol` marks the entire session as diagnostic. Flags distinguish directory listings, launcher reads, attempted edits, direct edits, shell output and output filtering. Even printing an exit code outside the launcher counted.
- `activity` lists the available evidence sources. We checked first-write order, protected bytes and the latest submitted digest against the launcher where available. In [GLM run 3](evidence/go-glm/r3/attempt.json) the agent edited the permitted SQL file directly. Applying the recorded edit to its previous submission reproduces the final digest observed by two smoke checks. This run is diagnostic. T3 tool visibility varies. OpenCode also supplied local tool records. The host clients could access other files. We could not enforce blind generation or rule out prior exposure. Absence of a flag is weak evidence.
- `reported` is a client-reported identifier where available. A null value leaves the requested route as the only identifier. None of these fields proves the model weights served. OpenCode client records showed version 2.6.7. Other client builds are unverified.
- Node failed to start in some Claude smoke checks. This reduced the feedback available to those sessions. External grading ran separately. Every process-failure receipt captures an observed exit without inventing failed check IDs.
- The CSV includes all scheduled task positions. `outcome_type` distinguishes a scored batch, rejected file, process exit, timeout, non-submission and missing observation. The frozen receipt's check columns describe the original judge, even for rejected files. Exclude `file-rejected` when counting actual test misses. `review_passed` contains the separate BB-016 study. Receipt paths are relative to [evidence](evidence/).

## Verify from the repository root

Open [the viewer](../../docs/pilot/index.html) locally after checkout. Pick any two configurations and use “Link to this comparison” to share the pair. For example, [MAI Code 2 and DeepSeek Flash max](https://forcewake.github.io/coding-agent-battles/pilot/#a=mai&b=ds-max) each failed a different repetition of the range task. For static validation, use Python 3.11+ and Node 20+. These commands check the pack pins, exported data and study consistency without executing submissions.

```sh
python3 -B scripts/build_pilot.py --check
python3 -B scripts/check_public_data.py
python3 -B -m unittest discover -s tests -p test_flight_freeze.py
```

**The next commands execute submitted code.** Inspect the files first and use a disposable host. We tested on macOS with Python 3.12.7 and Node 22.23.2. The [OS sandbox](../../docs/isolation.md) applies to smoke tests and grading. The Linux backend is unverified. CI checks the archive statically and runs authored controls. Full replay is opt-in.

```sh
python3 -B scripts/replay_flight.py --config hy-none --repetition 1 --task BB-016
python3 -B scripts/replay_flight.py
python3 -B scripts/booking_review.py > ../booking-review.json
cmp ../booking-review.json series/flight-01/booking-review.json
```

A matching failure counts as a successful reproduction. A skipped pair has no receipt. Run the static check first to verify the expected coverage. Replay can establish how the published code behaves. It cannot verify the generation history or independently authenticate a participant.

[Dispute a result or submit a configuration](../../CONTRIBUTING.md) · [Contributor format](../../community/README.md)
