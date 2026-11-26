"""IFC task families: questions about real BIM files, with answers computed by code (ifcopenshell).

Run inside the ifc-buildings-agent image so keys use the same ifcopenshell as the agent:
  docker run --rm -v <repo>/scripts/ifc:/scripts:ro -v <repo>/data/ifc:/data:ro -v <out>:/out \\
      ifc-buildings-agent:0.1 python3 /scripts/families.py /data /out/tasks.jsonl
Difficulty comes from the files, not from long recipes: units differ (one model is in feet), areas live in different
property sets per exporting tool, spaces hang under storeys through aggregation, door-space links are relationships.
"""
import glob, json, random, sys
import ifcopenshell
import ifcopenshell.util.element as ue
import ifcopenshell.util.unit as uu

PER_FAMILY = 3            # tasks per family per building (fewer if the building can't support it)


def storey_of(el):
    c = ue.get_container(el)
    while c is not None and not c.is_a("IfcBuildingStorey"):
        c = ue.get_aggregate(c) if c.is_a("IfcSpace") else None
    return c


def space_storey(sp):
    p = ue.get_aggregate(sp)
    while p is not None and not p.is_a("IfcBuildingStorey"):
        p = ue.get_aggregate(p)
    return p


def net_area(sp, area_scale):
    """NetFloorArea from a quantity set if recorded; else the floor area in the property sets (must agree)."""
    qtos = ue.get_psets(sp, qtos_only=True)
    for d in qtos.values():
        v = d.get("NetFloorArea")
        if isinstance(v, (int, float)) and v > 0:
            return v * area_scale
    vals = [v for name, d in ue.get_psets(sp, psets_only=True).items() for k, v in d.items()
            if k in ("Area", "GSA BIM Area") and isinstance(v, (int, float)) and v > 0]
    if vals and max(vals) - min(vals) <= 0.01 * max(vals):
        return vals[0] * area_scale
    return None


def label(sp):
    return sp.LongName or sp.Name or "unnamed"


def tasks_for(path, rng):
    f = ifcopenshell.open(path)
    project = path.rstrip("/").split("/")[-2]
    s_len = uu.calculate_unit_scale(f)
    s_area = uu.calculate_unit_scale(f, "AREAUNIT")
    storeys = f.by_type("IfcBuildingStorey")
    doors = f.by_type("IfcDoor")
    out = []

    def add(family, q, answer_type, key, **meta):
        out.append({"family": family, "project": project, "question": q, "answer_type": answer_type,
                    "key": key, "meta": meta})

    # IF1 doors on a storey
    by_storey = {}
    for d in doors:
        st = storey_of(d)
        if st is not None:
            by_storey.setdefault(st.id(), []).append(d)
    for st in rng.sample([s for s in storeys if s.id() in by_storey], min(PER_FAMILY, len(by_storey))):
        add("IF1_doors_on_storey", f"How many doors are on the storey named '{st.Name}'?", "integer",
            len(by_storey[st.id()]), storey=st.Name)

    # IF2 narrow doors on a storey (width < 0.90 m)
    cand = [s for s in storeys if s.id() in by_storey and all(d.OverallWidth for d in by_storey[s.id()])]
    for st in rng.sample(cand, min(PER_FAMILY, len(cand))):
        n = sum(1 for d in by_storey[st.id()] if d.OverallWidth * s_len < 0.90)
        add("IF2_narrow_doors", f"How many doors on the storey named '{st.Name}' are narrower than 0.90 m?",
            "integer", n, storey=st.Name)

    # IF3 net floor area of one space; IF5 total net floor area of a storey
    spaces = f.by_type("IfcSpace")
    areas = {sp.id(): net_area(sp, s_area) for sp in spaces}
    named = [sp for sp in spaces if areas[sp.id()]]
    for sp in rng.sample(named, min(PER_FAMILY, len(named))):
        add("IF3_space_area", f"What is the net floor area, in m^2, of the space '{label(sp)}' with GlobalId "
            f"{sp.GlobalId}?", "number", round(areas[sp.id()], 2), space=sp.GlobalId)
    st_spaces = {}
    for sp in spaces:
        st = space_storey(sp)
        if st is not None:
            st_spaces.setdefault(st.id(), []).append(sp)
    full = [s for s in storeys if s.id() in st_spaces and all(areas[x.id()] for x in st_spaces[s.id()])]
    for st in rng.sample(full, min(PER_FAMILY, len(full))):
        total = sum(areas[x.id()] for x in st_spaces[st.id()])
        add("IF5_storey_area", f"What is the total net floor area, in m^2, of all spaces on the storey named "
            f"'{st.Name}'?", "number", round(total, 2), storey=st.Name)

    # IF4 which two spaces a door connects; IF6 windows bounding a space
    door_spaces, space_windows = {}, {}
    for rb in f.by_type("IfcRelSpaceBoundary"):
        el, sp = rb.RelatedBuildingElement, rb.RelatingSpace
        if el is None or sp is None:
            continue
        if el.is_a("IfcDoor"):
            door_spaces.setdefault(el.id(), set()).add(sp.GlobalId)
        if el.is_a("IfcWindow") and sp.is_a("IfcSpace"):
            space_windows.setdefault(sp.GlobalId, set()).add(el.GlobalId)
    pairs = [d for d in doors if len(door_spaces.get(d.id(), ())) == 2]
    for d in rng.sample(pairs, min(PER_FAMILY, len(pairs))):
        add("IF4_door_spaces", f"Which two spaces does the door with GlobalId {d.GlobalId} connect? Answer with the "
            f"two spaces' GlobalIds separated by a comma.", "text_set", sorted(door_spaces[d.id()]), door=d.GlobalId)
    if space_windows:
        with_w = [sp for sp in spaces if sp.GlobalId in space_windows]
        for sp in rng.sample(with_w, min(PER_FAMILY, len(with_w))):
            add("IF6_space_windows", f"How many windows bound the space '{label(sp)}' with GlobalId {sp.GlobalId}?",
                "integer", len(space_windows[sp.GlobalId]), space=sp.GlobalId)
    return out


def main():
    data_dir, out_path = sys.argv[1], sys.argv[2]
    tasks = []
    for path in sorted(glob.glob(f"{data_dir}/*/arc.ifc")):
        project = path.split("/")[-2]
        ts = tasks_for(path, random.Random(project))
        for i, t in enumerate(ts):
            t["id"] = f"{t['family'].split('_')[0]}-{project}-{i}"
        tasks += ts
        print(project, len(ts), "tasks", flush=True)
    with open(out_path, "w") as fh:
        for t in tasks:
            fh.write(json.dumps(t) + "\n")
    print("total", len(tasks))


if __name__ == "__main__":
    main()
