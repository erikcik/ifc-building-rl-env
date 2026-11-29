# Phase 4c: building a task pool with real difficulty variance

Checkpoint 4c, 29 Nov 2026. Goal: a task pool whose per-task solve rates actually spread out, for our trainee and for
a frontier model, with every answer key independently checked. The raw numbers are in `data/phase4_ifc2/`
(gitignored run data); `scripts/phase4/variance.py` produces them from the run traces.

## What changed in the environment

- **20 buildings instead of 10**: the other 10 IFC-Bench architecture models were added. `sixty5` (342 MB) and the
  GIS-only model were left out.
- **Split by building**: train 168 / dev 138 / test 143 tasks over 9 / 5 / 6 buildings. No building appears in two
  splits. Nothing trains on test and no decision used test results. 15 of the 143 test tasks do have earlier
  screening trials (Claude and Qwen3.8-27B, 104 trials): 7 from Phase 4b, when all 10 buildings were one dev set, and
  8 from `fantasy_hotel_2`, screened before it moved to test. The final before/after reports the 143 tasks and the
  128 never-screened ones separately.
- **12 new families (IF7–IF18)**, on top of the IF1–IF6 baseline. Every rule a task depends on is a definition in the
  conventions. Each instance is chosen where a reasonable shortcut gives a different answer, and records its traps and
  the shortcut answers in `meta`:

  | Family | Question | Traps it carries |
  |---|---|---|
  | IF7 | total opening area of the doors on a storey | curtain-wall doors, feet, mm |
  | IF8 | net side area of the external walls on a storey | IsExternal on the type, area source, feet |
  | IF9 | space bounded by the most doors | duplicate boundary records |
  | IF10 | spaces with a window-to-floor ratio under 10% | windowless rooms count, duplicates, units |
  | IF11 | doors narrower than 0.90 m (list) | curtain-wall doors, units, long all-or-nothing lists |
  | IF12 | doors on a storey that are in external walls | the door's own IsExternal disagrees with its wall |
  | IF13 | window-to-wall ratio of a storey | walls that span storeys, the windows' own flags |
  | IF14/15 | net floor area where the model records none | must be computed from 3D geometry |
  | IF16 | storey summary sheet (4–5 fields, all-or-nothing) | the traps above, stacked |
  | IF17 | whole-building summary sheet (5–6 fields) | every trap the building holds |
  | IF18 | facade sheet of a storey (6 fields) | walls that span storeys hit several fields at once |

- **Checks**: an independent reference solver, written by a separate agent from the conventions text only (it never
  saw the generator), agrees with all 449 keys. All tasks validate in Docker sandboxes (reference answer scores 1,
  empty answer 0). The grader's 7 test functions pass (35 tests together with the Swiss Dwellings suite).

## What the checks caught

Every failure that looked like difficulty was audited before it was counted. Five problems were mine, not the
models':

1. **A double ft²→m² conversion** in IF10 on the feet model. The independent solver caught it.
2. **A storey identity check** (`is` on ifcopenshell wrappers, which are new objects per lookup) silently dropped
   whole families when the storey map changed. A regenerate-and-diff check caught it.
3. **A grader gap**: "none" was not read as an empty set for list answers.
4. **Ambiguous wording** in the summary sheets: "external_doors (how many of those doors…); door_area (…of those
   doors)". Haiku read the second "those doors" as the external doors and failed door_area on most building
   summaries. That looked like difficulty (35% solved) and was not. Each field now names its set; re-screened, the
   building summary is 92%.
5. **"The whole building"** in a file that holds three buildings (`city_house_munich` models its two neighbours).
   Haiku answered for the row house, which is the natural reading. The task now names the building.

The rest of the misses are genuine: the reference and Haiku's own notes agree on the facts (e.g. it states the other
six doors are 0.864 m wide, then leaves them out of "narrower than 0.90 m").

## Results

Train + dev tasks only (test untouched), 12 turns for the Claude models, 20 for Qwen (at 12 it mostly runs out of
turns, which hides the spread). "In band" means 2–70% of tries solved for a frontier model (what a lab keeps) and
"some but not all tries" for our trainee (where GRPO gets a signal). p(1−p) is the reward variance a group of tries
on a task carries, averaged over tasks; it is 0 for tasks solved never or always, and at most 0.25.

| Model | Tasks × tries | Mean solved | In band | Never | Always | Mean p(1−p) |
|---|---|---|---|---|---|---|
| Qwen3.8-27B, before training (trainee) | 31 × 4 | 23% | **13 (42%)** | 16 | 2 | **0.087** |
| Claude Haiku 5.5 (frontier proxy) | 150 × 4 | 91% | 11 (7%) | 4 | 124 | 0.030 |
| Claude Sonnet 5.5, on Haiku's 20 hardest only | 20 × 2–6 | 97% | 1 (5%) | 0 | 17 | 0.025 |

Spread of per-task solve rates (number of tasks):

| Model | never | 25–49% | 50–74% | 75–99% | always |
|---|---|---|---|---|---|
| Qwen3.8-27B | 16 | 7 | 4 | 2 | 2 |
| Claude Haiku 5.5 | 4 | 5 | 6 | 11 | 124 |
| Claude Sonnet 5.5 (hard subset) | 0 | 0 | 1 | 2 | 17 |

**Difficulty follows the number of traps in a task**, for both models, and the tier is a property of the data that is
known before any model runs:

| Traps in the task | Haiku: tasks, mean solved | Qwen: tasks, mean solved |
|---|---|---|
| 0 | 44 tasks, 100% | 10 tasks, 35% |
| 1 | 71 tasks, 92% | 14 tasks, 21% |
| 2 or more | 35 tasks, 78% (4 never) | 7 tasks, 11% |

On the 31 tasks both ran, Haiku solved 87% and Qwen 23%.

### What catches each model

- **Qwen** runs out of turns: its code crashes on misremembered IFC attribute names, and multi-step families (IF7,
  IF12, IF13) are at 0% before training.
- **Haiku** follows every stated rule when a task has one trap, and slips when traps stack: on storey summaries with 2+
  traps it solved 32% (4 of 7 never). Its never-solved tasks all combine curtain-wall doors (part of a curtain wall, so not
  contained in the storey directly) with other traps, or walls that span storeys.
- **Sonnet** handles curtain-wall doors, units, type-inherited flags and geometry. Its only misses (4 of 56 tries on the
  hard subset) are one trap class: **walls that span storeys**. Revit models a wall once on its base storey, so the
  windows and doors of upper floors sit in a lower storey's wall. A question about "the storey's external walls"
  must include them; Sonnet sometimes counts only the storey's own windows. With 6 tries: 4/6 on a storey summary
  (inside the labs' band), 5/6 on a facade sheet and a window-to-wall ratio, 6/6 on the building where 32 such
  windows make the issue hard to miss.

## What this means

- **For training Qwen (Phase 5): the variance is there.** 42% of tasks give a GRPO signal (p(1−p) 0.087, three times
  Haiku's), spread over every family. The 52% never solved at 20 turns are the next tier up as it improves.
- **For a lab: a small frontier band, with a known recipe to grow it.** The pool now spans the full range for a small
  frontier model (Haiku: never → always, 11 tasks in band). For a Sonnet-class model only the cross-storey trap
  works, and only 3 of the 20 buildings carry it (4351, fantasy_office_building_1, samuel_macalister). Growing the
  frontier band means more buildings with that kind of structure (multi-storey Revit walls, the kind firms hold in
  exports), and deliverables that stack it with the other traps.
- **The audit matters as much as the screen.** Two of the "hardest" signals in this round (building summaries at 35%,
  a city-house task at 0%) were my wording, not the models. Every failed field was checked against the files before
  it was counted.

**Budget:** this round was billed **$13.83** (OpenRouter balance $15.58 → $1.75). Measured from the balance around each
batch:

| Batch | Billed |
|---|---|
| Haiku screen, IF1–IF11 (272 tries) | $1.10 |
| Haiku screen, IF12–IF16 (292 tries) | $2.10 |
| Qwen screen (136 tries, 20 turns) together with Haiku's IF17, re-worded summaries and the city-house re-run (200 tries) | $6.21 |
| Sonnet, Haiku's 13 hardest (26 tries) | $1.81 |
| IF18 on Haiku (28) and Sonnet (14) | $1.01 |
| Sonnet confirmation, 4 tasks × 4 | $1.36 |
| smoke test and billing lag | $0.24 |

Phase 4 in total: $20.62 → $1.75, i.e. **$18.87 of the $20**. Paid runs stop here.
