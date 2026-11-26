"""For each failed try in an IFC screen run: did the model's answer match one of the task's recorded shortcuts?

usage: trap_attribution.py <run_dir> [<run_dir> ...]
Prints, per family: tries, solved, and the failed tries split into
  - "shortcut: <name>"  the answer equals what that shortcut gives (the designed trap caught it)
  - "no answer"         no <answer> tag (ran out of turns, or forgot the tag)
  - "other wrong"       an answer that matches no recorded shortcut
plus per-task solve counts, so the per-task pass-rate spread (the variance GRPO needs) is visible.
"""
import collections, json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "environments", "ifc_buildings"))
from ifc_buildings.grading import extract_answer, grade  # noqa: E402


def classify(text, d):
    if extract_answer(text) is None:
        return "no answer"
    for name, value in (d["meta"].get("shortcuts") or {}).items():
        if value is None or value == d["key"]:
            continue
        if grade(text, d["answer_type"], value) == 1.0:
            return f"shortcut: {name}"
    return "other wrong"


def main():
    fam_stats = collections.defaultdict(collections.Counter)
    per_task = collections.defaultdict(list)
    fam_of = {}
    for rd in sys.argv[1:]:
        for line in open(os.path.join(rd, "traces.jsonl")):
            ep = json.loads(line)
            d = ep["task"]["data"]
            tr = ep["traces"][-1]
            c = (tr.get("rewards") or {}).get("correct")
            c = c.get("score") if isinstance(c, dict) else (c or 0.0)
            msgs = [n["message"] for n in tr["nodes"] if (n.get("message") or {}).get("role") == "assistant"]
            text = str(msgs[-1].get("content") or "") if msgs else ""
            fam = d["family"].split("_")[0]
            fam_of[d["id"]] = fam
            per_task[d["id"]].append(c)
            fam_stats[fam]["tries"] += 1
            if c == 1.0:
                fam_stats[fam]["solved"] += 1
            else:
                fam_stats[fam][classify(text, d)] += 1
    order = sorted(fam_stats, key=lambda f: int(f[2:]))
    for fam in order:
        s = fam_stats[fam]
        fails = {k: v for k, v in s.items() if k not in ("tries", "solved")}
        tasks = [t for t in per_task if fam_of[t] == fam]
        rates = sorted(round(sum(per_task[t]) / len(per_task[t]), 2) for t in tasks)
        print(f"{fam:5s} solved {s['solved']}/{s['tries']} ({s['solved'] / s['tries']:.0%}) | misses: {fails} | per-task rates {rates}")


if __name__ == "__main__":
    main()
