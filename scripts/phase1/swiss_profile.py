import sys, pandas as pd
p = sys.argv[1]
cols = ["apartment_id","site_id","building_id","plan_id","floor_id","unit_id","area_id","unit_usage","entity_type","entity_subtype","elevation","height"]
df = pd.read_csv(p, usecols=cols)
print("rows", len(df))
print("sites", df.site_id.nunique(), "buildings", df.building_id.nunique(), "floors", df.floor_id.nunique(), "plans", df.plan_id.nunique(), "units", df.unit_id.nunique())
print("apartments (site,apt)", df.dropna(subset=["apartment_id"]).groupby(["site_id","apartment_id"]).ngroups)
print(df.entity_type.value_counts().to_dict())
for t in ("area","opening","separator","feature"):
    print(t, df[df.entity_type==t].entity_subtype.value_counts().head(25).to_dict())
print("unit_usage", df.unit_usage.value_counts(dropna=False).to_dict())
b = df.groupby("building_id").floor_id.nunique()
print("floors per building: median", b.median(), "max", b.max())
s = df.groupby("site_id").building_id.nunique()
print("buildings per site: median", s.median(), "max", s.max())
print("height values (top):", df.height.round(2).value_counts().head(5).to_dict())
