"""Phase 5: what changed in behaviour, and the tasks that changed most, base Qwen3.8-27B vs the trained model.

usage: python scripts/phase5/examples.py <baseline run dir> <trained run dir> [...] --trained-families IF2,IF5,...
       [--out data/phase5_examples.json]

Training targeted one failure: running out of 20 turns without answering. So beside the solve rate (compare.py) this
reports the behaviour itself, per group of families: turns per episode, share that ran out of turns, share that gave
an answer, and output tokens. Then it lists the test tasks whose solve rate moved most in each direction, with every
try. Per-task swings of one or two tries are within noise; read them with compare.py's confidence intervals.
"""
import argparse, collections, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TASKS = os.path.join(ROOT, "environments", "ifc_buildings", "ifc_buildings", "tasks")


def tries(run_dirs):
    out = collections.defaultdict(list)
    for d in run_dirs:
        for line in open(os.path.join(d, "traces.jsonl")):
            r = json.loads(line)
            if not r.get("ok") or r.get("errors"):
                continue
            for t in r["traces"]:
                out[r["task"]["data"]["id"]].append({
                    "solved": t["rewards"]["correct"]["score"] == 1.0,
                    "turns": len(t.get("calls") or []),
                    "stop": t["stop_condition"],
                    "answered": (t.get("metrics") or {}).get("answered", 0.0) == 1.0,
                    "tokens": t.get("num_output_tokens") or 0,
                })
    return out


def behaviour(ids, by_task):
    ts = [t for i in ids for t in by_task.get(i, [])]
    if not ts:
        return None
    n = len(ts)
    return {"tries": n, "solved": sum(t["solved"] for t in ts) / n, "turns": sum(t["turns"] for t in ts) / n,
            "out_of_turns": sum(t["stop"] == "max_turns" for t in ts) / n,
            "answered": sum(t["answered"] for t in ts) / n, "tokens": sum(t["tokens"] for t in ts) / n}


def fmt_tries(ts):
    return ", ".join(("solved" if t["solved"] else "ran out of turns" if t["stop"] == "max_turns" else "wrong answer")
                     + f" ({t['turns']} turns)" for t in ts)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("baseline")
    ap.add_argument("trained", nargs="+")
    ap.add_argument("--trained-families", required=True)
    ap.add_argument("--top", type=int, default=6)
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "phase5_examples.json"))
    a = ap.parse_args()
    test = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(TASKS, "test.jsonl"))}
    fams = set(a.trained_families.split(","))
    base, trained = tries([a.baseline]), tries(a.trained)
    groups = {"trained families": [i for i in test if test[i]["family"].split("_")[0] in fams],
              "other families": [i for i in test if test[i]["family"].split("_")[0] not in fams]}
    res = {"behaviour": {g: {"base": behaviour(ids, base), "trained": behaviour(ids, trained)} for g, ids in groups.items()}}

    rate = lambda ts: sum(t["solved"] for t in ts) / len(ts)
    moved = sorted(((rate(trained[i]) - rate(base[i]), i) for i in test if base.get(i) and trained.get(i)), reverse=True)
    pick = lambda rows: [{"task": i, "family": test[i]["family"], "question": test[i]["question"], "key": test[i]["key"],
                          "base": base[i], "trained": trained[i], "change": d} for d, i in rows]
    res["gains"] = pick([m for m in moved if m[0] > 0][: a.top])
    res["losses"] = pick([m for m in reversed(moved) if m[0] < 0][: a.top])
    res["counts"] = {"tasks_up": sum(d > 0 for d, _ in moved), "tasks_down": sum(d < 0 for d, _ in moved),
                     "tasks_same": sum(d == 0 for d, _ in moved)}
    json.dump(res, open(a.out, "w"), indent=1)

    print("behaviour (per try)            tries  solved  turns  out of turns  answered  output tokens")
    for g, v in res["behaviour"].items():
        for who in ("base", "trained"):
            b = v[who]
            if b:
                print(f"{g:16} {who:8} {b['tries']:9} {b['solved']:7.1%} {b['turns']:6.1f} {b['out_of_turns']:12.0%}"
                      f" {b['answered']:9.0%} {b['tokens']:12.0f}")
    print(f"\ntasks whose solve rate went up {res['counts']['tasks_up']}, down {res['counts']['tasks_down']}, "
          f"unchanged {res['counts']['tasks_same']}")
    for title, rows in (("biggest gains", res["gains"]), ("biggest losses", res["losses"])):
        print(f"\n{title}:")
        for r in rows:
            print(f"  {r['task']} ({r['change']:+.0%})\n    base:    {fmt_tries(r['base'])}\n    trained: {fmt_tries(r['trained'])}")
    print("\nwrote", os.path.relpath(a.out, ROOT))


if __name__ == "__main__":
    main()
