"""IFC task families v2: IF1-IF6 on all buildings, plus IF7-IF11, whose instances are chosen where a shortcut fails.

Run inside the ifc-buildings-agent image (keys use the agent's ifcopenshell):
  docker run --rm -v <repo>/scripts/ifc:/scripts:ro -v <repo>/data/ifc:/data:ro -v <out>:/out \\
      ifc-buildings-agent:0.1 python3 /scripts/families_v2.py /data /out

Every rule a task depends on is stated in the conventions (environments/ifc_buildings/ifc_buildings/prompts.py).
For IF7-IF11 an instance is kept only if at least one "trap" is present: a reasonable shortcut (direct containment
only, no unit conversion, counting boundary records instead of elements, occurrence-only properties, skipping
windowless rooms) gives a different answer from the defined one. Each task records its traps and the shortcut
answers in `meta`, so the screen can tell which trap caught a model.

Writes <out>/{train,dev,test}.jsonl with a building-level split, and <out>/stats.json.
"""
import collections, glob, json, os, random, sys
from multiprocessing import Pool

import ifcopenshell
import ifcopenshell.util.element as ue
import ifcopenshell.util.unit as uu

sys.path.insert(0, os.path.dirname(__file__))
import families as v1  # noqa: E402  IF1-IF6 generators

SPLIT = {
    "dev": ["4351", "dental_clinic", "digital_hub", "smiley_west", "samuel_macalister_sample_house"],
    "test": ["molio", "fantasy_office_building_2", "wbdg_office", "fantasy_office_building_3", "west_riverside_hospital",
             "fantasy_hotel_2"],
}
PER_NEW = 4                  # tasks per new family per building (fewer if the building has fewer trap instances)
NARROW = 0.90                # m, door width threshold (IF2, IF11)
DAYLIGHT = 0.10              # window-to-floor ratio threshold (IF10)


def split_of(project):
    for s, ps in SPLIT.items():
        if project in ps:
            return s
    return "train"


# ---- the definitions, implemented once ----------------------------------------------------------------------
class Model:
    def __init__(self, path):
        self.f = f = ifcopenshell.open(path)
        self.project = path.rstrip("/").split("/")[-2]
        self.s_len = uu.calculate_unit_scale(f)
        self.s_area = uu.calculate_unit_scale(f, "AREAUNIT")
        names = collections.Counter(s.Name for s in f.by_type("IfcBuildingStorey"))
        self.storeys = [s for s in f.by_type("IfcBuildingStorey") if names[s.Name] == 1 and s.Name]
        # spaces under each storey (aggregation, any depth through spaces)
        self.st_spaces = collections.defaultdict(list)
        for sp in f.by_type("IfcSpace"):
            p = ue.get_aggregate(sp)
            while p is not None and not p.is_a("IfcBuildingStorey"):
                p = ue.get_aggregate(p) if p.is_a("IfcSpace") else None
            if p is not None:
                self.st_spaces[p.id()].append(sp)
        # element -> storey (contained directly, via a space on the storey, or as part of a contained element)
        holder = {}
        for st in f.by_type("IfcBuildingStorey"):          # every storey, so building-level counts miss nothing
            holder[st.id()] = st
            for sp in self.st_spaces[st.id()]:
                holder[sp.id()] = st
        contained = {}
        for rel in f.by_type("IfcRelContainedInSpatialStructure"):
            st = holder.get(rel.RelatingStructure.id())
            if st is not None:
                for e in rel.RelatedElements:
                    contained[e.id()] = st
        parent = {}
        for rel in f.by_type("IfcRelAggregates"):
            if rel.RelatingObject.is_a("IfcElement"):
                for c in rel.RelatedObjects:
                    parent[c.id()] = rel.RelatingObject.id()
        self.storey_of, self.is_part = {}, {}
        for cls in ("IfcDoor", "IfcWindow", "IfcWall"):
            for e in f.by_type(cls):
                node, hops = e.id(), 0
                while node not in contained and node in parent and hops < 6:
                    node, hops = parent[node], hops + 1
                if node in contained:
                    self.storey_of[e.id()] = contained[node]
                    self.is_part[e.id()] = hops > 0
        # space boundaries: unique elements per space, and raw record counts
        self.sb_unique = collections.defaultdict(set)
        self.sb_records = collections.Counter()
        for rb in f.by_type("IfcRelSpaceBoundary"):
            e, sp = rb.RelatedBuildingElement, rb.RelatingSpace
            if e is None or sp is None or not sp.is_a("IfcSpace"):
                continue
            self.sb_unique[sp.id()].add(e)
            self.sb_records[(sp.id(), e.is_a("IfcDoor"), e.is_a("IfcWindow"))] += 1
        # door/window -> the element whose opening it fills (IfcRelFillsElement, then IfcRelVoidsElement)
        self.host = {}
        for rel in f.by_type("IfcRelFillsElement"):
            for v in rel.RelatingOpeningElement.VoidsElements or []:
                self.host[rel.RelatedBuildingElement.id()] = v.RelatingBuildingElement

    def on(self, cls, st):
        return [e for e in self.f.by_type(cls) if e.id() in self.storey_of and self.storey_of[e.id()].id() == st.id()]

    def net_area(self, sp):
        return v1.net_area(sp, self.s_area)

    def prop(self, el, pset, name):
        """The element's own value, else its type's (None if neither records one)."""
        v = ue.get_psets(el, psets_only=True, should_inherit=False).get(pset, {}).get(name)
        if v is not None:
            return v, "occ"
        t = ue.get_type(el)
        if t is not None:
            v = ue.get_psets(t, psets_only=True).get(pset, {}).get(name)
            if v is not None:
                return v, "type"
        return None, None

    def wall_area(self, w):
        """NetSideArea quantity if recorded, else the area in the property sets (must agree). Model units."""
        for d in ue.get_psets(w, qtos_only=True).values():
            v = d.get("NetSideArea")
            if isinstance(v, (int, float)) and v > 0:
                return v, "qto", next((d.get("GrossSideArea") for d in ue.get_psets(w, qtos_only=True).values()
                                       if isinstance(d.get("GrossSideArea"), (int, float))), None)
        vals = [v for d in ue.get_psets(w, psets_only=True).values() for k, v in d.items()
                if k == "Area" and isinstance(v, (int, float)) and v > 0]
        if vals and max(vals) - min(vals) <= 0.01 * max(vals):
            return vals[0], "pset", None
        return None, None, None


def unit_trap(m):
    return {0.3048: "feet"}.get(round(m.s_len, 4), "mm" if abs(m.s_len - 0.001) < 1e-9 else None)


# ---- new families ------------------------------------------------------------------------------------------
def if7_door_opening_area(m, rng):
    out = []
    for st in m.storeys:
        doors = m.on("IfcDoor", st)
        if not doors or not all(d.OverallWidth and d.OverallHeight for d in doors):
            continue
        area = lambda ds, s: sum(d.OverallWidth * d.OverallHeight for d in ds) * s * s
        key = round(area(doors, m.s_len), 2)
        direct = [d for d in doors if not m.is_part[d.id()]]
        traps = (["curtain-wall doors"] if len(direct) < len(doors) else []) + ([unit_trap(m)] if unit_trap(m) else [])
        if not traps:
            continue
        naive = {"direct containment only": round(area(direct, m.s_len), 2), "no unit conversion": round(area(doors, 1.0), 2)}
        out.append(("IF7_door_opening_area", f"What is the total opening area, in m^2, of all doors on the storey named "
                    f"'{st.Name}'?", "number", key, {"storey": st.Name, "doors": len(doors), "traps": traps, "shortcuts": naive}))
    return out


def if8_external_wall_area(m, rng):
    out = []
    for st in m.storeys:
        walls = m.on("IfcWall", st)
        ext, ext_where, rows = [], set(), []
        for w in walls:
            v, where = m.prop(w, "Pset_WallCommon", "IsExternal")
            if v is True:
                ext.append(w)
                ext_where.add(where)
        if len(ext) < 2 or len(ext) == len(walls):
            continue
        areas = [m.wall_area(w) for w in ext]
        if any(a[0] is None for a in areas):
            continue
        key = round(sum(a[0] for a in areas) * m.s_area, 2)
        all_known = [m.wall_area(w)[0] for w in walls]
        traps = ["internal walls on the storey"]
        if "type" in ext_where:
            traps.append("IsExternal only on the wall type")
        if unit_trap(m) == "feet":
            traps.append("feet")
        if any(a[2] for a in areas):
            traps.append("gross side area also recorded")
        if any(ue.get_container(c, should_get_direct=True) == st for c in m.f.by_type("IfcCurtainWall")):
            traps.append("curtain walls on the storey")
        naive = {"all walls": round(sum(a for a in all_known if a) * m.s_area, 2) if all(all_known) else None,
                 "no unit conversion": round(sum(a[0] for a in areas), 2),
                 "gross side area": round(sum((a[2] or a[0]) for a in areas) * m.s_area, 2)}
        out.append(("IF8_external_wall_area", f"What is the total net side area, in m^2, of the external walls on the "
                    f"storey named '{st.Name}'?", "number", key,
                    {"storey": st.Name, "external_walls": len(ext), "walls": len(walls), "traps": traps, "shortcuts": naive}))
    return out


def if9_space_most_doors(m, rng):
    return _most(m, "IfcDoor", "doors", "IF9_space_most_doors") + _most(m, "IfcWindow", "windows", "IF9_space_most_windows")


def _most(m, cls, noun, family):
    out = []
    for st in m.storeys:
        spaces = m.st_spaces[st.id()]
        uniq = {sp.id(): sum(1 for e in m.sb_unique[sp.id()] if e.is_a(cls)) for sp in spaces}
        recs = {sp.id(): m.sb_records[(sp.id(), cls == "IfcDoor", cls == "IfcWindow")] for sp in spaces}
        if len(spaces) < 3 or not any(uniq.values()):
            continue
        ranked = sorted(spaces, key=lambda sp: -uniq[sp.id()])
        if uniq[ranked[0].id()] == uniq[ranked[1].id()]:
            continue                                          # tie: no single answer
        best = ranked[0]
        by_rec = sorted(spaces, key=lambda sp: -recs[sp.id()])
        rec_tie = recs[by_rec[0].id()] == recs[by_rec[1].id()]
        traps = []
        if by_rec[0] is not best or rec_tie:
            traps.append("duplicate boundary records change the leader")
        if not traps:
            continue
        out.append((family, f"Which space on the storey named '{st.Name}' is bounded by the most {noun}? "
                    f"Answer with its GlobalId.", "text_set", [best.GlobalId],
                    {"storey": st.Name, "spaces": len(spaces), "count_of_best": uniq[best.id()], "traps": traps,
                     "shortcuts": {"count boundary records": None if rec_tie else [by_rec[0].GlobalId]}}))
    return out


def if10_low_daylight(m, rng):
    out = []
    for st in m.storeys:
        spaces = m.st_spaces[st.id()]
        if not 2 <= len(spaces) <= 40:
            continue
        areas = {sp.id(): m.net_area(sp) for sp in spaces}
        if not all(areas.values()):
            continue
        ratio, rec_ratio, has_win = {}, {}, {}
        for sp in spaces:
            wins = [e for e in m.sb_unique[sp.id()] if e.is_a("IfcWindow")]
            if not all(w.OverallWidth and w.OverallHeight for w in wins):
                break
            wa = sum(w.OverallWidth * w.OverallHeight for w in wins) * m.s_len ** 2
            ratio[sp.id()] = wa / areas[sp.id()]           # net_area() already returns m^2
            has_win[sp.id()] = bool(wins)
        else:
            if any(abs(r - DAYLIGHT) < 0.005 for r in ratio.values()):
                continue                                      # too close to the threshold to be a stable key
            if not any(has_win.values()):
                continue                                      # model has no window boundaries on this storey
            key = sorted(sp.GlobalId for sp in spaces if ratio[sp.id()] < DAYLIGHT)
            if not key or len(key) == len(spaces):
                continue
            skip_windowless = sorted(sp.GlobalId for sp in spaces if has_win[sp.id()] and ratio[sp.id()] < DAYLIGHT)
            traps = []
            if skip_windowless != key:
                traps.append("windowless spaces count (ratio 0)")
            if unit_trap(m):
                traps.append(unit_trap(m))
            dup = any(m.sb_records[(sp.id(), False, True)] > sum(1 for e in m.sb_unique[sp.id()] if e.is_a("IfcWindow"))
                      for sp in spaces)
            if dup:
                traps.append("duplicate window boundary records")
            if not traps:
                continue
            out.append(("IF10_low_daylight_spaces", f"Which spaces on the storey named '{st.Name}' have a window-to-floor "
                        f"ratio below {DAYLIGHT:.2f}? Answer with their GlobalIds separated by commas, or 'none'.",
                        "text_set", key, {"storey": st.Name, "spaces": len(spaces), "in_key": len(key), "traps": traps,
                                          "shortcuts": {"skip windowless spaces": skip_windowless}}))
    return out


def if11_narrow_door_list(m, rng):
    out = []
    for st in m.storeys:
        doors = m.on("IfcDoor", st)
        if not doors or not all(d.OverallWidth for d in doors):
            continue
        w = {d.id(): d.OverallWidth * m.s_len for d in doors}
        if any(abs(x - NARROW) < 0.005 for x in w.values()):
            continue
        key = sorted(d.GlobalId for d in doors if w[d.id()] < NARROW)
        if not 1 <= len(key) <= 25:
            continue
        direct = [d for d in doors if not m.is_part[d.id()]]
        traps = []
        if any(m.is_part[d.id()] and w[d.id()] < NARROW for d in doors):
            traps.append("narrow curtain-wall doors")
        raw = sorted(d.GlobalId for d in doors if d.OverallWidth < NARROW)
        if unit_trap(m) and raw != key:
            traps.append(unit_trap(m))
        if len(key) >= 8:
            traps.append("long list (all-or-nothing)")
        if not traps:
            continue
        out.append(("IF11_narrow_door_list", f"Which doors on the storey named '{st.Name}' are narrower than "
                    f"{NARROW:.2f} m? Answer with their GlobalIds separated by commas, or 'none'.", "text_set", key,
                    {"storey": st.Name, "doors": len(doors), "traps": traps,
                     "shortcuts": {"direct containment only": sorted(d.GlobalId for d in direct if w[d.id()] < NARROW),
                                   "no unit conversion": raw}}))
    return out


def _external(m, w):
    return w is not None and w.is_a("IfcWall") and m.prop(w, "Pset_WallCommon", "IsExternal")[0] is True


def if12_doors_in_external_walls(m, rng):
    out = []
    for st in m.storeys:
        doors = m.on("IfcDoor", st)
        if len(doors) < 2:
            continue
        key = sum(1 for d in doors if _external(m, m.host.get(d.id())))
        if key < 1:
            continue
        own = sum(1 for d in doors if m.prop(d, "Pset_DoorCommon", "IsExternal")[0] is True)
        traps = []
        if own != key:
            traps.append("door's own IsExternal disagrees with its wall")
        if any(m.host.get(d.id()) is None for d in doors):
            traps.append("doors that fill no opening")
        if any(m.prop(m.host[d.id()], "Pset_WallCommon", "IsExternal")[1] == "type" for d in doors if d.id() in m.host
               and m.host[d.id()].is_a("IfcWall")):
            traps.append("IsExternal only on the wall type")
        if not traps:
            continue
        out.append(("IF12_doors_in_external_walls", f"How many doors on the storey named '{st.Name}' are in external "
                    f"walls?", "integer", key, {"storey": st.Name, "doors": len(doors), "traps": traps,
                                                "shortcuts": {"door's own IsExternal": own, "all doors": len(doors)}}))
    return out


def if13_window_wall_ratio(m, rng):
    out = []
    for st in m.storeys:
        ext = [w for w in m.on("IfcWall", st) if _external(m, w)]
        if len(ext) < 2:
            continue
        areas = [m.wall_area(w)[0] for w in ext]
        if any(a is None for a in areas):
            continue
        wall_area = sum(areas) * m.s_area
        ext_ids = {w.id() for w in ext}
        wins = [x for x in m.f.by_type("IfcWindow") if m.host.get(x.id()) is not None and m.host[x.id()].id() in ext_ids]
        on_storey = m.on("IfcWindow", st)
        if not wins or not all(x.OverallWidth and x.OverallHeight for x in set(wins) | set(on_storey)):
            continue
        opening = lambda xs, s: sum(x.OverallWidth * x.OverallHeight for x in xs) * s * s
        key = round(100 * opening(wins, m.s_len) / wall_area, 2)
        own = [x for x in on_storey if m.prop(x, "Pset_WindowCommon", "IsExternal")[0] is True]
        naive = {"windows flagged IsExternal": round(100 * opening(own, m.s_len) / wall_area, 2),
                 "all windows on the storey": round(100 * opening(on_storey, m.s_len) / wall_area, 2),
                 "no unit conversion": round(100 * opening(wins, 1.0) / sum(areas), 2)}
        tol = lambda v: abs(v - key) > max(0.05, 0.005 * key)
        traps = [n for n, v in naive.items() if tol(v)]          # kept even with no trap: the steps themselves stack
        out.append(("IF13_window_wall_ratio", f"What is the window-to-wall ratio, in percent, of the storey named "
                    f"'{st.Name}'?", "number", key, {"storey": st.Name, "external_walls": len(ext), "windows": len(wins),
                                                     "traps": traps, "shortcuts": naive}))
    return out


def recorded_area(sp):
    """True if the model records any floor area for the space (quantity or property)."""
    for d in ue.get_psets(sp).values():
        for k, v in d.items():
            if k in ("NetFloorArea", "GrossFloorArea", "Area", "GSA BIM Area") and isinstance(v, (int, float)) and v > 0:
                return True
    return False


def footprint(sp):
    """Footprint area (m^2) from geometry, or None if the downward and upward faces disagree by more than 0.5%
    (the projection would then depend on the method)."""
    import numpy as np
    import ifcopenshell.geom
    st = ifcopenshell.geom.settings()
    st.set("use-world-coords", True)
    try:
        sh = ifcopenshell.geom.create_shape(st, sp)
    except Exception:
        return None
    v = np.array(sh.geometry.verts).reshape(-1, 3)
    f = np.array(sh.geometry.faces).reshape(-1, 3)
    if not len(f):
        return None
    n = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    a = np.linalg.norm(n, axis=1) / 2
    nz = n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
    bot, top = a[nz < -0.99].sum(), a[nz > 0.99].sum()
    return float(bot) if bot > 0.5 and abs(bot - top) <= 0.005 * bot else None


def if14_geometric_space_area(m, rng):
    out = []
    for sp in m.f.by_type("IfcSpace"):
        if recorded_area(sp):
            continue
        a = footprint(sp)
        if a is None:
            continue
        out.append(("IF14_geometric_space_area", f"What is the net floor area, in m^2, of the space '{v1.label(sp)}' "
                    f"with GlobalId {sp.GlobalId}?", "number", round(a, 2),
                    {"space": sp.GlobalId, "traps": ["no recorded area: compute from geometry"], "shortcuts": {}}))
    return out


def if15_geometric_storey_area(m, rng):
    out = []
    for st in m.storeys:
        spaces = m.st_spaces[st.id()]
        if len(spaces) < 2 or any(recorded_area(sp) for sp in spaces):
            continue
        areas = [footprint(sp) for sp in spaces]
        if any(a is None for a in areas):
            continue
        out.append(("IF15_geometric_storey_area", f"What is the total net floor area, in m^2, of all spaces on the "
                    f"storey named '{st.Name}'?", "number", round(sum(areas), 2),
                    {"storey": st.Name, "spaces": len(spaces), "traps": ["no recorded areas: compute from geometry"],
                     "shortcuts": {}}))
    return out


FIELD_TEXT = {
    "doors": ("integer", "number of doors on the storey"),
    "external_doors": ("integer", "number of doors on the storey that are in external walls"),
    "door_area": ("number", "total opening area of all doors on the storey, m^2"),
    "wwr": ("number", "the storey's window-to-wall ratio, percent"),
    "floor_area": ("number", "total net floor area of the spaces on the storey, m^2"),
}


def if16_storey_summary(m, rng):
    """A storey summary sheet: several fields, each with its own trap; graded all-or-nothing."""
    out = []
    has_ext = any(m.prop(w, "Pset_WallCommon", "IsExternal")[0] is not None for w in m.f.by_type("IfcWall"))
    for st in m.storeys:
        doors = m.on("IfcDoor", st)
        if not doors or not all(d.OverallWidth and d.OverallHeight for d in doors):
            continue
        rec, traps = {}, []
        rec["doors"] = len(doors)
        if any(m.is_part[d.id()] for d in doors):
            traps.append("doors: curtain-wall doors")
        if has_ext:
            ext = sum(1 for d in doors if _external(m, m.host.get(d.id())))
            rec["external_doors"] = ext
            if ext != sum(1 for d in doors if m.prop(d, "Pset_DoorCommon", "IsExternal")[0] is True):
                traps.append("external_doors: door's own IsExternal disagrees with its wall")
        rec["door_area"] = round(sum(d.OverallWidth * d.OverallHeight for d in doors) * m.s_len ** 2, 2)
        if unit_trap(m):
            traps.append(f"units: {unit_trap(m)}")
        wwr = [t for t in if13_window_wall_ratio(m, rng) if t[4]["storey"] == st.Name]
        if wwr:
            rec["wwr"] = wwr[0][3]
            traps += [f"wwr: {x}" for x in wwr[0][4]["traps"]]
        spaces = m.st_spaces[st.id()]
        if spaces:
            areas = []
            for sp in spaces:
                a = m.net_area(sp)
                if a is None and not recorded_area(sp):
                    a = footprint(sp)
                    if a is not None and "floor_area: from geometry" not in traps:
                        traps.append("floor_area: from geometry")
                areas.append(a)
            if all(a is not None for a in areas):
                rec["floor_area"] = round(sum(areas), 2)
        if len(rec) < 4:
            continue
        fields = "; ".join(f"{k}=<{FIELD_TEXT[k][1].split(',')[-1].strip() if ',' in FIELD_TEXT[k][1] else 'integer'}>"
                           for k in rec)
        desc = "; ".join(f"{k} ({FIELD_TEXT[k][1]})" for k in rec)
        q = (f"Prepare a summary of the storey named '{st.Name}' with these fields: {desc}. "
             f"Answer exactly in the form {fields}")
        out.append(("IF16_storey_summary", q, "record", {k: [FIELD_TEXT[k][0], v] for k, v in rec.items()},
                    {"storey": st.Name, "fields": list(rec), "traps": traps, "shortcuts": {}}))
    return out


BUILDING_FIELDS = {
    "doors": ("integer", "number of doors on all storeys"),
    "external_doors": ("integer", "number of doors on all storeys that are in external walls"),
    "door_area": ("number", "total opening area of all doors on all storeys, m^2"),
    "windows": ("integer", "number of windows on all storeys"),
    "wwr": ("number", "window-to-wall ratio of all external walls on all storeys, percent"),
    "floor_area": ("number", "total net floor area of all spaces that belong to a storey, m^2"),
}


def if17_building_summary(m, rng):
    """One task per building: the whole building's summary sheet. It inherits every trap the building holds."""
    # A file can hold several buildings (city_house_munich models its two neighbours): then the task names the
    # building with the most doors, and only that building's storeys count.
    buildings = m.f.by_type("IfcBuilding")
    target = None
    storeys = m.f.by_type("IfcBuildingStorey")
    if len(buildings) > 1:
        under = {b.id(): [s for s in storeys if ue.get_aggregate(s) is not None and ue.get_aggregate(s).id() == b.id()]
                 for b in buildings}
        n_doors = {b.id(): sum(1 for d in m.f.by_type("IfcDoor") if d.id() in m.storey_of
                               and m.storey_of[d.id()].id() in {s.id() for s in under[b.id()]}) for b in buildings}
        target = max(buildings, key=lambda b: n_doors[b.id()])
        storeys = under[target.id()]
    scope = {s.id() for s in storeys}
    on_scope = lambda e: e.id() in m.storey_of and m.storey_of[e.id()].id() in scope
    doors = [d for d in m.f.by_type("IfcDoor") if on_scope(d)]
    if not doors or not all(d.OverallWidth and d.OverallHeight for d in doors):
        return []
    rec, traps, short = {}, [], {}
    rec["doors"] = len(doors)
    if any(m.is_part[d.id()] for d in doors):
        traps.append("doors: curtain-wall doors")
        short["doors"] = sum(1 for d in doors if not m.is_part[d.id()])
    if any(m.prop(w, "Pset_WallCommon", "IsExternal")[0] is not None for w in m.f.by_type("IfcWall")):
        rec["external_doors"] = sum(1 for d in doors if _external(m, m.host.get(d.id())))
        own = sum(1 for d in doors if m.prop(d, "Pset_DoorCommon", "IsExternal")[0] is True)
        if own != rec["external_doors"]:
            traps.append("external_doors: door's own IsExternal disagrees with its wall")
            short["external_doors"] = own
    rec["door_area"] = round(sum(d.OverallWidth * d.OverallHeight for d in doors) * m.s_len ** 2, 2)
    if unit_trap(m):
        traps.append(f"units: {unit_trap(m)}")
    wins = [x for x in m.f.by_type("IfcWindow") if on_scope(x)]
    rec["windows"] = len(wins)
    ext = [w for w in m.f.by_type("IfcWall") if on_scope(w) and _external(m, w)]
    areas = [m.wall_area(w)[0] for w in ext]
    if len(ext) >= 2 and all(a is not None for a in areas):
        ext_ids = {w.id() for w in ext}
        hosted = [x for x in m.f.by_type("IfcWindow") if m.host.get(x.id()) is not None and m.host[x.id()].id() in ext_ids]
        if hosted and all(x.OverallWidth and x.OverallHeight for x in hosted):
            wall_area = sum(areas) * m.s_area
            rec["wwr"] = round(100 * sum(x.OverallWidth * x.OverallHeight for x in hosted) * m.s_len ** 2 / wall_area, 2)
            flagged = [x for x in wins if m.prop(x, "Pset_WindowCommon", "IsExternal")[0] is True]
            alt = round(100 * sum(x.OverallWidth * x.OverallHeight for x in flagged) * m.s_len ** 2 / wall_area, 2)
            if abs(alt - rec["wwr"]) > max(0.05, 0.005 * rec["wwr"]):
                traps.append("wwr: windows flagged IsExternal disagree with their walls")
                short["wwr"] = alt
    all_spaces = [sp for st in storeys for sp in m.st_spaces[st.id()]]
    if all_spaces:
        vals = []
        for sp in all_spaces:
            a = m.net_area(sp)
            if a is None and not recorded_area(sp):
                a = footprint(sp)
                if a is not None and "floor_area: from geometry" not in traps:
                    traps.append("floor_area: from geometry")
            vals.append(a)
        if all_spaces and all(v is not None for v in vals):
            rec["floor_area"] = round(sum(vals), 2)
            if target is None and len(all_spaces) < len(m.f.by_type("IfcSpace")):
                traps.append("floor_area: spaces that belong to no storey")
    if len(rec) < 5:
        return []
    text = {k: v[1] for k, v in BUILDING_FIELDS.items()}
    if target is not None:
        text = {k: v.replace("all storeys", "all of its storeys").replace("belong to a storey", "belong to one of its "
                                                                         "storeys") for k, v in text.items()}
        traps.append("several buildings in the file")
    desc = "; ".join(f"{k} ({text[k]})" for k in rec)
    form = "; ".join(f"{k}=<{'integer' if BUILDING_FIELDS[k][0] == 'integer' else 'number'}>" for k in rec)
    what = "the whole building" if target is None else (f"the building named '{target.Name}' (the file also holds "
                                                        f"other buildings; count only this one)")
    q = f"Prepare a summary of {what} with these fields: {desc}. Answer exactly in the form {form}"
    meta = {"fields": list(rec), "traps": traps, "shortcuts": short}
    if target is not None:
        meta["building"] = target.Name
    return [("IF17_building_summary", q, "record", {k: [BUILDING_FIELDS[k][0], v] for k, v in rec.items()}, meta)]


FACADE_FIELDS = {
    "external_walls": ("integer", "number of external walls on the storey"),
    "external_wall_area": ("number", "total net side area of the external walls on the storey, m^2"),
    "windows_in_external_walls": ("integer", "number of windows in the storey's external walls"),
    "window_area": ("number", "total opening area of the windows in the storey's external walls, m^2"),
    "wwr": ("number", "the storey's window-to-wall ratio, percent"),
    "doors_in_external_walls": ("integer", "number of doors in the storey's external walls"),
}


def if18_facade_sheet(m, rng):
    """A storey's facade sheet: every field hangs on the storey's external walls, so walls that span storeys (windows
    and doors of other storeys in this storey's walls) and the element-vs-wall IsExternal flags hit several fields."""
    out = []
    for st in m.storeys:
        ext = [w for w in m.on("IfcWall", st) if _external(m, w)]
        if len(ext) < 2:
            continue
        areas = [m.wall_area(w) for w in ext]
        if any(a[0] is None for a in areas):
            continue
        ids = {w.id() for w in ext}
        wins = [x for x in m.f.by_type("IfcWindow") if m.host.get(x.id()) is not None and m.host[x.id()].id() in ids]
        drs = [x for x in m.f.by_type("IfcDoor") if m.host.get(x.id()) is not None and m.host[x.id()].id() in ids]
        if not wins or not all(x.OverallWidth and x.OverallHeight for x in wins):
            continue
        wall_area = sum(a[0] for a in areas) * m.s_area
        win_area = sum(x.OverallWidth * x.OverallHeight for x in wins) * m.s_len ** 2
        rec = {"external_walls": len(ext), "external_wall_area": round(wall_area, 2),
               "windows_in_external_walls": len(wins), "window_area": round(win_area, 2),
               "wwr": round(100 * win_area / wall_area, 2), "doors_in_external_walls": len(drs)}
        traps = []
        other = [x for x in wins + drs if x.id() in m.storey_of and m.storey_of[x.id()].id() != st.id()]
        if other:
            traps.append(f"walls spanning storeys: {len(other)} windows/doors of other storeys in these walls")
        flagged = [x for x in m.on("IfcWindow", st) if m.prop(x, "Pset_WindowCommon", "IsExternal")[0] is True]
        if {x.id() for x in flagged} != {x.id() for x in wins}:
            traps.append("windows' own IsExternal disagrees with their walls")
        if any(m.prop(w, "Pset_WallCommon", "IsExternal")[1] == "type" for w in ext):
            traps.append("IsExternal only on the wall type")
        if any(a[2] for a in areas):
            traps.append("gross side area also recorded")
        if unit_trap(m):
            traps.append(f"units: {unit_trap(m)}")
        if not traps:
            continue
        desc = "; ".join(f"{k} ({FACADE_FIELDS[k][1]})" for k in rec)
        form = "; ".join(f"{k}=<{'integer' if FACADE_FIELDS[k][0] == 'integer' else 'number'}>" for k in rec)
        q = (f"Prepare the facade sheet of the storey named '{st.Name}' with these fields: {desc}. "
             f"Answer exactly in the form {form}")
        out.append(("IF18_facade_sheet", q, "record", {k: [FACADE_FIELDS[k][0], v] for k, v in rec.items()},
                    {"storey": st.Name, "fields": list(rec), "traps": traps, "shortcuts": {}}))
    return out


NEW = [if7_door_opening_area, if8_external_wall_area, if9_space_most_doors, if10_low_daylight, if11_narrow_door_list,
       if12_doors_in_external_walls, if13_window_wall_ratio, if14_geometric_space_area, if15_geometric_storey_area,
       if16_storey_summary, if17_building_summary, if18_facade_sheet]


def build(path):
    m = Model(path)
    rng = random.Random(m.project)
    # IF1-IF6: v1 generators, minus storeys whose name is not unique and IF2 storeys with a door within 5 mm of 0.90 m
    unique = {s.Name for s in m.storeys}
    old = []
    for t in v1.tasks_for(path, rng):
        st = t["meta"].get("storey")
        if st is not None and st not in unique:
            continue
        if t["family"] == "IF2_narrow_doors":
            s = next(x for x in m.storeys if x.Name == st)
            if any(abs(d.OverallWidth * m.s_len - NARROW) < 0.005 for d in m.on("IfcDoor", s)):
                continue
        t["meta"]["traps"] = []
        old.append(t)
    new = []
    for fn in NEW:
        cands = fn(m, rng)
        rng.shuffle(cands)
        for fam, q, at, key, meta in cands[:PER_NEW]:
            new.append({"family": fam, "project": m.project, "question": q, "answer_type": at, "key": key, "meta": meta})
    tasks = old + new
    for i, t in enumerate(tasks):
        t["id"] = f"{t['family'].split('_')[0]}-{m.project}-{i}"
        t["split"] = split_of(m.project)
    return m.project, tasks


def main():
    data_dir, out_dir = sys.argv[1], sys.argv[2]
    paths = sorted(glob.glob(f"{data_dir}/*/arc.ifc"))
    import multiprocessing
    with multiprocessing.get_context("spawn").Pool(4) as pool:   # fork + the geometry kernel deadlocks
        results = pool.map(build, paths, chunksize=1)
    by_split = collections.defaultdict(list)
    stats = collections.defaultdict(collections.Counter)
    for project, ts in results:
        for t in ts:
            by_split[t["split"]].append(t)
            stats[t["split"]][t["family"][:4].rstrip("_")] += 1
        print(f"{project:32s} {split_of(project):5s} {len(ts):3d} tasks "
              f"{dict(collections.Counter(t['family'].split('_')[0] for t in ts))}", flush=True)
    os.makedirs(out_dir, exist_ok=True)
    for s, ts in by_split.items():
        with open(os.path.join(out_dir, f"{s}.jsonl"), "w") as fh:
            for t in ts:
                fh.write(json.dumps(t) + "\n")
    json.dump({s: dict(c) for s, c in stats.items()}, open(os.path.join(out_dir, "stats.json"), "w"), indent=1)
    for s in ("train", "dev", "test"):
        print(s, sum(stats[s].values()), dict(sorted(stats[s].items())))


if __name__ == "__main__":
    main()
