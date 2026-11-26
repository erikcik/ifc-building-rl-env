"""Independent reference solver for the IFC families: walks the raw IFC relationships instead of ifcopenshell.util.element.

usage (inside ifc-buildings-agent): python3 reference.py <data_dir> <tasks.jsonl>   -> prints agreement per family
"""
import collections, json, sys
import ifcopenshell
import ifcopenshell.util.unit as uu


def storey_by_name(f, name):
    return next(s for s in f.by_type("IfcBuildingStorey") if s.Name == name)


def spaces_under(f, storey):
    """Spaces reachable from the storey through IfcRelAggregates (any depth)."""
    out, todo = [], [storey]
    while todo:
        node = todo.pop()
        for rel in f.by_type("IfcRelAggregates"):
            if rel.RelatingObject == node:
                for child in rel.RelatedObjects:
                    (out.append(child) if child.is_a("IfcSpace") else None)
                    todo.append(child)
    return out


def doors_on(f, storey):
    """Doors contained in the storey (directly or via its spaces), plus doors that are parts of such elements
    (e.g. a door inside a curtain wall counts on the curtain wall's storey)."""
    holders = {storey.id()} | {sp.id() for sp in spaces_under(f, storey)}
    contained = set()
    for rel in f.by_type("IfcRelContainedInSpatialStructure"):
        if rel.RelatingStructure.id() in holders:
            contained |= {e.id() for e in rel.RelatedElements}
    parts = {}                                   # child element id -> parent element id
    for rel in f.by_type("IfcRelAggregates"):
        if rel.RelatingObject.is_a("IfcElement"):
            for child in rel.RelatedObjects:
                parts[child.id()] = rel.RelatingObject.id()
    found = []
    for d in f.by_type("IfcDoor"):
        node = d.id()
        while node not in contained and node in parts:
            node = parts[node]
        if node in contained:
            found.append(d)
    return found


def net_area(f, sp, s_area):
    psets = []
    for rel in getattr(sp, "IsDefinedBy", []) or []:
        if rel.is_a("IfcRelDefinesByProperties"):
            pd = rel.RelatingPropertyDefinition
            if pd.is_a("IfcElementQuantity"):
                for q in pd.Quantities:
                    if q.Name == "NetFloorArea" and q.is_a("IfcQuantityArea") and q.AreaValue > 0:
                        return q.AreaValue * s_area
            elif pd.is_a("IfcPropertySet"):
                psets.append(pd)
    vals = [p.NominalValue.wrappedValue for ps in psets for p in ps.HasProperties
            if p.is_a("IfcPropertySingleValue") and p.Name in ("Area", "GSA BIM Area") and p.NominalValue is not None
            and isinstance(p.NominalValue.wrappedValue, (int, float)) and p.NominalValue.wrappedValue > 0]
    return vals[0] * s_area if vals and max(vals) - min(vals) <= 0.01 * max(vals) else None


def solve(f, t):
    s_len, s_area = uu.calculate_unit_scale(f), uu.calculate_unit_scale(f, "AREAUNIT")
    fam, m = t["family"], t["meta"]
    if fam == "IF1_doors_on_storey":
        return len(doors_on(f, storey_by_name(f, m["storey"])))
    if fam == "IF2_narrow_doors":
        return sum(1 for d in doors_on(f, storey_by_name(f, m["storey"])) if d.OverallWidth * s_len < 0.90)
    if fam == "IF3_space_area":
        return round(net_area(f, f.by_guid(m["space"]), s_area), 2)
    if fam == "IF5_storey_area":
        return round(sum(net_area(f, sp, s_area) for sp in spaces_under(f, storey_by_name(f, m["storey"]))), 2)
    if fam == "IF4_door_spaces":
        door = f.by_guid(m["door"])
        return sorted({rb.RelatingSpace.GlobalId for rb in f.by_type("IfcRelSpaceBoundary")
                       if rb.RelatedBuildingElement == door and rb.RelatingSpace is not None})
    if fam == "IF6_space_windows":
        sp = f.by_guid(m["space"])
        return len({rb.RelatedBuildingElement.GlobalId for rb in f.by_type("IfcRelSpaceBoundary")
                    if rb.RelatingSpace == sp and rb.RelatedBuildingElement is not None
                    and rb.RelatedBuildingElement.is_a("IfcWindow")})
    raise ValueError(fam)


def main():
    data_dir, tasks_path = sys.argv[1], sys.argv[2]
    tasks = [json.loads(l) for l in open(tasks_path)]
    ok, tot, bad = collections.Counter(), collections.Counter(), []
    models = {}
    for t in tasks:
        p = t["project"]
        if p not in models:
            models = {p: ifcopenshell.open(f"{data_dir}/{p}/arc.ifc")}
        v = solve(models[p], t)
        good = (abs(v - t["key"]) <= max(0.05, 0.005 * abs(t["key"]))) if t["answer_type"] == "number" else v == t["key"]
        tot[t["family"]] += 1
        ok[t["family"]] += good
        if not good:
            bad.append((t["id"], v, t["key"]))
    for fam in sorted(tot):
        print(f"{fam}: {ok[fam]}/{tot[fam]} agree")
    print("disagreements:", bad[:10])


if __name__ == "__main__":
    main()
