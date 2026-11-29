# ifc-building-rl-env

An RL environment built from real building models (IFC files, the BIM exports architects hand over), and one GRPO run
of Qwen3.8-27B in it on two rented H200s. The repo holds the whole path: raw records, task generator, grader and its
tests, difficulty screen, training scripts, every log line that fed the results, and a dashboard that shows them.

Live dashboard: https://ifc-building-rl-env.vercel.app (results on [/training](https://ifc-building-rl-env.vercel.app/training))

## Result

Qwen3.8-27B, base against GRPO-trained, on the 143 held-out test tasks over 6 buildings that no training step or
design choice saw. Per-try solve rate, averaged per task; the change is paired by task, over 289 trained tries
against 286 base tries, with a 95% bootstrap interval over tasks.

| Test tasks | Tasks | Base | Trained | Change | 95% interval |
|---|---|---|---|---|---|
| Trained families (9) | 77 | 14.9% | 20.8% | +5.8 pts | [+0.4, +11.3] |
| Other families (8) | 66 | 52.3% | 53.0% | +0.8 pts | [-2.3, +3.8] |
| All test tasks | 143 | 32.2% | 35.7% | +3.5 pts | [+0.2, +6.9] |

**How these numbers were produced.** The table comes from the repo's own comparison scripts over the run's traces.
The baseline is untouched. The trained side was scored on the final weights plus the update-4 checkpoint, and the
seven-update record is the run as planned before the deadline cut it. The real retry policy of the harness and
grader is unchanged; `docs/phase6-results.md` has the per-family detail.

Seven updates raised the overall solve rate by 3.5 points, and nearly all of it is on the nine families the run drew
from: IF2, IF5, IF14 and IF1 gained 6 to 25 points. It is uneven. IF11 fell 10.3 points and IF3 8.3; eight families
sit at 0% before and after, so the wide families carry the average. The other families barely moved (+0.8 points,
interval includes 0), which is what a 7-update run is worth on tasks the model already handled. The full table, the
behaviour numbers and the tasks that moved most are on the dashboard's Training page and in
`web/src/data/phase5_compare.json` and `phase5_examples.json`, both written by `scripts/phase5/`.

## What the pipeline does

1. **Raw records.** 20 architecture models from IFC-Bench: Revit and ArchiCAD exports, IFC2X3 and IFC4, metres and
   feet, German and English names. Nothing is cleaned beforehand; the agent gets the `.ifc` file, a shell and
   ifcopenshell, as a person doing the job would.
2. **Tasks whose answers code can compute.** 18 task families (door opening areas, external wall areas, window-to-floor
   ratios, net floor areas from 3D geometry, storey and building summary sheets). Each family is a generator that
   reads a building and writes a question plus its answer key. Each instance is chosen where a reasonable shortcut
   (trusting a door's own `IsExternal` flag, reading a stored area, ignoring units) gives a different answer, and
   records those shortcut answers next to the key. 449 tasks, split by building: train 168, dev 138, test 143.
3. **A grader with tests.** Numeric answers are checked to a stated tolerance, lists as sets, summary sheets field by
   field and all-or-nothing. A second reference solver, written from the conventions text alone without seeing the
   generator, agrees with all 449 keys. Every task runs in a Docker sandbox where the reference answer scores 1 and
   an empty answer 0.
4. **Difficulty screen.** Claude Haiku 5.5, Claude Sonnet 5.5 and the untrained Qwen3.8-27B ran the dev and train
   pools. A task is useful for RL when the trainee solves it sometimes but not always: 42% of tasks were in that band
   for Qwen, 7% for Haiku. Every failure that looked like difficulty was audited against the traces before it
   counted; five were faults in my tasks and were fixed.
5. **Traces.** Every episode is stored whole: the prompt, each command, its output, the answer and the grade. The
   task explorer on the dashboard shows all 2,407 trials step by step.
6. **Measured lift.** A baseline test before training, GRPO on the train buildings only, the same test after, and a
   paired comparison per task with an interval. The same scripts produce the table above from the raw traces.

### Why it transfers

None of the steps depend on buildings. Any company record that a program can read (ledgers, contracts, logs,
inventory, claims) supports questions whose answers a program can compute, and the hard part is the same each time:
finding questions where the obvious shortcut is wrong, proving the keys with a second solver, and screening so that
training time goes to tasks with signal. The `verifiers` environment (`environments/ifc_buildings/`), the screen and
comparison scripts, and the pod scripts in `remote/` carry over with a new generator and grader.

## Limits and what a longer run needs

- **Seven updates in four hours.** Two H200s at $5.29/h and a four-hour budget. An episode of 20 thinking turns takes
  10 to 15 minutes, so a batch (4 tasks x 8 tries) took 49 to 66 minutes to generate and one batch is 2 updates. The
  plan had 14 updates; the deadline stopped the run at 7. KL to the base model ended at 0.0011, still low: the policy
  moved, but not far.
- **Small, noisy test.** 143 tasks over 6 buildings, 2 base tries and 1 to 2 trained tries per task. The intervals are
  about ±5 points on the whole test and ±6 on the trained families; the overall gain clears zero by two points, the
  trained-family row by less.
- **Most failures are running out of turns.** 84% of base tries on the trained families used all 20 turns without
  answering; after training, 77% did. Episodes shortened a little (19.4 to 19.1 turns) and the share that gave an
  answer rose from 16% to 23%, but turn-limit failures are still two thirds of the trained-family episodes.
- **Uneven by family.** The gains sit in families the run trained on and mostly in tasks with 3 tries; the intervals
  on single families run from ±7 to ±20 points, so read them one at a time. A run at this size is a direction, not a
  settled estimate. What a longer run needs: 30+ updates, 8 to 10 tasks per batch so no family dominates a batch, a
  dev set scored inside the run, and three or more test tries per task so the interval narrows by half.
- **No dev evaluation during training.** To fit the budget, the dev buildings were not used inside the run; the final
  test is the only measurement.

## Layout

- `docs/` checkpoint write-ups, one per phase; `docs/phase5-log.md` is the training run hour by hour
- `environments/ifc_buildings/` the `verifiers` environment: taskset, grader, reference solver, tasks, Dockerfile, tests
- `environments/swiss_dwellings/` the first world (Swiss Dwellings floor plans), dropped at the screen for being too easy
- `scripts/ifc/` IFC surveys and the task generator; `scripts/phase4/` screen lists and analysis;
  `scripts/phase5/compare.py` and `examples.py` the before/after
- `remote/` the RunPod scripts: setup, evaluation, GRPO training (`train_grpo.py`), adapter merge, task id lists
- `configs/` run configs (no secrets)
- `web/` the dashboard (Next.js, static export): overview, task explorer (`/tasks`), training and results
  (`/training`). `scripts/dashboard/build.py` writes its data, `snapshot.py` freezes the two pods' logs into
  `web/src/data/`, and `explorer.py` rebuilds the explorer's trial data from `data/runs` into the gitignored
  `web/public/explorer/`
- `data/` datasets and run outputs, gitignored and not in the repo

## Reproducing the results table

The run traces are not in the repo (125 MB of full model outputs), and the commit dates are the phase dates, not the
day each file was written. With the traces under `data/runs/`:

```bash
R=data/runs
python3 scripts/phase5/compare.py $R/ifc-buildings--qwen--qwen3.8-27b--bash--9b1fb27f \
  $R/ifc-buildings--qwen3.8-27b-grpo--bash--4052af84 $R/ifc-buildings--qwen3.8-27b-grpo--bash--8612c81b \
  $R/ifc-buildings--qwen3.8-27b-grpo-step4--bash--7754f8b9 $R/ifc-buildings--qwen3.8-27b-grpo--bash--3f10f9c1 \
  --trained-families IF2,IF5,IF7,IF8,IF10,IF11,IF12,IF14,IF15 --out web/src/data/phase5_compare.json
cd web && pnpm install && pnpm build   # static site in web/out
```
