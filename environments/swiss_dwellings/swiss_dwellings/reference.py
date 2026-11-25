"""Reference solver, written from the conventions text only (it shares no code with the task generator).

Runs inside the agent's sandbox: python3 reference.py <site.csv> <task.json>  ->  prints the answer.
If its answer and the generator's key disagree, the task or the conventions are wrong.
"""

import json
import sys
from collections import deque

import pandas as pd
from shapely import wkt

HABITABLE = {"ROOM", "BEDROOM", "LIVING_ROOM", "LIVING_DINING", "KITCHEN", "DINING", "OFFICE"}
TOL = 0.10


def load(path):
    df = pd.read_csv(path)
    df["shape"] = df["geometry"].map(wkt.loads)
    return df


def rooms_of(df, apt):
    return df[(df.entity_type == "area") & (df.apartment_id == apt) & (df.unit_usage == "RESIDENTIAL")]


def openings_on(df, floor, kinds):
    return df[(df.entity_type == "opening") & (df.floor_id == floor) & (df.entity_subtype.isin(kinds))]


def touches(area, opening):
    return area.buffer(TOL).intersects(opening)


def has_window(df, room):
    wins = openings_on(df, room.floor_id, {"WINDOW"})
    return any(touches(room.shape, w) for w in wins["shape"])


def solve(df, family, p):
    if family == "F1_area_sum":
        r = rooms_of(df, p["apartment_id"])
        return round(sum(s.area for s in r[r.entity_subtype == p["area_type"]]["shape"]), 2)

    if family == "F2_count_apartments":
        a = df[(df.entity_type == "area") & (df.unit_usage == "RESIDENTIAL")
               & (df.building_id == p["building_id"]) & df.apartment_id.notna()]
        counts = {apt: int((g.entity_subtype == p["area_type"]).sum()) for apt, g in a.groupby("apartment_id")}
        return sum(1 for c in counts.values() if c >= p["k"])

    if family == "F3_rooms_without_window":
        r = rooms_of(df, p["apartment_id"])
        return sum(1 for room in r.itertuples() if room.entity_subtype in HABITABLE and not has_window(df, room))

    if family == "F5_compliance_list":
        r = rooms_of(df, p["apartment_id"])
        return sorted(int(room.area_id) for room in r.itertuples()
                      if room.entity_subtype in HABITABLE and (room.shape.area < 10.0 or not has_window(df, room)))

    if family == "F6_floor_most_area":
        a = df[(df.entity_type == "area") & (df.unit_usage == "RESIDENTIAL") & (df.building_id == p["building_id"])]
        totals = {}
        for room in a.itertuples():
            totals[room.floor_id] = totals.get(room.floor_id, 0.0) + room.shape.area
        return int(max(totals, key=totals.get))

    if family == "F4_doors_to_largest_room":
        r = rooms_of(df, p["apartment_id"])
        rooms = list(r.itertuples())
        hab = [x for x in rooms if x.entity_subtype in HABITABLE]
        target = max(hab, key=lambda x: x.shape.area).Index
        neighbours = {x.Index: set() for x in rooms}
        dist = {}
        for floor in {x.floor_id for x in rooms}:
            here = [x for x in rooms if x.floor_id == floor]
            for d in openings_on(df, floor, {"DOOR", "ENTRANCE_DOOR"}).itertuples():
                hit = [x.Index for x in here if touches(x.shape, d.shape)]
                if d.entity_subtype == "ENTRANCE_DOOR":
                    for i in hit:
                        dist[i] = 1
                for i in hit:
                    neighbours[i].update(j for j in hit if j != i)
        queue = deque(dist)
        while queue:
            u = queue.popleft()
            for v in neighbours[u]:
                if v not in dist:
                    dist[v] = dist[u] + 1
                    queue.append(v)
        return dist.get(target)

    if family == "F7_daylight_rule":
        r = rooms_of(df, p["apartment_id"])
        bad = []
        for room in r.itertuples():
            if room.entity_subtype not in HABITABLE:
                continue
            wins = openings_on(df, room.floor_id, {"WINDOW"})
            total = 0.0
            for w in wins.itertuples():
                if touches(room.shape, w.shape):
                    c = list(w.shape.minimum_rotated_rectangle.exterior.coords)
                    width = max(((c[i + 1][0] - c[i][0]) ** 2 + (c[i + 1][1] - c[i][1]) ** 2) ** 0.5 for i in range(4))
                    total += width * float(w.height)
            if total < 0.10 * room.shape.area:
                bad.append(int(room.area_id))
        return sorted(bad)

    if family == "F8_through_rooms":
        r = rooms_of(df, p["apartment_id"])
        rooms = list(r.itertuples())
        neighbours = {x.Index: set() for x in rooms}
        entrance = set()
        for floor in {x.floor_id for x in rooms}:
            here = [x for x in rooms if x.floor_id == floor]
            for d in openings_on(df, floor, {"DOOR", "ENTRANCE_DOOR"}).itertuples():
                hit = [x.Index for x in here if touches(x.shape, d.shape)]
                if d.entity_subtype == "ENTRANCE_DOOR":
                    entrance.update(hit)
                for i in hit:
                    neighbours[i].update(j for j in hit if j != i)

        def reachable(without):
            seen = {s for s in entrance if s != without}
            todo = list(seen)
            while todo:
                u = todo.pop()
                for v in neighbours[u] - {without} - seen:
                    seen.add(v)
                    todo.append(v)
            return seen

        everything = reachable(None)
        return sum(1 for x in rooms if x.entity_subtype in HABITABLE
                   and len(reachable(x.Index)) < len(everything) - 1)

    if family == "F9_outdoor_ratio":
        a = df[(df.entity_type == "area") & (df.unit_usage == "RESIDENTIAL") & df.apartment_id.notna()]
        best, best_ratio = None, -1.0
        for apt, g in a.groupby("apartment_id"):
            hab = sum(s.area for t, s in zip(g.entity_subtype, g["shape"]) if t in HABITABLE)
            out = sum(s.area for t, s in zip(g.entity_subtype, g["shape"]) if t in {"BALCONY", "LOGGIA", "TERRACE"})
            if hab > 0 and out > 0 and out / hab > best_ratio:
                best, best_ratio = apt, out / hab
        return best

    raise ValueError(f"unknown family {family}")


def main():
    df = load(sys.argv[1])
    task = json.load(open(sys.argv[2]))
    value = solve(df, task["family"], task["meta"])
    t = task["answer_type"]
    if t == "text":
        print(value)
    elif t == "number":
        print(f"{float(value):.2f}")
    elif t == "integer":
        print("NONE" if value is None else int(value))
    else:
        print(", ".join(str(v) for v in value) if value else "none")


if __name__ == "__main__":
    main()
