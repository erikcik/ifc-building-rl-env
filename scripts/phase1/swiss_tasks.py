import sys, collections, pandas as pd
from shapely import wkt
from shapely.ops import unary_union
p, site = sys.argv[1], int(sys.argv[2])
it = pd.read_csv(p, chunksize=400000)
df = pd.concat([c[c.site_id==site] for c in it])
df["geom"] = df.geometry.map(wkt.loads)
apt_id = df[df.entity_type=="area"].apartment_id.dropna().iloc[0]
A = df[df.apartment_id==apt_id]
floor = A.floor_id.iloc[0]
F = df[df.floor_id==floor]
rooms = A[A.entity_type=="area"].copy()
rooms["m2"] = rooms.geom.map(lambda g: g.area)
print("site", site, "apartment", apt_id[:8], "floor", floor, "building", A.building_id.iloc[0])
print(rooms.groupby("entity_subtype").m2.agg(["count","sum"]).round(2).to_dict("index"))
wins = F[(F.entity_type=="opening")&(F.entity_subtype=="WINDOW")].geom.tolist()
doors = F[(F.entity_type=="opening")&(F.entity_subtype.isin(["DOOR","ENTRANCE_DOOR"]))]
def touches(room, op, tol=0.25): return room.buffer(tol).intersects(op)
with_win = [r.entity_subtype for r in rooms.itertuples() if any(touches(r.geom, w) for w in wins)]
print("rooms with a window:", collections.Counter(with_win))
# door -> rooms of this apartment
links=[]
for d in doors.itertuples():
    hit=[r.entity_subtype for r in rooms.itertuples() if touches(r.geom, d.geom, 0.15)]
    if hit: links.append((d.entity_subtype, sorted(hit)))
print("doors touching this apartment's rooms:", len(links)); print("  examples:", links[:6])
# trap: same apartment_id at other sites?
print("floors in building sharing this floor's plan_id:", df[df.plan_id==A.plan_id.iloc[0]].floor_id.nunique())
print("apartments on this site:", df.apartment_id.dropna().nunique(), "buildings:", df.building_id.nunique())
