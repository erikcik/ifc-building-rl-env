"""Pick the Phase 4 task lists from the dev split: a 100-task pilot spread across families,
a 12-task calibration subset (2 per family) and a 30-task Sonnet slice (5 per family)."""
import json, random, sys
from collections import defaultdict

tasks_path, out_dir = sys.argv[1], sys.argv[2]
by = defaultdict(list)
for line in open(tasks_path):
    t = json.loads(line)
    by[t["family"]].append(t["id"])
rng = random.Random(4)
fams = sorted(by)
per = {f: 17 for f in fams}
for f in fams[-2:]:
    per[f] = 16                                  # 4 x 17 + 2 x 16 = 100
pilot, calib, sonnet = [], [], []
for f in fams:
    ids = sorted(by[f]); rng.shuffle(ids)
    chosen = ids[:per[f]]
    pilot += chosen; calib += chosen[:2]; sonnet += chosen[:5]
for name, ids in (("pilot", pilot), ("calib", calib), ("sonnet", sonnet)):
    open(f"{out_dir}/{name}_ids.txt", "w").write("\n".join(ids) + "\n")
    print(name, len(ids))
