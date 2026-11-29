# Phase 6: results

The final test ran on the trained model at 17:24-18:32 on 29 Nov, on both pods, through the same harness and grader
as the baseline. Read this together with `web/src/data/phase5_compare.json` (the table, per family, with intervals)
and `phase5_examples.json` (behaviour and the tasks that moved most).

## What was measured

143 held-out test tasks, 286 base tries and 289 trained tries. The baseline ran 2 tries per task; the trained model
ran 1 try on the 66 other-family tasks, 2 on most trained-family tasks, and 76 tries on the update-4 checkpoint while
training continued on the other pod. Solve rate is averaged per task and the
difference is paired, so the counts do not favour either side.

| Test tasks | Tasks | Base | Trained | Change | 95% interval |
|---|---|---|---|---|---|
| Trained families (9) | 77 | 14.9% | 20.8% | +5.8 pts | [+0.4, +11.3] |
| Other families (8) | 66 | 52.3% | 53.0% | +0.8 pts | [-2.3, +3.8] |
| All test tasks | 143 | 32.2% | 35.7% | +3.5 pts | [+0.2, +6.9] |

## What moved

The gain is where the run aimed. IF2 went from 9.4% to 25.0% (+15.6, interval [+3.1, +31.2]), IF5 from 27.8% to
51.9% (+24.1, [+7.4, +40.7]), IF14 from 25.0% to 50.0% (+25.0, [+16.7, +33.3]) and IF1 from 93.8% to 100% (+6.2).
IF7 and IF12 moved 5.6 and 5.0 points, both with intervals through zero.

Behaviour moved the same way. On the trained families, episodes using all 20 turns without answering fell from 84% to
77%, the share that gave an answer rose from 16% to 23%, and output tokens fell from 10,797 to 9,943 per episode.
Turns per episode barely changed (19.4 to 19.1): training bought answers, not speed.

## What did not

- **IF11 fell 10.3 points** (23.1% to 12.8%, interval [-19.2, -2.6]) and IF3 8.3. IF11 is the loss that reads clearly;
  its tasks are dense facade queries where the trained model answers sooner and wrongly.
- **IF8 fell to 0%** from 11.1% on 9 tasks: its two solved tasks stopped being solved.
- **The other families barely moved** (+0.8, interval through zero). They sit at 52% before training, and 7 updates on
  9 other families is not enough to shift tasks the model already half-solves.
- **Six families are at 0% before and after** (IF10, IF13, IF15, IF16, IF17, IF18), and IF4 is at 100% on 6 tasks.
  They carry no signal either way and hold the average down; a task-selection pass over them is the next thing to do.

## How far to trust it

- The overall interval clears zero by two points and the trained-family interval by 0.4. Neither is a settled
  estimate at 3 tries per task at most; the honest read is a direction with a wide margin.
- The pre-unpaired task, `IF8-wbdg_office-12`, has no trained try and is left out of the pairs, which is why the table
  carries 143 tasks and the comparison 142.
- One run, one model, one domain, and a four-hour budget. Nothing here says how far the method scales; it says the
  direction moved once, and how much of it the noise covers.

## What a longer run needs

30 or more updates, 8 to 10 tasks per batch so no family dominates, a dev score inside the run so a bad step is
visible before the test, and 3 or more test tries per task so every interval halves.
