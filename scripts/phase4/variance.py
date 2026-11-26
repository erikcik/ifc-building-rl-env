"""Task-difficulty variance across the IFC screen: per-task solve rates per model, merged over runs.

usage: variance.py <config.json> <out.json>
config.json: {"models": [{"id": "haiku", "label": "...", "role": "frontier"|"trainee", "runs": ["data/runs/..."]}],
              "tasks": ["environments/ifc_buildings/ifc_buildings/tasks/train.jsonl", ...]}

For each model:
- per task: k solved of n tries -> rate p = k/n
- buckets of p (never / 1-24% / 25-49% / 50-74% / 75-99% / always)
- in band: frontier models 2% <= p <= 70% (what labs keep); trainee 0 < p < 1 (GRPO gets a signal)
- mean within-task reward variance p(1-p): what a GRPO group of tries actually learns from (0 for never/always)
- per family, and per trap tier (number of traps in the task, millimetre units not counted: they are obvious)
"""
import collections, json, sys

BUCKETS = [("never", lambda p: p == 0), ("1-24%", lambda p: 0 < p < 0.25), ("25-49%", lambda p: 0.25 <= p < 0.5),
           ("50-74%", lambda p: 0.5 <= p < 0.75), ("75-99%", lambda p: 0.75 <= p < 1), ("always", lambda p: p == 1)]


def load_runs(run_dirs):
    """run_dirs: paths, or {"dir": path, "exclude_families": [...], "exclude_ids": [...]} to drop task versions whose
    wording was later fixed (their tries answered a different question)."""
    per = collections.defaultdict(list)
    for rd in run_dirs:
        spec = rd if isinstance(rd, dict) else {"dir": rd}
        rd = spec["dir"]
        for line in open(f"{rd}/traces.jsonl"):
            ep = json.loads(line)
            tid = ep["task"]["data"]["id"]
            if tid in spec.get("exclude_ids", []) or tid.split("-")[0] in spec.get("exclude_families", []):
                continue
            tr = ep["traces"][-1]
            c = (tr.get("rewards") or {}).get("correct")
            c = c.get("score") if isinstance(c, dict) else c
            per[ep["task"]["data"]["id"]].append(float(c or 0.0))
    return per


def tier(task):
    traps = [t for t in task["meta"].get("traps", []) if "mm" not in t.split(": ")[-1].split()]
    return "0 traps" if not traps else ("1 trap" if len(traps) == 1 else "2+ traps")


def summarize(rates, in_band):
    n = len(rates)
    if not n:
        return None
    return {"tasks": n, "mean": round(sum(rates) / n, 4),
            "buckets": {name: sum(1 for p in rates if f(p)) for name, f in BUCKETS},
            "in_band": sum(1 for p in rates if in_band(p)),
            "grpo_variance": round(sum(p * (1 - p) for p in rates) / n, 4)}


def main():
    cfg = json.load(open(sys.argv[1]))
    tasks = {}
    for path in cfg["tasks"]:
        for line in open(path):
            t = json.loads(line)
            tasks[t["id"]] = t
    out = {"models": []}
    for m in cfg["models"]:
        per = load_runs(m["runs"])
        in_band = (lambda p: 0.02 <= p <= 0.70) if m["role"] == "frontier" else (lambda p: 0 < p < 1)
        rate = {tid: sum(rs) / len(rs) for tid, rs in per.items() if tid in tasks}
        tries = collections.Counter(len(rs) for tid, rs in per.items() if tid in tasks)
        fam = collections.defaultdict(list)
        tiers = collections.defaultdict(list)
        for tid, p in rate.items():
            fam[tasks[tid]["family"].split("_")[0]].append(p)
            tiers[tier(tasks[tid])].append(p)
        block = {"id": m["id"], "label": m["label"], "role": m["role"], "tries_per_task": dict(tries),
                 "overall": summarize(list(rate.values()), in_band),
                 "by_family": {f: summarize(v, in_band) for f, v in sorted(fam.items(), key=lambda x: int(x[0][2:]))},
                 "by_tier": {t: summarize(tiers[t], in_band) for t in ("0 traps", "1 trap", "2+ traps") if tiers[t]},
                 "rates": {tid: round(p, 4) for tid, p in sorted(rate.items())}}
        out["models"].append(block)
        o = block["overall"]
        print(f"\n== {m['label']} ({m['role']}): {o['tasks']} tasks, tries/task {dict(tries)}, mean solve {o['mean']:.0%}, "
              f"in band {o['in_band']} ({o['in_band'] / o['tasks']:.0%}), mean p(1-p) {o['grpo_variance']}")
        print("   buckets:", o["buckets"])
        for t, s in block["by_tier"].items():
            print(f"   {t:9s}: {s['tasks']:3d} tasks, mean {s['mean']:.0%}, in band {s['in_band']}, buckets {s['buckets']}")
        for f, s in block["by_family"].items():
            print(f"   {f:5s}: {s['tasks']:3d} tasks, mean {s['mean']:.0%}, in band {s['in_band']}")
    json.dump(out, open(sys.argv[2], "w"), indent=1)


if __name__ == "__main__":
    main()
