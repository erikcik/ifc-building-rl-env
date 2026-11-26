"""Harder task families (v2 prototype). Same world, same conventions, more reasoning steps per task.

F7 daylight rule   - building-code style check: window area (width x height) >= 10% of floor area
F8 through-rooms   - rooms you must walk through: graph connectivity, not just a shortest path
F9 site ranking    - a ratio for every apartment on the site, then the maximum
Keys are computed by code; geometric families must agree at every tolerance in TOLERANCES.
"""
from __future__ import annotations

import os
import random
import sys
from collections import deque

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "phase2"))
from world import DOORS, HABITABLE, TOLERANCES, Site, touches  # noqa: E402

OUTDOOR = {"BALCONY", "LOGGIA", "TERRACE"}

EXTRA_CONVENTIONS = """\
- A window's area is its width times its height: the width is the length of the longer side of the window
  polygon's minimum rotated rectangle (shapely: polygon.minimum_rotated_rectangle), the height is its "height".
- The daylight rule: a habitable room passes if the total area of the windows that touch it is at least 10% of
  its floor area.
- A habitable room is a through-room if, after removing it, at least one other area of the apartment can no
  longer be reached from the apartment's entrance doors (moving only through doors, as above).
"""


def _task(family, site, question, answer_type, key, **meta):
    return {"family": family, "site_id": site.site_id, "question": question,
            "answer_type": answer_type, "key": key, "meta": meta}


def _stable(fn):
    keys = [fn(t) for t in TOLERANCES]
    return keys[0] if keys[0] is not None and all(k == keys[0] for k in keys) else None


def window_area(row) -> float:
    rect = row.geom.minimum_rotated_rectangle
    xs, ys = rect.exterior.coords.xy
    sides = [((xs[i + 1] - xs[i]) ** 2 + (ys[i + 1] - ys[i]) ** 2) ** 0.5 for i in range(4)]
    return max(sides) * float(row.height)


# F7 - daylight rule ----------------------------------------------------------------------------------
def _daylight_fails(site, apt, tol):
    rooms = site.apartment_areas(apt)
    hab = rooms[rooms.entity_subtype.isin(HABITABLE)]
    if len(hab) < 2:
        return None
    df = site.df
    bad = []
    for floor, g in hab.groupby("floor_id"):
        wins = df[(df.entity_type == "opening") & (df.floor_id == floor) & (df.entity_subtype == "WINDOW")]
        for _, r in g.iterrows():
            area_w = sum(window_area(w) for w in wins.itertuples() if touches(r.geom, w.geom, tol))
            bad.append(int(r.area_id)) if area_w < 0.10 * r.m2 else None
    return tuple(sorted(bad))


def f7_daylight_rule(site: Site, rng: random.Random):
    apts = site.apartments()
    rng.shuffle(apts)
    for apt in apts[:8]:
        key = _stable(lambda t: _daylight_fails(site, apt, t))
        if key is not None:
            q = (f"Under the daylight rule, which habitable rooms of apartment {apt} fail? Answer with their area_id "
                 f"in ascending order separated by commas, or 'none'.")
            return _task("F7_daylight_rule", site, q, "id_list", list(key), apartment_id=apt)
    return None


# F8 - through-rooms ------------------------------------------------------------------------------------
def _through_rooms(site, apt, tol):
    rooms = site.apartment_areas(apt)
    if len(rooms) < 4:
        return None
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

    def reach(removed):
        seen = {s for s in start if s != removed}
        q = deque(seen)
        while q:
            u = q.popleft()
            for v in adj[u]:
                if v != removed and v not in seen:
                    seen.add(v)
                    q.append(v)
        return seen

    base = reach(None)
    if len(base) < len(ids):
        return None                      # some area unreachable even with nothing removed: ambiguous, drop
    hab = rooms[rooms.entity_subtype.isin(HABITABLE)].index
    return sum(1 for h in hab if len(reach(h) - {h}) < len(base) - 1)


def f8_through_rooms(site: Site, rng: random.Random):
    apts = site.apartments()
    rng.shuffle(apts)
    for apt in apts[:8]:
        key = _stable(lambda t: _through_rooms(site, apt, t))
        if key is not None:
            q = f"How many habitable rooms of apartment {apt} are through-rooms?"
            return _task("F8_through_rooms", site, q, "integer", key, apartment_id=apt)
    return None


# F9 - site ranking ---------------------------------------------------------------------------------------
def f9_outdoor_ratio(site: Site, rng: random.Random):
    a = site.areas()
    res = a[(a.unit_usage == "RESIDENTIAL") & a.apartment_id.notna()]
    ratios = {}
    for apt, g in res.groupby("apartment_id"):
        hab = g[g.entity_subtype.isin(HABITABLE)].m2.sum()
        out = g[g.entity_subtype.isin(OUTDOOR)].m2.sum()
        if hab > 0 and out > 0:
            ratios[apt] = out / hab
    if len(ratios) < 4:
        return None
    ranked = sorted(ratios.items(), key=lambda kv: kv[1], reverse=True)
    if ranked[0][1] - ranked[1][1] < 0.01 * ranked[0][1]:
        return None                      # no clear winner
    q = ("Among the apartments on this site that have outdoor space, which has the largest ratio of outdoor area "
         "(BALCONY, LOGGIA and TERRACE) to habitable-room area? Answer with its apartment_id.")
    return _task("F9_outdoor_ratio", site, q, "text", ranked[0][0], n_apartments=len(ratios))


FAMILIES_V2 = [f7_daylight_rule, f8_through_rooms, f9_outdoor_ratio]
