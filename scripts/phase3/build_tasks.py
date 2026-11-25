"""Generate every task for every site, balance each split, and write the package's tasks/<split>.jsonl.

usage: build_tasks.py <sites_dir> <splits.json> <package_tasks_dir>
"""
import json, os, random, sys, time
from collections import Counter

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "phase2"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "environments", "swiss_dwellings"))
from families import FAMILIES, balance              # noqa: E402
from world import CONVENTIONS, Site                 # noqa: E402
from swiss_dwellings.prompts import CONVENTIONS as PACKAGE_CONVENTIONS  # noqa: E402

assert CONVENTIONS == PACKAGE_CONVENTIONS, "generator and package conventions differ"

sites_dir, splits_path, out_dir = sys.argv[1:4]
splits = json.load(open(splits_path))
os.makedirs(out_dir, exist_ok=True)
for split in ("train", "dev", "test"):
    t0, tasks = time.time(), []
    for sid in splits[split]:
        site = Site.load(os.path.join(sites_dir, f"site_{sid}.csv"))
        for fam in FAMILIES:
            t = fam(site, random.Random(sid))
            if t:
                t["id"] = f"{t['family'].split('_')[0]}-s{sid}"
                tasks.append(t)
    raw = Counter(t["family"] for t in tasks)
    tasks = balance(tasks, seed=0)
    tasks.sort(key=lambda t: (t["site_id"], t["family"]))
    with open(os.path.join(out_dir, f"{split}.jsonl"), "w") as f:
        for t in tasks:
            f.write(json.dumps(t) + "\n")
    kept = Counter(t["family"] for t in tasks)
    print(f"{split}: {len(splits[split])} sites -> {len(tasks)} tasks in {time.time() - t0:.0f}s; "
          + ", ".join(f"{k.split('_')[0]} {kept[k]}/{raw[k]}" for k in sorted(raw)))
