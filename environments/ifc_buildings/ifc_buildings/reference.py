"""Independent reference solver for the IFC families IF1-IF11. Answers are recomputed from the conventions text in
prompts.py alone, walking raw IFC relationships (IfcRelAggregates, IfcRelNests, IfcRelContainedInSpatialStructure,
IfcRelSpaceBoundary, IfcRelDefinesByProperties, IfcRelDefinesByType) instead of ifcopenshell.util.element.

single task (inside ifc-buildings-agent):  python3 reference.py <model.ifc> <task.json>   -> prints only the answer
batch:  python3 reference.py --batch <data_dir> <tasks.jsonl> [more.jsonl ...]  -> agreement per family + disagreements
"""
import collections
import json
import sys

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.unit as uu

NARROW = 0.90      # m
LOW_RATIO = 0.10


def _wrapped(v):
    return v.wrappedValue if v is not None and hasattr(v, "wrappedValue") else v


class Model:
    def __init__(self, f):
        self.f = f
        self.warnings = []
        self.s_len = uu.calculate_unit_scale(f)
        self.s_area = self._area_scale()
        # --- spatial decomposition
        self.children = collections.defaultdict(list)     # IfcRelAggregates: parent id -> children
        self.parent = {}                                   # child id -> parent (aggregates and nests; "part of")
        for rel in f.by_type("IfcRelAggregates"):
            for c in rel.RelatedObjects:
                self.children[rel.RelatingObject.id()].append(c)
                self.parent[c.id()] = rel.RelatingObject
        for rel in f.by_type("IfcRelNests"):
            for c in rel.RelatedObjects:
                self.parent.setdefault(c.id(), rel.RelatingObject)
        self.contained = collections.defaultdict(list)    # structure id -> elements
        self.container = {}                                # element id -> structure
        for rel in f.by_type("IfcRelContainedInSpatialStructure"):
            for e in rel.RelatedElements:
                self.contained[rel.RelatingStructure.id()].append(e)
                self.container[e.id()] = rel.RelatingStructure
        # --- space boundaries
        self.sp_elems = collections.defaultdict(set)      # space id -> element ids
        self.el_spaces = collections.defaultdict(set)     # element id -> space ids
        for rb in f.by_type("IfcRelSpaceBoundary"):
            sp, el = rb.RelatingSpace, rb.RelatedBuildingElement
            if sp is not None and el is not None and sp.is_a("IfcSpace"):
                self.sp_elems[sp.id()].add(el.id())
                self.el_spaces[el.id()].add(sp.id())
        # --- property / quantity definitions
        self.defs = collections.defaultdict(list)         # object id -> property definitions
        for rel in f.by_type("IfcRelDefinesByProperties"):
            for o in rel.RelatedObjects:
                self.defs[o.id()].append(rel.RelatingPropertyDefinition)
        self.type_of = {}
        for rel in f.by_type("IfcRelDefinesByType"):
            for o in rel.RelatedObjects:
                self.type_of[o.id()] = rel.RelatingType
        # --- openings: element -> opening it fills -> wall it voids
        self.fills = collections.defaultdict(list)        # element id -> opening ids
        for rel in f.by_type("IfcRelFillsElement"):
            self.fills[rel.RelatedBuildingElement.id()].append(rel.RelatingOpeningElement.id())
        self.voided_by = collections.defaultdict(list)    # opening id -> building elements it voids
        for rel in f.by_type("IfcRelVoidsElement"):
            self.voided_by[rel.RelatedOpeningElement.id()].append(rel.RelatingBuildingElement)

    def _area_scale(self):
        f = self.f
        for ua in f.by_type("IfcUnitAssignment"):
            for u in ua.Units:
                if getattr(u, "UnitType", None) == "AREAUNIT":
                    return uu.calculate_unit_scale(f, "AREAUNIT")
        return self.s_len ** 2          # no explicit area unit: derived from the length unit

    # ---- storey membership
    def storeys(self, name):
        return [s for s in self.f.by_type("IfcBuildingStorey") if s.Name == name]

    def spaces_of(self, storey):
        """Spaces aggregated under the storey, directly or through another space."""
        out, todo = [], [storey]
        while todo:
            node = todo.pop()
            for c in self.children.get(node.id(), []):
                if c.is_a("IfcSpace"):
                    out.append(c)
                    todo.append(c)
        return out

    def on_storey(self, cls, storey_name):
        """Elements of class cls on the storey: contained in the storey or in one of its spaces, or part of
        (aggregated into / nested in) an element that is."""
        return self.on_storeys(cls, self.storeys(storey_name))

    def on_storeys(self, cls, storeys):
        holders = set()
        for st in storeys:
            holders.add(st.id())
            holders |= {sp.id() for sp in self.spaces_of(st)}
        out = []
        for e in self.f.by_type(cls):
            node, seen = e, set()
            while node is not None and node.id() not in seen:
                seen.add(node.id())
                c = self.container.get(node.id())
                if c is not None and c.id() in holders:
                    out.append(e)
                    break
                p = self.parent.get(node.id())
                node = p if p is not None and p.is_a("IfcElement") else None
        return out

    # ---- properties and quantities
    def own_defs(self, e):
        return self.defs.get(e.id(), [])

    def type_defs(self, e):
        t = self.type_of.get(e.id())
        if t is None:
            return []
        out = list(getattr(t, "HasPropertySets", None) or [])
        out += self.defs.get(t.id(), [])
        return out

    @staticmethod
    def prop(defs, pset, name):
        for pd in defs:
            if pd.is_a("IfcPropertySet") and pd.Name == pset:
                for p in pd.HasProperties:
                    if p.Name == name and p.is_a("IfcPropertySingleValue") and p.NominalValue is not None:
                        return _wrapped(p.NominalValue)
        return None

    def prop_value(self, e, pset, name):
        """Value on the element itself; else on its type."""
        v = self.prop(self.own_defs(e), pset, name)
        return v if v is not None else self.prop(self.type_defs(e), pset, name)

    @staticmethod
    def quantity(defs, name):
        for pd in defs:
            if pd.is_a("IfcElementQuantity"):
                for q in pd.Quantities:
                    if q.Name == name and q.is_a("IfcQuantityArea") and q.AreaValue is not None:
                        return q.AreaValue
        return None

    def recorded_area(self, e):
        """Fallback area from the property sets: Revit 'Area' property, else the GSA 'GSA BIM Area' quantity."""
        defs = self.own_defs(e)
        for pd in defs:
            if pd.is_a("IfcPropertySet"):
                for p in pd.HasProperties:
                    if p.Name == "Area" and p.is_a("IfcPropertySingleValue") and p.NominalValue is not None:
                        v = _wrapped(p.NominalValue)
                        if isinstance(v, (int, float)):
                            return v
        for pd in defs:
            if pd.is_a("IfcElementQuantity"):
                for q in pd.Quantities:
                    if q.Name in ("GSA BIM Area", "Area") and q.is_a("IfcQuantityArea") and q.AreaValue is not None:
                        return q.AreaValue
        return None

    def space_area(self, sp):
        q = self.quantity(self.own_defs(sp), "NetFloorArea")
        if q is None:
            q = self.quantity(self.type_defs(sp), "NetFloorArea")
        if q is None:
            q = self.recorded_area(sp)
        if q is None:
            return self.footprint_area(sp)
        return q * self.s_area

    def footprint_area(self, sp):
        """Area (m^2) of the space's geometry projected onto the horizontal plane. The mesh is built in world
        coordinates (metres). Projected area of a closed mesh = sum over the triangles whose outward normal points
        downward of their XY-projected area (the floor side; vertical faces project to zero). The upward-facing sum
        is computed as a cross-check; a mismatch is recorded in self.warnings."""
        import numpy as np
        st = ifcopenshell.geom.settings()
        st.set(st.USE_WORLD_COORDS, True)
        try:
            shape = ifcopenshell.geom.create_shape(st, sp)
        except Exception:                             # noqa: BLE001
            return None
        v = np.array(shape.geometry.verts, dtype=float).reshape(-1, 3)
        t = np.array(shape.geometry.faces, dtype=int).reshape(-1, 3)
        a, b, c = v[t[:, 0]], v[t[:, 1]], v[t[:, 2]]
        cz = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])   # 2*signed XY area
        down, up = 0.5 * -cz[cz < 0].sum(), 0.5 * cz[cz > 0].sum()
        if abs(down - up) > 0.01 * max(down, up, 1e-9):
            self.warnings.append((sp.GlobalId, round(down, 3), round(up, 3)))
        return down

    def wall_area(self, w):
        q = self.quantity(self.own_defs(w), "NetSideArea")
        if q is None:
            q = self.quantity(self.type_defs(w), "NetSideArea")
        if q is None:
            q = self.recorded_area(w)
        return None if q is None else q * self.s_area

    def is_external(self, w):
        v = self.prop_value(w, "Pset_WallCommon", "IsExternal")
        return v is True or (isinstance(v, str) and v.upper() == "TRUE")

    # ---- dimensions
    def width(self, e):
        return None if e.OverallWidth is None else e.OverallWidth * self.s_len

    def opening_area(self, e):
        if e.OverallWidth is None or e.OverallHeight is None:
            return 0.0
        return e.OverallWidth * e.OverallHeight * self.s_len ** 2

    def narrow_doors(self, storey):
        return [d for d in self.on_storey("IfcDoor", storey) if self.width(d) is not None and self.width(d) < NARROW - 1e-9]

    def host_walls(self, e):
        """Walls (IfcWall only) whose opening the element fills."""
        return [w for o in self.fills.get(e.id(), ()) for w in self.voided_by.get(o, ()) if w.is_a("IfcWall")]

    def external_walls_on(self, storey):
        return [w for w in self.on_storey("IfcWall", storey) if self.is_external(w)]

    def bounding(self, sp, cls):
        return [self.f.by_id(i) for i in self.sp_elems.get(sp.id(), ()) if self.f.by_id(i).is_a(cls)]


def solve(f, family, meta, _m=None):
    m = _m or Model(f)
    if family == "IF1_doors_on_storey":
        return len(m.on_storey("IfcDoor", meta["storey"]))
    if family == "IF2_narrow_doors":
        return len(m.narrow_doors(meta["storey"]))
    if family == "IF3_space_area":
        return round(m.space_area(f.by_guid(meta["space"])), 2)
    if family == "IF4_door_spaces":
        door = f.by_guid(meta["door"])
        return sorted(f.by_id(i).GlobalId for i in m.el_spaces.get(door.id(), ()))
    if family == "IF5_storey_area":
        spaces = {}
        for st in m.storeys(meta["storey"]):
            for sp in m.spaces_of(st):
                spaces[sp.id()] = sp
        return round(sum(m.space_area(sp) or 0.0 for sp in spaces.values()), 2)
    if family == "IF6_space_windows":
        return len(m.bounding(f.by_guid(meta["space"]), "IfcWindow"))
    if family == "IF7_door_opening_area":
        return round(sum(m.opening_area(d) for d in m.on_storey("IfcDoor", meta["storey"])), 2)
    if family == "IF8_external_wall_area":
        return round(sum(m.wall_area(w) or 0.0 for w in m.on_storey("IfcWall", meta["storey"]) if m.is_external(w)), 2)
    if family in ("IF9_space_most_doors", "IF9_space_most_windows"):
        cls = "IfcDoor" if family.endswith("doors") else "IfcWindow"
        spaces = {}
        for st in m.storeys(meta["storey"]):
            for sp in m.spaces_of(st):
                spaces[sp.id()] = sp
        counts = {sp.GlobalId: len(m.bounding(sp, cls)) for sp in spaces.values()}
        best = max(counts.values())
        return sorted(g for g, c in counts.items() if c == best)
    if family == "IF10_low_daylight_spaces":
        out = {}
        for st in m.storeys(meta["storey"]):
            for sp in m.spaces_of(st):
                area = m.space_area(sp)
                if not area:
                    continue
                win = sum(m.opening_area(w) for w in m.bounding(sp, "IfcWindow"))
                if win / area < LOW_RATIO:
                    out[sp.GlobalId] = 1
        return sorted(out)
    if family == "IF11_narrow_door_list":
        return sorted(d.GlobalId for d in m.narrow_doors(meta["storey"]))
    if family == "IF12_doors_in_external_walls":
        return sum(1 for d in m.on_storey("IfcDoor", meta["storey"]) if any(m.is_external(w) for w in m.host_walls(d)))
    if family == "IF13_window_wall_ratio":
        walls = {w.id(): w for w in m.external_walls_on(meta["storey"])}
        wins = [w for w in f.by_type("IfcWindow") if any(h.id() in walls for h in m.host_walls(w))]
        total = sum(m.wall_area(w) or 0.0 for w in walls.values())
        return round(100 * sum(m.opening_area(w) for w in wins) / total, 2) if total else 0.0
    if family == "IF17_building_summary":
        sts = f.by_type("IfcBuildingStorey")
        if meta.get("building"):
            def in_building(st):
                node = m.parent.get(st.id())
                while node is not None:
                    if node.is_a("IfcBuilding"):
                        return node.Name == meta["building"]
                    node = m.parent.get(node.id())
                return False
            sts = [st for st in sts if in_building(st)]
        doors = m.on_storeys("IfcDoor", sts)
        windows = m.on_storeys("IfcWindow", sts)
        walls = {w.id(): w for w in m.on_storeys("IfcWall", sts) if m.is_external(w)}
        spaces = {sp.id(): sp for st in sts for sp in m.spaces_of(st)}

        def wwr():
            wins = [w for w in f.by_type("IfcWindow") if any(h.id() in walls for h in m.host_walls(w))]
            total = sum(m.wall_area(w) or 0.0 for w in walls.values())
            return round(100 * sum(m.opening_area(w) for w in wins) / total, 2) if total else 0.0
        calc = {
            "doors": ("integer", lambda: len(doors)),
            "external_doors": ("integer", lambda: sum(1 for d in doors if any(m.is_external(w) for w in m.host_walls(d)))),
            "door_area": ("number", lambda: round(sum(m.opening_area(d) for d in doors), 2)),
            "windows": ("integer", lambda: len(windows)),
            "wwr": ("number", wwr),
            "floor_area": ("number", lambda: round(sum(m.space_area(sp) or 0.0 for sp in spaces.values()), 2)),
        }
        return {n: (calc[n][0], calc[n][1]()) for n in meta["fields"]}
    if family == "IF18_facade_sheet":
        walls = {w.id(): w for w in m.external_walls_on(meta["storey"])}
        inside = lambda e: any(h.id() in walls for h in m.host_walls(e))      # noqa: E731
        wins = [w for w in f.by_type("IfcWindow") if inside(w)]
        doors = [d for d in f.by_type("IfcDoor") if inside(d)]
        area = sum(m.wall_area(w) or 0.0 for w in walls.values())
        wa = sum(m.opening_area(w) for w in wins)
        calc = {
            "external_walls": ("integer", lambda: len(walls)),
            "external_wall_area": ("number", lambda: round(area, 2)),
            "windows_in_external_walls": ("integer", lambda: len(wins)),
            "window_area": ("number", lambda: round(wa, 2)),
            "wwr": ("number", lambda: round(100 * wa / area, 2) if area else 0.0),
            "doors_in_external_walls": ("integer", lambda: len(doors)),
        }
        return {n: (calc[n][0], calc[n][1]()) for n in meta["fields"]}
    if family == "IF14_geometric_space_area":
        return round(m.space_area(f.by_guid(meta["space"])), 2)
    if family == "IF15_geometric_storey_area":
        return solve(f, "IF5_storey_area", meta, m)
    if family == "IF16_storey_summary":
        st = meta["storey"]
        calc = {
            "doors": ("integer", lambda: solve(f, "IF1_doors_on_storey", meta, m)),
            "external_doors": ("integer", lambda: solve(f, "IF12_doors_in_external_walls", meta, m)),
            "door_area": ("number", lambda: solve(f, "IF7_door_opening_area", meta, m)),
            "wwr": ("number", lambda: solve(f, "IF13_window_wall_ratio", meta, m)),
            "floor_area": ("number", lambda: solve(f, "IF5_storey_area", meta, m)),
        }
        return {n: (calc[n][0], calc[n][1]()) for n in meta["fields"]}
    raise ValueError(family)


def fmt(answer_type, v):
    if answer_type == "record":
        return "; ".join(f"{n}={fmt(t, x)}" for n, (t, x) in v.items())
    if answer_type == "number":
        return f"{float(v):.2f}"
    if answer_type == "integer":
        return str(int(v))
    return ", ".join(sorted(v)) if v else "none"


def agrees(answer_type, v, key):
    if answer_type == "record":
        return all(n in v and agrees(t, v[n][1], x) for n, (t, x) in key.items())
    if answer_type == "number":
        return abs(v - float(key)) <= max(0.05, 0.005 * abs(float(key)))
    if answer_type == "integer":
        return v == int(key)
    return set(v) == {str(k) for k in key}


def _work(args):
    path, tasks = args
    f = ifcopenshell.open(path)
    m = Model(f)
    out = []
    for t in tasks:
        try:
            v = solve(f, t["family"], t["meta"], m)
            out.append((t["id"], t["family"], v, agrees(t["answer_type"], v, t["key"]), t["key"], None))
        except Exception as e:                       # noqa: BLE001
            out.append((t["id"], t["family"], None, False, t["key"], repr(e)))
    for w in m.warnings:
        out.append((f"warn-{w[0]}", "warning", w, True, None, None))
    return out


def batch(data_dir, files):
    import multiprocessing
    by_proj = collections.defaultdict(list)
    for fn in files:
        for line in open(fn):
            if line.strip():
                t = json.loads(line)
                by_proj[t["project"]].append(t)
    jobs = sorted(((f"{data_dir}/{p}/arc.ifc", ts) for p, ts in by_proj.items()), key=lambda j: -len(j[1]))
    ok, tot, bad = collections.Counter(), collections.Counter(), []
    with multiprocessing.get_context("spawn").Pool(4) as pool:
        for res in pool.imap_unordered(_work, jobs):
            for tid, fam, v, good, key, err in res:
                if fam == "warning":
                    print("footprint down/up mismatch (space, down, up):", v)
                    continue
                tot[fam] += 1
                ok[fam] += good
                if not good:
                    bad.append((tid, err or v, key))
    for fam in sorted(tot):
        print(f"{fam}: {ok[fam]}/{tot[fam]} agree")
    print(f"TOTAL: {sum(ok.values())}/{sum(tot.values())}")
    print("disagreements:")
    for b in sorted(bad):
        print(" ", b)


def main():
    if sys.argv[1] == "--batch":
        batch(sys.argv[2], sys.argv[3:])
        return
    task = json.load(open(sys.argv[2]))
    f = ifcopenshell.open(sys.argv[1])
    print(fmt(task["answer_type"], solve(f, task["family"], task["meta"])))


if __name__ == "__main__":
    main()
