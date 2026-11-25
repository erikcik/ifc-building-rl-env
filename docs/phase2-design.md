# Phase 2: environment design (Swiss Dwellings)

Checkpoint 2, 29 Nov 2026. Everything here was generated and checked by the code in `scripts/phase2/`:
`world.py` holds the world and the conventions, `families.py` the six task families, and `make_samples.py` the
split, the yield probe and the balancing.

## 1. The world

- **One world per site.** `scripts/phase2/split_sites.py` splits `geometries.csv` into 1,466 files,
  `data/sites/site_<id>.csv` (median 0.43 MB). A task names one site, and the agent gets only that site's file.
- **What's in a site file:** one row per element: `apartment_id, building_id, plan_id, floor_id, unit_id, area_id,
  unit_usage, entity_type, entity_subtype, geometry` (a WKT polygon in metres), `elevation, height`.
- **The mess the agent has to handle:**
  - floors are known only by `floor_id` and `elevation`; some buildings skip floors (e.g. 2.9 → 5.8 → 11.6 m),
    and basements have negative elevations
  - floors with the same layout share a `plan_id`
  - staircases and other `PUBLIC` areas sit next to the apartments
  - some doors appear twice on the same floor
  - doors and windows are separate polygons, so matching them to rooms is a geometry question

## 2. The harness (what the model sees)

- **System prompt:** the role ("You answer questions about one building site. Use the tool to inspect the data."),
  the path of the site file, the column list, and the conventions below.
- **One tool:** `run_python(code)`. It runs in a sandbox with `pandas` and `shapely`, reads the site file, and
  returns stdout cut to 4,000 characters. Up to 10 tool calls.
- **Answer:** put inside `<answer></answer>`.
- **The conventions,** word for word, so every key is well defined:

```
- The site file has one row per element. Rows with entity_type "area" are spaces; their size is the area of
  their polygon in m^2 (coordinates are metres).
- An apartment is identified by its apartment_id. Its areas are the "area" rows with that apartment_id.
- Habitable rooms are areas of type ROOM, BEDROOM, LIVING_ROOM, LIVING_DINING, KITCHEN, DINING or OFFICE.
- A window or door touches an area if its polygon intersects the area's polygon enlarged by 0.10 m
  (shapely: area.buffer(0.10).intersects(opening)). Openings are only compared with areas on the same floor_id.
- A room has a window if at least one WINDOW touches it.
- You can only move between two areas through a door (DOOR or ENTRANCE_DOOR) that touches both.
  The apartment's entrance doors are the ENTRANCE_DOOR elements that touch one of its areas.
- Give areas in m^2 rounded to 2 decimals. Put only the final answer inside <answer></answer>.
```

## 3. Six task families

Every key is computed by code. The families that depend on geometry (F3, F4, F5) are computed at three
tolerances (0.05, 0.10 and 0.20 m), and **a task is kept only if all three give the same answer**, so no task hangs
on a borderline match.

| Family | Question template | Answer | How the key is computed | Predicted solve rate: frontier model / Qwen3.8-27B base |
|---|---|---|---|---|
| **F1** area sum | total m² of all {TYPE} areas in apartment {id} | number | sum of the polygon areas of that type in that apartment | **easy:** ~80–95% / 50–75% |
| **F2** count apartments | in building {b}, how many apartments have at least one/two {TYPE} | integer | group the building's residential areas by apartment and count | **easy–medium:** ~60–80% / 30–55% |
| **F6** floor with the most area | in building {b}, which floor_id has the largest residential area | floor_id | sum the residential areas per floor and take the maximum (dropped if the top two are within 0.5 m²) | **medium:** ~60–80% / 30–50% |
| **F3** rooms without a window | how many habitable rooms in apartment {id} have no window | integer | the touch rule, applied per floor | **medium:** ~35–60% / 15–35% |
| **F5** compliance list | area_ids of habitable rooms under 10 m² or with no window | id list | both conditions, as a sorted list | **medium–hard:** ~25–50% / 10–25% |
| **F4** doors to the largest room | minimum doors from an entrance door to the largest habitable room | integer | a graph of rooms joined by doors, then a shortest path (dropped if there's a tie for largest, or the room can't be reached) | **hard:** ~15–40% / 5–15% |

The predictions are guesses that Phase 4 will measure. The reasons behind them:
- **F1, F2 and F6** are one filter plus one sum or count. The trap is forgetting the residential filter.
- **F3 and F5** need the touch rule applied exactly as stated.
- **F4** needs the agent to build a graph from geometry and to count the entrance door.

**Guessing doesn't pay.** On the raw tasks, "0 rooms without a window" was right 50% of the time in F3, and
"2 doors" 63% of the time in F4. `balance()` now caps each family's most common answer at about 35% of that
family's tasks.

On 120 training sites, after balancing:

| Family | Tasks | Most common answer and its share |
|---|---|---|
| F1 | 119 | 5.56 m², 2% |
| F2 | 93 | 6, 11% |
| F3 | 61 | 0, 39% |
| F4 | 46 | 2, 35% |
| F5 | 106 | a list of 1 id, 35% |
| F6 | 52 | one floor_id, 2% |

## 4. Grader (code only, no LLM judge)

- Read the text inside the **last** `<answer>` tag. If there's no tag, the reward is 0.
- **Number:** correct if within 0.05 m², or within 0.5% of the key for larger areas.
- **Integer or floor_id:** exact match.
- **Id list:** the same set of ids, in any order. "none" means an empty list.
- **Guard:** for number and integer answers, more than one number in the tag gets 0.
- The reward is 1 or 0.

## 5. Splits

- **By site, seed 0:** **1,099 train / 147 dev / 220 test** sites (`data/phase2/splits.json`).
- **Expected tasks:** about 4.0 per site after balancing, so roughly **4,400 train, 580 dev and 870 test** tasks.
- **Phase 4's difficulty screen uses dev tasks.** The test split is touched only for the baseline and the final
  evaluation.

## 6. Checks done

- **Independent recheck:** F1, F2 and F6 answers for the 9 sample tasks of those families, recomputed with
  separate code straight from the raw CSV. **9 of 9 match.**
- **Two tasks walked through by hand** (below).
- **Yield:** on 120 training sites, F1 produced a task on 119, F2 on 93, F3 on 118, F4 on 107, F5 on 118 and F6 on
  52 (before balancing).

## 7. Twenty sample tasks

| # | Family | Site | Question | Answer (key) |
|---|---|---|---|---|
| 1 | F1 | 427 | What is the total floor area, in m^2, of all LIVING_DINING areas in apartment 3ae4432f0b1fc140a69e3e28672390e4? | **37.33 m²** |
| 2 | F1 | 11254 | What is the total floor area, in m^2, of all BALCONY areas in apartment dd56e9f319a0cfa733356b82b4089ad7? | **17.72 m²** |
| 3 | F1 | 329 | What is the total floor area, in m^2, of all KITCHEN areas in apartment d0d124648eb06d0405b8225bb1e1cacf? | **7.18 m²** |
| 4 | F2 | 11749 | In building 18339, how many apartments have at least one BALCONY area? | **6** |
| 5 | F2 | 196 | In building 384, how many apartments have at least two BATHROOM areas? | **2** |
| 6 | F2 | 1017 | In building 2096, how many apartments have at least two ROOM areas? | **9** |
| 7 | F3 | 679 | How many habitable rooms in apartment d638b6b3e401c8890cb66a285b9efa3b have no window? | **1** |
| 8 | F3 | 3511 | How many habitable rooms in apartment 2b82f205a45e489ccab214f0a7100521 have no window? | **0** |
| 9 | F3 | 967 | How many habitable rooms in apartment 31289cca65a8d71de1d6e23dcde67608 have no window? | **2** |
| 10 | F3 | 2269 | How many habitable rooms in apartment 7702668cf3987816e754a229eddb848b have no window? | **3** |
| 11 | F4 | 706 | You enter apartment 29be0c3ab12b4793dc34e9d316c5f81d through one of its entrance doors. What is the minimum number of doors you pass through, counting the entrance door, to reach its largest habitable room? | **2** |
| 12 | F4 | 94 | You enter apartment b5463e34e36f50898c19031fc444b52a through one of its entrance doors. What is the minimum number of doors you pass through, counting the entrance door, to reach its largest habitable room? | **4** |
| 13 | F4 | 11869 | You enter apartment 1beeb0ff92e52a19d6230d70c1d615e8 through one of its entrance doors. What is the minimum number of doors you pass through, counting the entrance door, to reach its largest habitable room? | **3** |
| 14 | F4 | 260 | You enter apartment 4929bbec48f6b2f0304504811cae7989 through one of its entrance doors. What is the minimum number of doors you pass through, counting the entrance door, to reach its largest habitable room? | **1** |
| 15 | F5 | 264 | List the area_id of every habitable room in apartment 2e22163631834fc483fe3af348e998aa that is smaller than 10 m^2 or has no window. Answer with the ids in ascending order separated by commas, or 'none'. | **304145** |
| 16 | F5 | 1149 | List the area_id of every habitable room in apartment 9f2e00a90159fa02f424d9c6aa2681a5 that is smaller than 10 m^2 or has no window. Answer with the ids in ascending order separated by commas, or 'none'. | **1617592** |
| 17 | F5 | 242 | List the area_id of every habitable room in apartment 16c590d68a6a2ecb69c62e3d52cd7ae6 that is smaller than 10 m^2 or has no window. Answer with the ids in ascending order separated by commas, or 'none'. | **635456** |
| 18 | F6 | 2293 | In building 3381, which floor has the largest total area of residential areas (unit_usage RESIDENTIAL)? Answer with its floor_id. | **15056** |
| 19 | F6 | 11907 | In building 18611, which floor has the largest total area of residential areas (unit_usage RESIDENTIAL)? Answer with its floor_id. | **51310** |
| 20 | F6 | 738 | In building 1597, which floor has the largest total area of residential areas (unit_usage RESIDENTIAL)? Answer with its floor_id. | **6865** |

## 8. Two of them, checked by hand

**Sample F4, site 706, apartment 29be0c3a…** (key **2**)

| area_id | Type | m² | Window |
|---|---|---|---|
| 371801 | ROOM | 17.87 | yes |
| 371805 | CORRIDOR | 5.93 | no |
| 371817 | KITCHEN | 5.83 | no |
| 371810 | BALCONY | 3.46 | yes |
| 371839 | BATHROOM | 3.42 | yes |

The ENTRANCE_DOOR touches CORRIDOR 371805, and a DOOR joins CORRIDOR 371805 to ROOM 371801, the largest habitable
room. So the path is entrance door (1) + that door (2) = **2**. (Both doors appear twice in the data: duplicate
elements, which don't change the answer.)

**Sample F5, site 264, apartment 2e221636…** (key **[304145]**)

| area_id | Type | m² | Window |
|---|---|---|---|
| 304138 | ROOM | 21.64 | yes |
| 304161 | ROOM | 21.64 | yes |
| 304142 | ROOM | 14.20 | yes |
| 304145 | KITCHEN | 9.08 | yes |

KITCHEN 304145 is the only habitable room under 10 m², and every habitable room has a window, so the answer is
**304145**. The corridor, bathroom and balconies aren't habitable, so they don't count.

## 9. Decisions for you at this checkpoint

1. **Conventions:** is it OK that the kitchen counts as habitable, and that "touches" means within 0.10 m?
2. **The guessing cap:** is 35% for the most common answer per family OK?
3. **A seventh family?** `simulations.csv` has per-room daylight, view and noise values. I could add a family like
   "Which room of apartment X gets the most daylight in December?". It's optional, and it adds a 1.6 GB file to the
   world.
4. **Anything to add or drop** among F1–F6 before Phase 3 builds it in `verifiers`.
