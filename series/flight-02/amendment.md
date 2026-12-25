# Flight 02 · Removing the agent deadline

On 25 December 2026 at about 19:07 UTC, the operator requested a view without a deadline for the agent. This was a **post-hoc change**. The [interim report](https://github.com/forcewake/coding-agent-battles/blob/cb963334c5735187221278534c0aa44658e3150b/docs/hard/README.md) already showed 61 of 63 sessions, including two that exceeded the original limit. Their durations were known. The external grader had yet to evaluate their twelve programs. Their third sessions were already running.

The [frozen plan](https://github.com/forcewake/coding-agent-battles/blob/fe18219f08b5ec832e282cbad179b35bbc911b2e/series/flight-02/plan.md) remains available. The prompt never imposed a deadline on the client. The old rule decided whether to admit the whole session after it ended. We kept the final submitted bytes, model settings and task orders. We issued no replacement attempts, hints or corrections.

## What changed for readers

The [matrix](../../docs/hard/index.html) opens without an agent deadline. Choose **Original 45 min** or open the page with `#view=planned` to apply the original rule. This hides scores for every session over 2,700 seconds, even if it submitted some tasks earlier. A session ending exactly at 2,700 seconds qualifies. Duration includes contention and routing delays.

The [results table](../../docs/hard/README.md#all-runs) marks the affected runs with ‡. The [CSV](../../docs/hard/attempts.csv) gives the final session and task outcomes in `status` and `outcome`. The last two columns, `planned_status` and `planned_outcome`, apply the original rule. Both show `timeout` for all six tasks in an excluded session. Scores and digests refer to the final programs. In [JSON](../../docs/hard/results.json), ignore `results` wherever `planned_status` is `timeout` to reproduce the original analysis. Each view uses the same snapshot.

## What the two known overruns changed

| Session | Original record | Final files | Use |
|---|---|---|---|
| DeepSeek V4 Pro Max, run 2 | [Over 45 min](https://github.com/forcewake/coding-agent-battles/blob/cb963334c5735187221278534c0aa44658e3150b/series/flight-02/evidence/pro/r2/attempt.json) | [3 of 6 passed](evidence/pro/r2/) | Exploratory comparison |
| GLM-5.3 High, run 2 | [Over 45 min](https://github.com/forcewake/coding-agent-battles/blob/cb963334c5735187221278534c0aa44658e3150b/series/flight-02/evidence/go-glm/r2/attempt.json) | [3 of 6 passed](evidence/go-glm/r2/) | Diagnostic only |

Both passed editor reconciliation, cloud billing and offline synchronization. DeepSeek missed one [settlement check](evidence/pro/r2/BB-019/receipt.json) and eight [dispatch checks](evidence/pro/r2/BB-024/receipt.json). GLM's programs timed out on both tasks. Both resolver programs timed out. GLM used shell commands outside the launcher and attempted an edit that failed. Its protected files were intact.

## What stays fixed

A third session crossed 45 minutes. [DeepSeek V4 Pro Max, run 3](evidence/pro/r3/attempt.json) hit the OpenCode Go quota after 46 min 56 s. The launcher had recorded writes for all six tasks and smoke attempts for five. The provider interruption left the whole session ungraded in both views. The two marked ‡ in the table are the only **completed** sessions affected by the rule change.

Each submitted program still gets **15 seconds per execution batch**, in the original and reversed input orders. A program timeout fails that task in both views. Infrastructure failures and disqualifications stay ungraded. Protocol flags still exclude a session from paired comparisons. The primary MAI Code 2 versus MAI Code 2 Flash comparison always uses the original first-run rule. Both sessions qualified. All other comparisons are exploratory.
