"""Survey the traps each IFC model holds: places where a shortcut query and the stated definition disagree.

Run inside the ifc-buildings-agent image:  python3 survey_traps.py <data_dir> <out.json>
Per model: units, storeys, how doors/windows reach their storey (directly, via a space, as part of another element),
where space areas live, space boundaries, and whether common properties sit on the element or only on its type.
"""
import collections, glob, json, sys
from multiprocessing import Pool

import ifcopenshell
import ifcopenshell.util.element as ue
import ifcopenshell.util.unit as uu


def route(el):
    """How an element reaches a storey: 'storey', 'space', 'part' (part of a contained element) or None."""
    node, via_part = el, False
    for _ in range(6):
        c = ue.get_container(node, should_get_direct=True)
        if c is not None:
            while c is not None and c.is_a("IfcSpace"):
                return ("space" if not via_part else "part") if ue.get_aggregate(c) is not None else None
            if c is not None and c.is_a("IfcBuildingStorey"):
                return "part" if via_part else "storey"
            return None
        parent = ue.get_aggregate(node)
        if parent is None or not parent.is_a("IfcElement"):
            return None
        node, via_part = parent, True
    return None


def prop_where(el, pset, prop):
    """'occ' if the occurrence carries the property, 'type' if only its type does, None if neither."""
    occ = ue.get_psets(el, psets_only=True, should_inherit=False).get(pset, {})
    if occ.get(prop) not in (None, ""):
        return "occ"
    t = ue.get_type(el)
    if t is not None and ue.get_psets(t, psets_only=True).get(pset, {}).get(prop) not in (None, ""):
        return "type"
    return None


def survey(path):
    f = ifcopenshell.open(path)
    name = path.split("/")[-2]
    app = f.by_type("IfcApplication")
    out = {"project": name, "schema": f.schema, "app": app[0].ApplicationFullName if app else None,
           "len_scale": uu.calculate_unit_scale(f), "area_scale": uu.calculate_unit_scale(f, "AREAUNIT"),
           "size_mb": round(__import__("os").path.getsize(path) / 1e6, 1)}
    storeys = f.by_type("IfcBuildingStorey")
    names = [s.Name for s in storeys]
    out["storeys"] = len(storeys)
    out["storey_names_unique"] = len(set(names)) == len(names)
    for cls in ("IfcDoor", "IfcWindow"):
        els = f.by_type(cls)
        out[cls] = {"n": len(els), "route": dict(collections.Counter(str(route(e)) for e in els)),
                    "no_width": sum(1 for e in els if not getattr(e, "OverallWidth", None)),
                    "IsExternal": dict(collections.Counter(str(prop_where(e, f"Pset_{cls[3:]}Common", "IsExternal")) for e in els)),
                    "FireRating": dict(collections.Counter(str(prop_where(e, f"Pset_{cls[3:]}Common", "FireRating")) for e in els)),
                    "typed": sum(1 for e in els if ue.get_type(e) is not None)}
    walls = f.by_type("IfcWall")
    qto = collections.Counter()
    for w in walls:
        q = ue.get_psets(w, qtos_only=True)
        keys = {k for d in q.values() for k in d}
        p = {k for d in ue.get_psets(w, psets_only=True).values() for k in d}
        qto["NetSideArea" if "NetSideArea" in keys else ("pset Area" if "Area" in p else "none")] += 1
    out["IfcWall"] = {"n": len(walls), "route": dict(collections.Counter(str(route(e)) for e in walls)),
                      "IsExternal": dict(collections.Counter(str(prop_where(w, "Pset_WallCommon", "IsExternal")) for w in walls)),
                      "LoadBearing": dict(collections.Counter(str(prop_where(w, "Pset_WallCommon", "LoadBearing")) for w in walls)),
                      "area_source": dict(qto),
                      "material": dict(collections.Counter(
                          "occ" if ue.get_material(w, should_inherit=False) is not None else
                          ("type" if ue.get_material(w) is not None else "None") for w in walls))}
    spaces = f.by_type("IfcSpace")
    src = collections.Counter()
    for sp in spaces:
        q = ue.get_psets(sp, qtos_only=True)
        net = any(isinstance(d.get("NetFloorArea"), (int, float)) and d.get("NetFloorArea") > 0 for d in q.values())
        gross = any(isinstance(d.get("GrossFloorArea"), (int, float)) and d.get("GrossFloorArea") > 0 for d in q.values())
        pa = [v for d in ue.get_psets(sp, psets_only=True).values() for k, v in d.items()
              if k in ("Area", "GSA BIM Area") and isinstance(v, (int, float)) and v > 0]
        src["qto net" + ("+gross" if gross else "") if net else ("qto gross only" if gross else ("pset" if pa else "none"))] += 1
    out["IfcSpace"] = {"n": len(spaces), "under_storey": sum(1 for sp in spaces if (a := ue.get_aggregate(sp)) is not None
                                                             and a.is_a("IfcBuildingStorey")),
                       "area_source": dict(src),
                       "names": dict(collections.Counter(bool(sp.LongName) for sp in spaces))}
    rb = f.by_type("IfcRelSpaceBoundary")
    out["space_boundaries"] = len(rb)
    door_sp, win_sp = collections.defaultdict(set), collections.defaultdict(set)
    for r in rb:
        e, s = r.RelatedBuildingElement, r.RelatingSpace
        if e is None or s is None:
            continue
        if e.is_a("IfcDoor"):
            door_sp[e.id()].add(s.id())
        elif e.is_a("IfcWindow"):
            win_sp[s.id()].add(e.id())
    out["doors_with_2_spaces"] = sum(1 for v in door_sp.values() if len(v) == 2)
    out["spaces_with_windows"] = len(win_sp)
    out["slabs"] = len(f.by_type("IfcSlab"))
    out["columns"] = len(f.by_type("IfcColumn"))
    out["stairs"] = len(f.by_type("IfcStair"))
    out["railings"] = len(f.by_type("IfcRailing"))
    out["curtain_walls"] = len(f.by_type("IfcCurtainWall"))
    out["zones"] = len(f.by_type("IfcZone"))
    return out


if __name__ == "__main__":
    paths = sorted(glob.glob(sys.argv[1] + "/*/arc.ifc"))
    with Pool(4) as pool:
        res = pool.map(survey, paths, chunksize=1)
    json.dump(res, open(sys.argv[2], "w"), indent=1)
    for r in res:
        print(f"{r['project']:30s} {r['schema']:6s} len {r['len_scale']:.4g} | storeys {r['storeys']} uniq {r['storey_names_unique']} "
              f"| doors {r['IfcDoor']['n']} {r['IfcDoor']['route']} | windows {r['IfcWindow']['n']} {r['IfcWindow']['route']}")
