# Phase 4: difficulty screen

Checkpoint 4, 29 Nov 2026. Dev tasks only, run through OpenRouter in Docker sandboxes with the `bash` harness.
The raw numbers are in `data/phase4/screen.json` (gitignored run data); the dashboard (`web/`) shows them.

## Round 1, Swiss Dwellings: the environment is too easy

| Round | Model | Tasks × tries | Tries solved | Tasks in the useful band | Solved every time | Cost |
|---|---|---|---|---|---|---|
| v1 (F1–F6) | Claude Haiku 5.5 | 19 × 8 | **97.4%** | **0** | 16 / 19 | $0.12 |
| v1 (F1–F6) | Qwen3.8-27B, before training | 7 × 8 | **100%** | **0** | 7 / 7 | $0.23 |
| v2 prototypes (F7–F9) | Claude Haiku 5.5 | 30 × 4 | **100%** | **0** | 30 / 30 | $0.14 |
| v2 prototypes (F7–F9) | Qwen3.8-27B, before training | 18 × 4 | **100%** | **0** | 18 / 18 | $0.48 |

The useful band is where some tries pass and some fail. For a lab's frontier model that's a per-try rate of 2–70%;
for training our own model, anything except never or always. **Not one task landed in it for either model.**

What this means:

- **For labs:** if the cheapest Claude model solves 97–100%, frontier models will too. By the criteria from §5.4
  of the guide, a lab would discard every task.
- **For our training run:** Qwen3.8-27B already solves everything, so every GRPO advantage would be 0 and RL
  would have nothing to learn. Phase 5 on these tasks would be wasted money.

**Budget:** Phase 4 spent **$1.37** of the $20 (OpenRouter balance $20.62 → $19.25). The two v1 pilots were
stopped early, once the signal was clear (Haiku after 163 tries, Qwen after 79). The v2 Qwen run was cut off at
76 of 120 tries when the session ended. The Sonnet 5.5 check slice was skipped: with Haiku near 100% it could only
confirm the result.

## Why

**The conventions hand the model the exact recipe.** For example: "touches = `area.buffer(0.10).intersects(opening)`".
Each task then becomes translating a precise spec into pandas, which current models do almost perfectly.

- **Making the recipes longer didn't help.** The v2 prototypes add a building-code daylight check (window width
  from the minimum rotated rectangle × height ≥ 10% of floor area), graph connectivity (rooms you must walk
  through) and a ranking of every apartment on the site. Both models still solved them all. Their keys are
  correct: the independent reference solver agrees on all 142 v2 dev tasks.
- **Haiku's only misses were reading errors, not reasoning errors.** On door-path tasks it twice answered the
  largest room's *area* (45.86, 32.02) instead of the door count. It was also off by two on two apartment counts.

## Options

| | What changes | Why it could work | Risk / cost |
|---|---|---|---|
| **A. Switch the world to real IFC files** (the BIM exports architects make; the IFC-Bench models from Phase 1) | tasks over raw `.ifc` files with ifcopenshell, no clean CSV | Difficulty comes from real heterogeneity, not recipes: areas stored in different places per exporter, missing door–room links, units, German and English names. The IFC-Bench paper measured a code agent with GLM 4.7 (355B) at **56%** and GLM 4.5 Air at **26%** on such files. It's also exactly your employer's kind of data. | Only 22 projects (51 models), plus 224 sparser TUM models, so the held-out test set is small. Phases 2–3 would need redoing for IFC (the method and code carry over). |
| **B. Keep Swiss Dwellings, remove the recipe** | ask the way a client would ("which bedrooms fail the daylight rule?"), keep only tasks whose answer is the same under every reasonable method | attacks the actual cause | v2 showed the matching is mostly simple geometry, so the gain may be small, and "reasonable method" is hard to pin down fairly |
| **C. Building-level audits** | one task = the full list of failing rooms in a whole building under 3–4 rules | difficulty is tunable by size; this is realistic audit work | a code-writing agent doesn't make independent errors per room the way a person does, so the solve rate may stay high |
| **D. A smaller model to train** (e.g. Qwen3.5-4B or 9B) | same tasks, weaker trainee | quickest way to show the RL pipeline working (gain on held-out sites) | says little to a lab: the tasks are still too easy for their models |

**Recommendation: A**, screened cheaply before any training spend. Build ~5 IFC task families on 3–4 projects, run
the same Haiku + Qwen screen (well under $2), and only continue if tasks land in the band. **D can run alongside**
as a cheap proof that the training pipeline works, clearly labelled as a pipeline demo, not a lab-grade
environment.

## What was built in this phase

- `scripts/phase4/make_lists.py`: the 100-task pilot, the 12-task calibration set and the 30-task slice.
- `scripts/phase4/analyze.py`: per-model, per-family statistics → `screen.json`.
- `scripts/phase4/families_v2.py` + `tasks_v2/dev.jsonl` (142 tasks): the v2 prototypes, available as
  `--env.taskset.variant v2`. The reference solver covers them (142 / 142 agree), and `grading.py` gained a `text`
  answer type (28 grader tests pass).
- `web/`: the Next.js dashboard with the screen results.

## Round 2, Option A: real IFC building models

Checkpoint 4b, 29 Nov 2026. Same screen method, new world: the architects' own BIM exports instead of a cleaned CSV.

### What was built

- **World:** 10 real IFC models from IFC-Bench (`duplex`, `fzk_house`, `smiley_west`, `4351`, `fantasy_hotel_1`,
  `digital_hub`, `ac20`, `dental_clinic`, `wbdg_office`, `fantasy_office_building_3`). They are exports from
  Revit (2011, 2019, 2024; two from the German edition) and ArchiCAD, 4 in IFC2X3 and 6 in IFC4, and one (`4351`)
  is in feet. One model per task is staged at `/workspace/model.ifc` in the `ifc-buildings-agent:0.1` image (Python 3.12, ifcopenshell 0.8.4, pandas).
- **Conventions are definitions, not recipes.** They say what counts (an element is on a storey if it is contained
  there directly or through a space; doors inside a curtain wall count on its storey; convert from the model's
  units), but not how to find it in the file. Finding it is the work.
- **Six families, 140 dev tasks** (`scripts/ifc/families.py`, keys computed by ifcopenshell inside the image):

  | Code | Question | Answer |
  |---|---|---|
  | IF1 | How many doors are on storey X? | integer |
  | IF2 | How many doors on storey X are narrower than 0.90 m? | integer |
  | IF3 | Net floor area of space X (by GlobalId) | number, m² |
  | IF4 | Which two spaces does door X connect? | set of GlobalIds |
  | IF5 | Total net floor area of all spaces on storey X | number, m² |
  | IF6 | How many windows bound space X? | integer |

- **Checks:** `scripts/ifc/reference.py` is an independent solver that walks the raw IFC relationships instead
  of ifcopenshell's helpers. It agrees on **140 / 140** keys. The first version disagreed on 3 door counts, all
  caused by doors nested inside curtain walls. The fix was to state the rule in the conventions and implement it
  in both solvers. The grader gained a `text_set` type for GlobalId sets (case-sensitive, any separator), and
  its tests pass.
- **Package:** `environments/ifc_buildings/` (taskset id `ifc-buildings`), run with `configs/screen_ifc.toml`.
  It has no `validate()` yet (reference in the sandbox), unlike the Swiss package.

### Result: real headroom for Qwen, still easy for the frontier model

36 tasks (6 per family, spread over all 10 buildings) × 4 tries, with at most 12 agent turns per try.

| Model | Tries solved | Tasks in the useful band | Never solved | Solved every time | Cost |
|---|---|---|---|---|---|
| Claude Haiku 5.5 | **97.2%** (140 / 144) | **0** / 36 | 0 | 32 | $0.17 |
| Qwen3.8-27B, before training | **38.9%** (56 / 144) | **23** / 36 (solved 1–3 of 4) | 10 | 3 | $1.25 |

| Family | Haiku | Qwen | Qwen tasks in band |
|---|---|---|---|
| IF1 doors on a storey | 96% | 54% | 6 / 6 |
| IF2 narrow doors | 92% | 8% | 2 / 6 |
| IF3 space net area | 100% | 63% | 4 / 6 |
| IF4 door's two spaces | 100% | 54% | 6 / 6 |
| IF5 storey net area | 96% | **0%** | 0 / 6 |
| IF6 windows of a space | 100% | 54% | 5 / 6 |

For Qwen, "in band" means some tries pass and some fail (1–3 of 4), the band for training our own model. By the
labs' 2–70% per-try band it would be 17. For Haiku the lab band is the one that matters, and it gives 0: its
4 imperfect tasks were each solved 3 of 4 times (75%).

### How each model fails

- **Qwen never gave a wrong answer: it ran out of turns.** 87 of its 88 failed tries hit the 12-turn limit with
  no answer. **53% of its commands crashed** (727 of 1,384, 5.0 per try), against 12% for Haiku (36 of 302,
  0.2 per try). Most crashes are misremembered IFC schema:
  - attribute names on relationships, e.g. `IfcRelSpaceBoundary.RelatedSpace` or `.RelatedElements`, where the
    real names are `RelatingSpace` and `RelatedBuildingElement`;
  - quantities looked up on the wrong entity (`IfcSpace.Quantities`, `IfcElementQuantity.HasProperties`);
  - types that don't exist in the file's schema.

  After each crash it explores the file again. Its solved tries took 8.4 turns on average; Haiku's took 3.1.
  IF5 and IF2 fail most. Both stack steps: IF5 sums over a storey's spaces, whose areas live in different
  property sets per exporter, and IF2 adds a width filter (with unit conversion) on top of the storey rule.
- **Haiku's 4 misses are genuine errors, and the ones real files are supposed to cause:**
  - Twice it was asked "how many doors" and listed the door ids instead of a count. The several-numbers guard
    gave it 0.
  - It counted 151 doors on a storey where the key is 156: it left out the 5 doors inside curtain walls, which
    the conventions say to count.
  - On the feet-based model it summed 49.45 + 39.30 + 1,935.46 = 2,024.21 and said "the model's units are
    metres". They are square feet: the raw `IfcUnitAssignment` says FOOT / SQUARE FOOT, and the key is
    2,024.21 × 0.0929 = 188.05 m².

### Turn-budget control

Every Qwen miss was a timeout, so the 12-turn number could just be measuring the budget. To check, the same 36
tasks were rerun with **up to 30 turns** (2 tries each, `configs/screen_ifc_30.toml`):

| Qwen3.8-27B, before training | Tries solved | Tasks in band | Never | Every time | Avg turns, solved tries |
|---|---|---|---|---|---|
| 12 turns, 4 tries | 38.9% | 23 / 36 (1–3 of 4) | 10 | 3 | 8.4 |
| 30 turns, 2 tries | **77.8%** | 8 / 36 (1 of 2) | 4 | 24 | 13.8 |

| Family | 12 turns | 30 turns |
|---|---|---|
| IF1 doors on a storey | 54% | 92% |
| IF2 narrow doors | 8% | 33% |
| IF3 space net area | 63% | 100% |
| IF4 door's two spaces | 54% | 83% |
| IF5 storey net area | 0% | 67% |
| IF6 windows of a space | 54% | 92% |

- **About two thirds of the gap to Haiku is the turn budget** (39 of the 58 points). With room to keep going,
  Qwen solves most tasks. Half of its solved tries (27 of 56) needed more than 12 turns.
- **The rest is real.** With 30 turns it still crashes on 49% of its commands and runs out of turns on
  15 of its 16 misses. IF2 (narrow doors) stays hard at 33%. It gave one wrong answer: an IF4 door's spaces as
  entity numbers (79700, 79279) instead of GlobalIds.
- **What RL would teach here is mostly efficiency:** reach the answer within 12 turns (half its solved tries
  now take 13–30) by writing ifcopenshell code that runs the first time. That is a real, measurable skill, and
  the results card has to name it. "Qwen learned IFC" would overclaim; "Qwen solves more within a fixed turn
  budget" is the claim this setup can test. Report both budgets before and after training.

### What this means

- **For training Qwen (Phase 5): the signal is there.** At 12 turns, 23 of 36 screened tasks are in the
  band (solved 1–3 of 4), against 0 on Swiss Dwellings, so a GRPO group of 8 on these tasks would have non-zero advantages. The control
  shows what the gain would be: getting to the answer within the budget, not new knowledge.
- **For selling to a lab: not yet.** Haiku solves 97%, so a frontier model would too. Its misses show the
  direction: tasks where several of the file's traps stack up (units, curtain-wall doors, areas in different
  property sets), and deliverable-style answers (a full door schedule, a room-area table) instead of one number.
- **Test-set size:** 10 buildings is small. A project-level split (train / dev / test buildings) needs the other
  12 IFC-Bench projects and the 224 TUM models.

**Budget:** the IFC rounds (calibration, both 12-turn screens, the 30-turn control) were billed **$3.67**: the
OpenRouter balance went from $19.25 to **$15.58**. Phase 4 has spent $5.04 of the $20 in total. The cost
figures in `screen.json` and on the dashboard are estimates from token counts at list prices. They come out
about 40% under the real bill (estimated $2.57 for these rounds), probably because reasoning tokens and
provider routing aren't in the estimate.
