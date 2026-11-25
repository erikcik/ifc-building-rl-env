"""Run the independent reference solver on every task and grade it against the generator's key.

usage: check_reference.py <sites_dir> <tasks_dir> <out_json>
"""
import json, os, sys
from collections import Counter, defaultdict
from multiprocessing import Pool

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "environments", "swiss_dwellings"))
from swiss_dwellings import reference                 # noqa: E402
from swiss_dwellings.grading import format_answer, grade  # noqa: E402

sites_dir, tasks_dir, out_path = (sys.argv[1:4] + [None, None, None])[:3]


def check_site(args):
    sid, tasks = args
    df = reference.load(os.path.join(sites_dir, f"site_{sid}.csv"))
    out = []
    for t in tasks:
        try:
            v = reference.solve(df, t["family"], t["meta"])
            ans = "NONE" if v is None else format_answer(t["answer_type"], v)
        except Exception as e:  # a crash is a disagreement too
            ans = f"ERROR {type(e).__name__}: {e}"
        out.append((t["split"], t["family"], t["id"], ans, t["key"],
                    grade(f"<answer>{ans}</answer>", t["answer_type"], t["key"])))
    return out



def main():
    by_site = defaultdict(list)
    for split in ("train", "dev", "test"):
        for line in open(os.path.join(tasks_dir, f"{split}.jsonl")):
            t = json.loads(line)
            t["split"] = split
            by_site[t["site_id"]].append(t)

    with Pool(12) as pool:
        results = [r for rs in pool.imap_unordered(check_site, by_site.items()) for r in rs]

    ok, total = Counter(), Counter()
    bad = []
    for split, fam, tid, ans, key, score in results:
        total[(split, fam)] += 1
        ok[(split, fam)] += score == 1.0
        if score != 1.0:
            bad.append({"split": split, "family": fam, "id": tid, "reference": ans, "key": key})
    for split in ("train", "dev", "test"):
        row = [f"{fam.split('_')[0]} {ok[(split, fam)]}/{total[(split, fam)]}" for (s, fam) in sorted(total) if s == split]
        print(split, "agree:", ", ".join(row))
    print(f"overall: {sum(ok.values())}/{sum(total.values())} agree; {len(bad)} disagreements")
    json.dump(bad, open(out_path, "w"), indent=1)
    for b in bad[:10]:
        print("  ", b)


if __name__ == "__main__":
    main()
