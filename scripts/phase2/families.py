"""Task families. Each generator returns tasks whose key is computed by code from one site's data.

A task: {family, site_id, question, answer_type, key, meta}. Geometric families compute the key at every
tolerance in TOLERANCES and drop the task if the keys disagree, so no task depends on a borderline match.
"""
from __future__ import annotations

import random
from collections import deque

from world import DEFAULT_TOL, DOORS, HABITABLE, TOLERANCES, Site, touches

F1_TYPES = sorted(HABITABLE | {"BATHROOM", "BALCONY", "CORRIDOR", "STOREROOM"})


def _task(family, site, question, answer_type, key, **meta):
    return {"family": family, "site_id": site.site_id, "question": question,
            "answer_type": answer_type, "key": key, "meta": meta}


def _stable(fn):
    keys = [fn(t) for t in TOLERANCES]
    return keys[0] if all(k == keys[0] for k in keys) and keys[0] is not None else None


# F1 — area sum (easy) ----------------------------------------------------------------------------
def f1_area_sum(site: Site, rng: random.Random):
    apts = [a for a in site.apartments() if len(site.apartment_areas(a)) >= 4]
    if not apts:
        return None
    apt = rng.choice(apts)
    rooms = site.apartment_areas(apt)
    present = sorted(set(rooms.entity_subtype) & set(F1_TYPES))
    t = rng.choice(present)
    key = round(float(rooms[rooms.entity_subtype == t].m2.sum()), 2)
    q = f"What is the total floor area, in m^2, of all {t} areas in apartment {apt}?"
    return _task("F1_area_sum", site, q, "number", key, apartment_id=apt, area_type=t,
                 n_matching=int((rooms.entity_subtype == t).sum()))


# F2 — count apartments with a property (easy-medium) -----------------------------------------------
def f2_count_apartments(site: Site, rng: random.Random):
    a = site.areas()
    res = a[a.unit_usage == "RESIDENTIAL"].dropna(subset=["apartment_id"])
    buildings = [b for b, g in res.groupby("building_id") if g.apartment_id.nunique() >= 4]
    if not buildings:
        return None
    b = rng.choice(buildings)
    g = res[res.building_id == b]
    n_apts = g.apartment_id.nunique()
    options = []
    for t in ("BATHROOM", "BALCONY", "ROOM", "BEDROOM"):
        for k in (1, 2):
            per = g[g.entity_subtype == t].groupby("apartment_id").size()
            ans = int((per >= k).sum())
            if 0 < ans < n_apts:
                options.append((t, k, ans))
    if not options:
        return None
    t, k, ans = rng.choice(options)
    word = "at least one" if k == 1 else "at least two"
    q = f"In building {int(b)}, how many apartments have {word} {t} area{'s' if k > 1 else ''}?"
    return _task("F2_count_apartments", site, q, "integer", ans, building_id=int(b), area_type=t, k=k,
                 n_apartments=int(n_apts))


# F3 — habitable rooms without a window (medium) -------------------------------------------------------
def _rooms_without_window(site, apt, tol):
    rooms = site.apartment_areas(apt)
    hab = rooms[rooms.entity_subtype.isin(HABITABLE)]
    if hab.empty:
        return None
    n = 0
    for floor, g in hab.groupby("floor_id"):
        wins = [w for _, _, w in site.openings(floor, {"WINDOW"})]
        n += sum(1 for r in g.geom if not any(touches(r, w, tol) for w in wins))
    return n


def f3_rooms_without_window(site: Site, rng: random.Random):
    apts = site.apartments()
    rng.shuffle(apts)
    for apt in apts[:8]:
        key = _stable(lambda t: _rooms_without_window(site, apt, t))
        if key is not None:
            q = f"How many habitable rooms in apartment {apt} have no window?"
            return _task("F3_rooms_without_window", site, q, "integer", key, apartment_id=apt)
    return None


# F4 — doors from the entrance to the largest habitable room (hard) -------------------------------------
def _doors_to_largest(site, apt, tol):
    rooms = site.apartment_areas(apt)
    hab = rooms[rooms.entity_subtype.isin(HABITABLE)].sort_values("m2", ascending=False)
    if len(hab) < 2 or hab.m2.iloc[0] - hab.m2.iloc[1] < 0.01:
        return None          # no single largest room
    target = hab.index[0]
    ids = list(rooms.index)
    adj = {i: set() for i in ids}
    start = set()
    for floor, g in rooms.groupby("floor_id"):
        for _, kind, d in site.openings(floor, DOORS):
            hit = [i for i in g.index if touches(rooms.at[i, "geom"], d, tol)]
            if kind == "ENTRANCE_DOOR":
                start.update(hit)
            for i in hit:
                adj[i].update(j for j in hit if j != i)
    if not start:
        return None
    dist = {s: 1 for s in start}
    queue = deque(start)
    while queue:
        u = queue.popleft()
        for v in adj[u]:
            if v not in dist:
                dist[v] = dist[u] + 1
                queue.append(v)
    return dist.get(target)


def f4_doors_to_largest_room(site: Site, rng: random.Random):
    apts = site.apartments()
    rng.shuffle(apts)
    for apt in apts[:8]:
        key = _stable(lambda t: _doors_to_largest(site, apt, t))
        if key is not None:
            q = (f"You enter apartment {apt} through one of its entrance doors. What is the minimum number of "
                 f"doors you pass through, counting the entrance door, to reach its largest habitable room?")
            return _task("F4_doors_to_largest_room", site, q, "integer", key, apartment_id=apt)
    return None


# F5 — compliance list: small or windowless habitable rooms (medium-hard) -----------------------------------
def _non_compliant(site, apt, tol):
    rooms = site.apartment_areas(apt)
    hab = rooms[rooms.entity_subtype.isin(HABITABLE)]
    if len(hab) < 3:
        return None
    bad = []
    for floor, g in hab.groupby("floor_id"):
        wins = [w for _, _, w in site.openings(floor, {"WINDOW"})]
        for i, r in g.iterrows():
            if r.m2 < 10.0 or not any(touches(r.geom, w, tol) for w in wins):
                bad.append(int(r.area_id))
    return tuple(sorted(bad))


def f5_compliance_list(site: Site, rng: random.Random):
    apts = site.apartments()
    rng.shuffle(apts)
    for apt in apts[:8]:
        key = _stable(lambda t: _non_compliant(site, apt, t))
        if key is not None:
            q = (f"List the area_id of every habitable room in apartment {apt} that is smaller than 10 m^2 or "
                 f"has no window. Answer with the ids in ascending order separated by commas, or 'none'.")
            return _task("F5_compliance_list", site, q, "id_list", list(key), apartment_id=apt)
    return None


# F6 — floor with the largest residential area (medium) --------------------------------------------------
def f6_floor_most_area(site: Site, rng: random.Random):
    a = site.areas()
    res = a[a.unit_usage == "RESIDENTIAL"]
    options = []
    for b, g in res.groupby("building_id"):
        per = g.groupby("floor_id").m2.sum().sort_values(ascending=False)
        if len(per) >= 3 and per.iloc[0] - per.iloc[1] >= 0.5:
            options.append((int(b), int(per.index[0]), len(per)))
    if not options:
        return None
    b, floor, n = rng.choice(options)
    q = (f"In building {b}, which floor has the largest total area of residential areas (unit_usage RESIDENTIAL)? "
         f"Answer with its floor_id.")
    return _task("F6_floor_most_area", site, q, "integer", floor, building_id=b, n_floors=n)


FAMILIES = [f1_area_sum, f2_count_apartments, f3_rooms_without_window, f4_doors_to_largest_room,
            f5_compliance_list, f6_floor_most_area]


def balance(tasks, max_share=0.35, seed=0):
    """Trim each family's most common answer until it is at most max_share of that family's tasks.

    Only the over-represented answer is trimmed (repeatedly, in case another answer becomes the largest),
    so guessing the most common answer never pays more than max_share.
    """
    import json as _json
    from collections import defaultdict
    rng = random.Random(seed)
    out, by = [], defaultdict(list)
    for t in tasks:
        by[t["family"]].append(t)
    for fam, ts in by.items():
        groups = defaultdict(list)
        for t in ts:
            groups[str(len(t["key"])) if t["answer_type"] == "id_list" else _json.dumps(t["key"])].append(t)
        for g in groups.values():
            rng.shuffle(g)
        while len(groups) > 1:
            big = max(groups, key=lambda k: len(groups[k]))
            rest = sum(len(g) for k, g in groups.items() if k != big)
            allowed = int(max_share * rest / (1 - max_share))
            if len(groups[big]) <= allowed:
                break
            groups[big] = groups[big][:max(1, allowed)]
        for g in groups.values():
            out.extend(g)
    return out
