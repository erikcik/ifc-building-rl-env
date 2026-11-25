# Phase 1: data shortlist

Checkpoint 1 of the showcase plan, 29 Nov 2026. Every number below comes from downloading the data and running
the scripts in `scripts/phase1/`, unless it is marked as coming from a source page.

The goal: find raw data that can become an environment's **world**, where code can compute the answer to every
task and the frontier models' solve rates spread across the 2–70% band.

## Summary

| # | Candidate | World | Distinct entities (for the split) | Format | Fit |
|---|---|---|---|---|---|
| **A** | **Swiss Dwellings v3** (Archilyse, Zenodo, CC BY 4.0) | digitized architectural floor plans: rooms, walls, doors, windows, fixtures, in metres | **1,466 sites, 3,184 buildings, 45,242 apartments** | one CSV of WKT polygons, 1.09 GB | ⭐ recommended first environment |
| **B** | **IFC building models** (IFC-Bench projects, Hugging Face) | real BIM files exported from Revit / ArchiCAD: storeys, spaces, doors, windows, walls, property sets | 22 projects (51 models); 10 profiled | `.ifc`, 1.6–343 MB each | ⭐ closest to "files architects use"; small for a split |
| C | SEC EDGAR XBRL company facts (from the research agent) | financial facts per filing, with amendments and restatements | ~8–10k companies; filings up to Nov 2026 | JSON API | backup outside architecture; freshest data |
| D | ResPlan-FP (Hugging Face, CC BY 4.0) | 16,998 single-apartment plans as wall graphs | single plans only, no building ids | JSONL | backup; cleaner, so less mess |

Dropped: TUM GNI 2026 student BIM models (CC BY 4.0, new). Of the 5 profiled, 3 have **no spaces at all** and 4
have no windows, so there is too little world to ask about. FloorPlanCAD has no room labels. ArchCAD-400K is gated
(up to 3 days' review). RPLAN, LIFULL and MLSTRUCT need applications.

---

## A. Swiss Dwellings v3

- **Source:** zenodo.org/records/7788422, `swiss-dwellings-v3.0.0.zip` (932 MB). Inside: `geometries.csv`
  (1.09 GB), `simulations.csv` (1.59 GB: 367 per-room columns for daylight, view, noise and layout),
  `locations.csv`, `location_ratings.csv`.
- **What a row is:** one element of a building, with `site_id`, `building_id`, `floor_id`, `plan_id`,
  `apartment_id`, `unit_id`, `area_id`, `unit_usage`, `entity_type`, `entity_subtype`, `geometry` (a WKT polygon in
  metres, +y = north), `elevation`, `height`.
- **Measured:** 3,255,905 rows. 1,700,813 separators (walls, railings, columns), 714,936 openings (346,079 doors,
  260,081 windows, 108,776 entrance doors), 522,183 areas, 317,973 fixtures (sinks, toilets, bathtubs, stairs).
- **Room types:** SHAFT 100,389 · ROOM 83,715 · BATHROOM 70,317 · CORRIDOR 63,514 · KITCHEN 44,477 · BALCONY
  43,720 · LIVING_DINING 24,435 · BEDROOM 23,180 · STOREROOM 19,072 · STAIRCASE 12,903 · ELEVATOR 11,313 · and more.
- **Split:** by site (1,466 sites). A median building has 4 floors, and the largest has 22.
- **The mess** that makes tasks hard:
  - `apartment_id` is unique only within a site
  - `plan_id` is shared by floors with the same layout (in the sample, 3 floors share one plan)
  - public areas such as staircases (`unit_usage = PUBLIC`) sit next to the apartments
  - heights are often defaults (2.6 m in 2.0M rows)
  - doors are separate polygons, so they have to be matched to rooms geometrically
  - with a loose tolerance, one door seems to touch 3 rooms

**One real apartment** (site 210, building 399, floor 1588):

| Room type | Count | Area (m²) |
|---|---|---|
| ROOM | 2 | 31.99 |
| LIVING_ROOM | 1 | 14.09 |
| KITCHEN | 1 | 12.81 |
| BALCONY | 1 | 11.24 |
| BATHROOM | 1 | 3.52 |
| CORRIDOR | 1 | 2.84 |

**Example tasks** (each answer is computed in code from the polygons):

| Task | How the answer is computed | Predicted difficulty for a frontier model with a Python tool |
|---|---|---|
| "What is the total bathroom floor area of apartment 3c3b… on site 210?" | sum of BATHROOM polygon areas → **3.52 m²** | easy, ~70–90% (one filter + one sum; the trap is the site-scoped id) |
| "How many of its rooms have at least one window?" | windows within 0.25 m of each room polygon → **6 of its 7** (all but the corridor; the balcony counts) | medium, ~30–60% (a geometric match and the choice of what counts as a room) |
| "From the entrance door, through how many doors must you pass to reach its largest ROOM?" | a graph of rooms linked by doors, then shortest path | hard, ~5–25% (build a graph from geometry, handle doors that touch 3 rooms) |
| "Which bedroom-type rooms are under 10 m² or have no window?" (a compliance check) | area + window match per room | medium–hard |
| "Which room of this apartment gets the most daylight in December?" (needs `simulations.csv`) | join by `area_id`, take the maximum | medium |

Why it's first: it's big enough for a real held-out split by site, it's architecture, it's in metres, the room types
are labelled, and its difficulty comes from real geometry. Its weak spot: the data was published in 2022–23, so it
is public. Our questions are new, though, and the answers are geometric, so they can't be memorised.

---

## B. IFC building models (real architects' BIM files)

- **Source:** huggingface.co/datasets/sylvainHellin/ifc-bench, `projects/<name>/*.ifc`. Mostly CC BY 4.0 or MIT;
  4 projects are GPLv3. The original sources are buildingSMART, KIT, RWTH and TUM.
- **Profiled:** the 10 architecture models below. The environment would give the model a Python sandbox with
  `ifcopenshell`.

| Model | Schema | Storeys | Spaces | Doors | Windows | Space-boundary links | Fire-rated walls/doors |
|---|---|---|---|---|---|---|---|
| duplex | IFC2X3 | 4 | 21 | 14 | 24 | 265 | 14 |
| fzk_house | IFC4 | 2 | 7 | 5 | 11 | 81 | 0 |
| 4351 | IFC2X3 | 5 | 6 | 17 | 3 | 142 | 0 |
| wbdg_office | IFC2X3 | 3 | 99 | 102 | 69 | 1,334 | 140 |
| smiley_west | IFC4 | 5 | 140 | 170 | 80 | 1,689 | 0 |
| digital_hub | IFC4 | 3 | 64 | 64 | 47 | 0 | 0 |
| ac20 | IFC4 | 5 | 82 | 77 | 206 | 1,000 | 0 |
| fantasy_hotel_1 | IFC4 | 4 | 26 | 25 | 73 | 0 | 0 |
| fantasy_office_building_3 | IFC4 | 6 | 87 | 75 | 167 | 0 | 5 |
| dental_clinic | IFC2X3 | 4 | 269 | 254 | 58 | 3,124 | 294 |

- **The mess:**
  - room areas sit in different places depending on the exporter: `Qto_*BaseQuantities` (smiley_west),
    `PSet_Revit_Dimensions.Area` (duplex, wbdg_office, dental_clinic), or nowhere at all (fantasy_hotel_1, where you
    have to compute it from the geometry)
  - room names in German or English ("Buero", "WC Damen", "BAD / WC-3-1") and placeholders ("Room Name")
  - a storey called "TOF Footing" holding 2 doors
  - the links between doors and rooms are missing in 4 of the 10 models

**Real answers computed from the files:**

| Task | duplex | wbdg_office | dental_clinic | smiley_west |
|---|---|---|---|---|
| Doors per storey | Level 1: 6 · Level 2: 8 | L1: 66 · L2: 36 | First: 156 · Second: 96 · TOF Footing: 2 | KG 20 · EG 50 · 1.OG 50 · 2.OG 50 |
| Doors narrower than 0.90 m | 12 of 14 | 5 of 102 | 10 of 254 | 90 of 170 |
| Doors linked to exactly 2 rooms | 9 of 14 (e.g. Bedroom 2 ↔ Hallway) | 87 of 102 (CORRIDOR ↔ OPEN OFFICE) | 207 of 254 (CORRIDOR ↔ TOILET) | 79 of 170 |
| Room area per storey (m²) | in the Revit property sets (e.g. Bedroom 2 = 26.18) | Revit property sets (OPEN OFFICE = 620.29) | Revit property sets (CENTRAL WAITING = 139.75) | KG 444.4 · EG 447.6 · 1.OG 542.3 · 2.OG 443.2 |

**Predicted difficulty:** counting doors per storey is easy (~80%+). Doors under 0.90 m, which needs the unit scale
and the right width attribute, is medium. Total area per storey across exporters, or which rooms a door connects
when the links are missing, is hard (<20%).

**Published calibration** (IFC-Bench paper, arXiv 2605.01698, May 2026): on its own 514 human-written test
questions, judged by an LLM, a code-running agent with GLM 4.7 (355B) scored **56.0%** and GLM 4.5 Air (106B)
**25.7%**. That's squarely in the useful band, so these buildings aren't too easy for strong open models.

Why it's second: these are exactly the files architects export, which matches your employer's data. But there are
only 22 projects, so a held-out test set would be about 6 buildings, and the error bars will be wide.

---

## C. SEC EDGAR company facts (backup)

Fresh (filings up to Nov 2026) and large (~8–10k companies). The mess is amended filings (10-K/A), restated prior
periods and tags that differ between companies. Example task: "debt-to-equity as first reported vs as restated."
**Blocker:** SEC's automated access needs a User-Agent with a contact email, so I'd need your OK on which email to
send.

## D. ResPlan-FP (backup)

16,998 apartments as wall graphs with room labels, in clean JSONL. Coordinates are in a 1024-unit frame, so the
metre scale still has to be checked. There are no building or site ids, and it's much cleaner than A, so it has
less of the real mess that makes tasks hard.

---

## Recommendation

1. **Build environment A (Swiss Dwellings) first.** It has the scale for a proper split by site and enough
   variety for at least 5 task families, and its answers come from geometry.
2. **Add B (IFC) as a second, smaller "architect files" environment** once A's pipeline works. It reuses the same
   harness pattern: a Python tool plus a file.
3. Keep C as the option outside architecture.

**Decision needed at this checkpoint:** A first (recommended), B first, or both from the start?
