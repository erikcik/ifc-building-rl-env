"""Split Swiss Dwellings geometries.csv into one CSV per site (the per-site 'world')."""
import os, sys, pandas as pd
src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
seen = set()
for chunk in pd.read_csv(src, chunksize=300000):
    chunk["area_id"] = chunk["area_id"].astype("Int64")
    for site, g in chunk.groupby("site_id"):
        path = os.path.join(out, f"site_{site}.csv")
        g.drop(columns=["site_id"]).to_csv(path, mode="a", header=site not in seen, index=False)
        seen.add(site)
print("sites written:", len(seen))
