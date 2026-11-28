"""Phase 5 results: base Qwen3.8-27B vs the GRPO-trained adapter on the held-out test buildings.

usage: python scripts/phase5/compare.py <baseline run dir> <final run dir> [--out data/phase5_results.json]

Both runs are verifiers runs on the test split (data/runs/<dir>/traces.jsonl). Per task, the solve rate is the mean
reward over its tries (the baseline has 2 tries per task, the final test 1), so "per-try solve rate" is comparable
across runs with different try counts. The difference is paired by task; its 95% interval is a bootstrap over tasks.
"Never screened" = test tasks that appear in no earlier (OpenRouter) run, so no choice made during task design saw
them.
"""
import argparse, collections, glob, json, os, random

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TASKS = os.path.join(ROOT, "environments", "ifc_buildings", "ifc_buildings", "tasks")


def per_task(run_dir):
    out = collections.defaultdict(list)
    for line in open(os.path.join(run_dir, "traces.jsonl")):
        r = json.loads(line)
        if not r.get("ok") or r.get("errors"):
            continue                                   # an infrastructure failure is not a try
        tid = r["task"]["data"]["id"]
        for t in r["traces"]:
            out[tid].append(float(t["rewards"]["correct"]["score"]))
    return out


def screened_ids():
    """Task ids seen by any run that did not run on the pod (pod configs point at 127.0.0.1)."""
    seen = set()
    for rd in glob.glob(os.path.join(ROOT, "data", "runs", "ifc-buildings--*")):
        cfgs = " ".join(open(f).read() for f in glob.glob(os.path.join(rd, "configs", "*")) if os.path.isfile(f))
        if "127.0.0.1" in cfgs:
            continue
        for line in open(os.path.join(rd, "traces.jsonl")):
            seen.add(json.loads(line)["task"]["data"]["id"])
    return seen


def boot(diffs, n=10000, seed=0):
    rng = random.Random(seed)
    k = len(diffs)
    means = sorted(sum(rng.choice(diffs) for _ in range(k)) / k for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n)]


def summarize(ids, base, final):
    ids = [t for t in ids if base.get(t) and final.get(t)]
    if not ids:
        return None
    b = [sum(base[t]) / len(base[t]) for t in ids]
    f = [sum(final[t]) / len(final[t]) for t in ids]
    d = [y - x for x, y in zip(b, f)]
    lo, hi = boot(d)
    return {"tasks": len(ids), "base": sum(b) / len(b), "final": sum(f) / len(f), "diff": sum(d) / len(d),
            "ci95": [lo, hi], "gained": sum(1 for x, y in zip(b, f) if y > x), "lost": sum(1 for x, y in zip(b, f) if y < x)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("baseline")
    ap.add_argument("final", nargs="+", help="one or more run dirs of the trained model (their tries are pooled)")
    ap.add_argument("--trained-families", default="", help="comma-separated families the training drew from")
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "phase5_results.json"))
    a = ap.parse_args()
    test = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(TASKS, "test.jsonl"))}
    base, final = per_task(a.baseline), collections.defaultdict(list)
    for d in a.final:
        for tid, tries in per_task(d).items():
            final[tid] += tries
    fresh = [t for t in test if t not in screened_ids()]
    trained = set(filter(None, a.trained_families.split(",")))
    res = {"all": summarize(list(test), base, final), "never_screened": summarize(fresh, base, final), "families": {}}
    if trained:
        res["trained_families"] = summarize([t for t in test if test[t]["family"].split("_")[0] in trained], base, final)
        res["other_families"] = summarize([t for t in test if test[t]["family"].split("_")[0] not in trained], base, final)
    fams = collections.defaultdict(list)
    for tid, t in test.items():
        fams[t["family"].split("_")[0]].append(tid)
    for fam in sorted(fams, key=lambda f: int(f[2:])):
        res["families"][fam] = summarize(fams[fam], base, final)
    res["tries"] = {"baseline": sum(map(len, base.values())), "final": sum(map(len, final.values()))}
    json.dump(res, open(a.out, "w"), indent=1)

    def row(name, s):
        if s:
            print(f"{name:16} {s['tasks']:4}  {s['base']:6.1%} -> {s['final']:6.1%}  {s['diff']:+6.1%} "
                  f"[{s['ci95'][0]:+.1%}, {s['ci95'][1]:+.1%}]  gained {s['gained']:3}  lost {s['lost']:3}")
    print(f"{'':16} tasks  base  ->  final   diff   95% CI             tries: {res['tries']}")
    row("all test", res["all"])
    row("trained families", res.get("trained_families"))
    row("other families", res.get("other_families"))
    row("never screened", res["never_screened"])
    for fam, s in res["families"].items():
        row(fam, s)
    print("wrote", os.path.relpath(a.out, ROOT))


if __name__ == "__main__":
    main()
