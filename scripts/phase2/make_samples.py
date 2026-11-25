"""Make the site split, measure how often each family yields a task, and write sample tasks.

usage: make_samples.py <sites_dir> <out_dir> [n_probe_sites]
"""
import glob, json, os, random, sys, time
from collections import Counter

sys.path.insert(0, os.path.dirname(__file__))
from families import FAMILIES, balance   # noqa: E402
from world import Site          # noqa: E402

sites_dir, out_dir = sys.argv[1], sys.argv[2]
n_probe = int(sys.argv[3]) if len(sys.argv) > 3 else 40
os.makedirs(out_dir, exist_ok=True)

# split by site, seed 0: 15% test, 10% dev, 75% train
files = sorted(glob.glob(os.path.join(sites_dir, "site_*.csv")))
ids = sorted(int(f.rsplit("site_", 1)[1].split(".")[0]) for f in files)
rng = random.Random(0)
shuffled = ids[:]
rng.shuffle(shuffled)
n_test, n_dev = round(0.15 * len(ids)), round(0.10 * len(ids))
split = {"test": sorted(shuffled[:n_test]), "dev": sorted(shuffled[n_test:n_test + n_dev]),
         "train": sorted(shuffled[n_test + n_dev:])}
json.dump({"seed": 0, "counts": {k: len(v) for k, v in split.items()}, **split},
          open(os.path.join(out_dir, "splits.json"), "w"))
print("split:", {k: len(v) for k, v in split.items()})

# probe train sites: yield per family + samples
probe = split["train"][:]
random.Random(1).shuffle(probe)
probe = probe[:n_probe]
yields, tasks, t0 = Counter(), [], time.time()
for sid in probe:
    site = Site.load(os.path.join(sites_dir, f"site_{sid}.csv"))
    for fam in FAMILIES:
        t = fam(site, random.Random(sid))
        if t:
            yields[t["family"]] += 1
            tasks.append(t)
print(f"probed {len(probe)} train sites in {time.time() - t0:.0f}s")
for fam in FAMILIES:
    name = fam.__name__
    k = [y for f, y in yields.items() if f.lower().startswith(name[:2].lower())]
    print(f"  {name}: task produced on {sum(k)} of {len(probe)} sites")
before = Counter(t["family"] for t in tasks)
tasks = balance(tasks)
after = Counter(t["family"] for t in tasks)
print("after balancing (cap the most common answer at 35%):", {f: f"{before[f]}->{after[f]}" for f in sorted(before)})
with open(os.path.join(out_dir, "probe_tasks.jsonl"), "w") as f:
    for t in tasks:
        f.write(json.dumps(t) + "\n")
print("tasks written:", len(tasks))
