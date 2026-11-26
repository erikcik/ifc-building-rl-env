"""Survey IFC models: what each task family can rely on. Run inside the ifc-buildings-agent image."""
import collections, glob, sys
import ifcopenshell, ifcopenshell.util.element as ue, ifcopenshell.util.unit as uu

AREA_KEYS = ("NetFloorArea", "GrossFloorArea", "Area", "GSA BIM Area")

def storey_of(el):
    c = ue.get_container(el)
    while c is not None and not c.is_a("IfcBuildingStorey"):
        c = ue.get_aggregate(c) if c.is_a("IfcSpace") else None
    return c

for path in sorted(glob.glob(sys.argv[1] + "/*/arc.ifc")):
    f = ifcopenshell.open(path); name = path.split("/")[-2]
    storeys = f.by_type("IfcBuildingStorey"); names = [s.Name for s in storeys]
    doors = f.by_type("IfcDoor")
    st = collections.Counter((storey_of(d).Name if storey_of(d) else None) for d in doors)
    direct = sum(1 for d in doors if (c := ue.get_container(d)) is not None and c.is_a("IfcBuildingStorey"))
    via_space = sum(1 for d in doors if (c := ue.get_container(d)) is not None and c.is_a("IfcSpace"))
    spaces = f.by_type("IfcSpace")
    agree = disagree = none = 0
    for sp in spaces:
        vals = []
        for pname, d in ue.get_psets(sp).items():
            for k, v in d.items():
                if k in AREA_KEYS and isinstance(v, (int, float)) and v > 0:
                    vals.append(v)
        if not vals: none += 1
        elif max(vals) - min(vals) <= 0.01 * max(vals): agree += 1
        else: disagree += 1
    sb = collections.defaultdict(set)
    for rb in f.by_type("IfcRelSpaceBoundary"):
        e = rb.RelatedBuildingElement
        if e is not None and e.is_a("IfcDoor") and rb.RelatingSpace is not None:
            sb[e.id()].add(rb.RelatingSpace.id())
    pairs = sum(1 for v in sb.values() if len(v) == 2)
    print(f"{name:26s} unit {uu.calculate_unit_scale(f):g} | storeys {len(storeys)} unique names {len(set(names)) == len(names)} | "
          f"doors {len(doors)} (in storey {direct}, in space {via_space}, no storey {st.get(None, 0)}) | "
          f"spaces {len(spaces)}: areas agree {agree}, disagree {disagree}, none {none} | doors with 2 spaces {pairs}")
