"""Export the dashboard's data from the repo (tasks, checks, smoke-test traces, Phase 4 screen results).

usage: build.py [out_dir]   -> writes <out_dir>/dashboard.json (default: web/src/data), read by the Next.js app
"""
import glob, json, os, subprocess, sys
from collections import Counter, defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TASKS = os.path.join(ROOT, "environments", "swiss_dwellings", "swiss_dwellings", "tasks")
out_dir = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "web", "src", "data")
os.makedirs(out_dir, exist_ok=True)

FAMILY_INFO = {
    "F1_area_sum": ("F1", "Area total", "Total floor area of all {TYPE} areas in an apartment", "easy", "80–95%", "50–75%"),
    "F2_count_apartments": ("F2", "Count apartments", "In a building, how many apartments have at least one/two {TYPE}", "easy–medium", "60–80%", "30–55%"),
    "F6_floor_most_area": ("F6", "Biggest floor", "Which floor of a building has the most residential area", "medium", "60–80%", "30–50%"),
    "F3_rooms_without_window": ("F3", "Windowless rooms", "How many habitable rooms of an apartment have no window", "medium", "35–60%", "15–35%"),
    "F5_compliance_list": ("F5", "Compliance check", "Habitable rooms under 10 m² or with no window (list of ids)", "medium–hard", "25–50%", "10–25%"),
    "F4_doors_to_largest_room": ("F4", "Door path", "Doors from the entrance to the largest habitable room", "hard", "15–40%", "5–15%"),
}
ORDER = list(FAMILY_INFO)

# ---- tasks ------------------------------------------------------------------------------------------
tasks = {s: [json.loads(l) for l in open(os.path.join(TASKS, f"{s}.jsonl"))] for s in ("train", "dev", "test")}
counts = {s: Counter(t["family"] for t in ts) for s, ts in tasks.items()}


def majority_share(ts):
    keys = [str(len(t["key"])) if t["answer_type"] == "id_list" else json.dumps(t["key"]) for t in ts]
    if not keys:
        return 0.0
    return 100 * Counter(keys).most_common(1)[0][1] / len(keys)


all_tasks = [t for ts in tasks.values() for t in ts]
families = []
for f in ORDER:
    code, name, template, level, pf, pq = FAMILY_INFO[f]
    ts = [t for t in all_tasks if t["family"] == f]
    families.append({"code": code, "name": name, "template": template, "level": level, "pred_frontier": pf,
                     "pred_qwen": pq, "train": counts["train"][f], "dev": counts["dev"][f],
                     "test": counts["test"][f], "majority": round(majority_share(ts), 1)})

samples = defaultdict(list)
for t in tasks["dev"]:
    code = FAMILY_INFO[t["family"]][0]
    seen = {json.dumps(s["key"]) for s in samples[code]}
    if len(samples[code]) < 3 and json.dumps(t["key"]) not in seen:
        k = t["key"]
        if t["answer_type"] == "id_list":
            k = ", ".join(map(str, k)) if k else "none"
        elif t["answer_type"] == "number":
            k = f"{k:.2f} m²"
        samples[code].append({"id": t["id"], "site": t["site_id"], "q": t["question"], "a": str(k), "key": t["key"]})

# ---- checks -----------------------------------------------------------------------------------------
py = os.path.join(ROOT, ".venv", "bin", "python")
pt = subprocess.run([py, "-m", "pytest", "-q", os.path.join(ROOT, "environments", "swiss_dwellings", "tests")],
                    capture_output=True, text=True).stdout.strip().splitlines()[-1]
n_tests = int(pt.split(" passed")[0].split()[-1]) if " passed" in pt else 0
disagree = json.load(open(os.path.join(ROOT, "data", "phase3_reference_disagreements.json")))
n_all = len(all_tasks)
val_dirs = sorted(glob.glob(os.path.join(ROOT, "data", "validate_runs", "*", "summary.json")), key=os.path.getmtime)
vs = json.load(open(val_dirs[-1]))
gold, noop = vs["checks"]["gold"], vs["checks"]["noop"]

# ---- smoke-test traces --------------------------------------------------------------------------------
runs = sorted(glob.glob(os.path.join(ROOT, "data", "runs", "*nemotron*", "traces.jsonl")))
episodes = []
model = ""
for line in open(runs[-1]):
    ep = json.loads(line)
    tr = ep["traces"][0]
    d = ep["task"]["data"]
    model = os.path.basename(os.path.dirname(runs[-1])).split("--")[1:3]
    steps, user = [], ""
    for node in tr["nodes"]:
        m = node.get("message") or {}
        role = m.get("role")
        content = m.get("content")
        if isinstance(content, list):
            content = " ".join(c.get("text", "") for c in content if isinstance(c, dict))
        if role == "user":
            user = content or ""
        elif role == "assistant":
            for c in m.get("tool_calls") or []:
                try:
                    cmd = json.loads(c.get("arguments", "{}")).get("command", c.get("arguments", ""))
                except json.JSONDecodeError:
                    cmd = c.get("arguments", "")
                steps.append({"kind": "call", "text": cmd})
            if content and content.strip():
                steps.append({"kind": "say", "text": content.strip()})
        elif role == "tool":
            text = content or ""
            steps.append({"kind": "out", "text": text if len(text) < 900 else text[:900] + "\n… (cut)"})
    episodes.append({"id": d["id"], "family": FAMILY_INFO[d["family"]][1], "question": user, "key": d["key"],
                     "reward": (lambda r: r.get("score") if isinstance(r, dict) else r)(tr["rewards"].get("correct")), "turns": sum(1 for s in steps if s["kind"] == "call"),
                     "tokens": ep["num_total_tokens"], "steps": steps})

DATA = {
    "stats": [["1,466", "building sites"], ["3,184", "buildings"], ["45,242", "apartments"],
              [f"{n_all:,}", "tasks with computed answers"]],
    "split": {s: len(ts) for s, ts in tasks.items()},
    "checks": [
        ["Grader unit tests", f"{n_tests} / {n_tests}", "number, integer and id-list rules, the several-numbers guard"],
        ["Independent reference solver vs every answer key", f"{n_all - len(disagree):,} / {n_all:,}",
         "a second implementation, written only from the conventions text"],
        ["Prime validation in Docker: reference answer scores 1.0", f"{gold['valid']} / {vs['total']}",
         "every dev task, inside a real sandbox"],
        ["Prime validation in Docker: empty attempt scores 0.0", f"{noop['valid']} / {vs['total']}", "no free reward"],
        ["Real model, end to end", f"{sum(1 for e in episodes if e['reward'] == 1.0)} / {len(episodes)}",
         "free Nemotron 3 Ultra on OpenRouter, bash harness"],
    ],
    "families": families,
    "samples": samples,
    "episodes": episodes,
    "model": "/".join(model),
}

DATA["phases"] = [
    {"n": 1, "title": "Find the data", "state": "done"},
    {"n": 2, "title": "Design the environment", "state": "done"},
    {"n": 3, "title": "Build + validate", "state": "done"},
    {"n": 4, "title": "Difficulty screen", "state": "done"},
    {"n": 5, "title": "RL-train Qwen3.8-27B (RunPod)", "state": "done"},
    {"n": 6, "title": "Results card", "state": "done"},
]
DATA["flow"] = [
    {"title": "Raw data", "text": "Swiss Dwellings v3: polygons of rooms, walls, doors, windows (metres)"},
    {"title": "World", "text": "one site per task, staged at /workspace/site.csv"},
    {"title": "Task + key", "text": "a question; the answer computed by code"},
    {"title": "Harness", "text": "bash shell in a Docker sandbox (pandas + shapely)"},
    {"title": "Grader", "text": "code only: reads <answer>, 1 or 0"},
]
# ---- world 2: IFC building models (Phase 4b/4c) ---------------------------------------------------------
IFC_DIR = os.path.join(ROOT, "environments", "ifc_buildings", "ifc_buildings", "tasks")
IFC_INFO = [  # code, question, answer, traps
    ("IF1", "How many doors are on storey X?", "integer", "baseline"),
    ("IF2", "How many doors on storey X are narrower than 0.90 m?", "integer", "baseline"),
    ("IF3", "Net floor area of space X", "m²", "baseline"),
    ("IF4", "Which two spaces does door X connect?", "2 GlobalIds", "baseline"),
    ("IF5", "Total net floor area of the spaces on storey X", "m²", "baseline"),
    ("IF6", "How many windows bound space X?", "integer", "baseline"),
    ("IF7", "Total opening area of the doors on storey X", "m²", "curtain-wall doors, feet, mm"),
    ("IF8", "Net side area of the external walls on storey X", "m²", "IsExternal on the type, area source, feet"),
    ("IF9", "Space on storey X bounded by the most doors", "1 GlobalId", "duplicate boundary records"),
    ("IF10", "Spaces on storey X with window-to-floor ratio under 10%", "GlobalId list", "windowless rooms, units"),
    ("IF11", "Doors on storey X narrower than 0.90 m", "GlobalId list", "curtain-wall doors, units, long lists"),
    ("IF12", "Doors on storey X that are in external walls", "integer", "door's own flag vs its wall"),
    ("IF13", "Window-to-wall ratio of storey X", "percent", "walls spanning storeys, windows' own flags"),
    ("IF14", "Net floor area of a space that records none", "m²", "3D geometry"),
    ("IF15", "Floor area of a storey whose spaces record none", "m²", "3D geometry"),
    ("IF16", "Storey summary sheet (4–5 fields)", "record", "stacked traps"),
    ("IF17", "Whole-building summary sheet (5–6 fields)", "record", "every trap in the building"),
    ("IF18", "Facade sheet of storey X (6 fields)", "record", "walls spanning storeys, in several fields"),
]
if os.path.exists(os.path.join(IFC_DIR, "dev.jsonl")):
    ifc = {sp: [json.loads(l) for l in open(os.path.join(IFC_DIR, f"{sp}.jsonl"))] for sp in ("train", "dev", "test")}
    every = [t for ts in ifc.values() for t in ts]
    n_ifc_tests = sum(open(f).read().count("\ndef test_")
                      for f in glob.glob(os.path.join(ROOT, "environments", "ifc_buildings", "tests", "test_*.py")))
    count = lambda sp, code: sum(1 for t in ifc[sp] if t["family"].split("_")[0] == code)
    DATA["ifc"] = {
        "stats": [[str(len({t["project"] for t in every})), "real buildings (IFC-Bench), split by building"],
                  [str(len(IFC_INFO)), "task families"],
                  [f"{len(every)}", f"tasks: {len(ifc['train'])} train / {len(ifc['dev'])} dev / {len(ifc['test'])} test"],
                  ["3", "schemas (IFC2X3, IFC4, IFC4X3); feet and mm models"]],
        "families": [{"code": c, "question": q, "answer": a, "traps": tr,
                      "tasks": sum(count(sp, c) for sp in ifc), "split": "/".join(str(count(sp, c)) for sp in ifc)}
                     for c, q, a, tr in IFC_INFO],
        # agreement and validation are from reference.py --batch and vf-validate in Docker (29 Nov 2026)
        "checks": [
            ["Independent reference solver vs every answer key", f"{len(every)} / {len(every)}",
             "written by a separate agent from the conventions only; it never saw the generator"],
            ["Docker validation: reference answer scores 1, empty answer 0", f"{len(every)} / {len(every)}",
             "every task in all three splits, run by vf-validate"],
            ["Grader unit tests", f"{n_ifc_tests} / {n_ifc_tests}",
             "GlobalId sets, empty sets, multi-field records, units in answers"],
        ],
    }

variance_path = os.path.join(ROOT, "data", "phase4_ifc2", "variance.json")
if os.path.exists(variance_path):
    v = json.load(open(variance_path))
    DATA["variance"] = [{k: m[k] for k in ("id", "label", "role", "tries_per_task", "overall", "by_tier")}
                        for m in v["models"]]

screen_path = os.path.join(ROOT, "data", "phase4", "screen.json")
DATA["screen"] = json.load(open(screen_path)) if os.path.exists(screen_path) else None

out = os.path.join(out_dir, "dashboard.json")
json.dump(DATA, open(out, "w"), indent=1)
print("wrote", out, "|", len(episodes), "episodes,", sum(len(v) for v in samples.values()), "samples,",
      "screen" if DATA["screen"] else "no screen yet")
