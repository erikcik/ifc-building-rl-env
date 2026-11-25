import sys, collections, ifcopenshell, ifcopenshell.util.element as ue, ifcopenshell.util.unit as uu
for path in sys.argv[1:]:
    f = ifcopenshell.open(path); name = path.split('/')[-2]
    s = uu.calculate_unit_scale(f)  # model length unit -> metres
    doors = f.by_type("IfcDoor")
    widths = [d.OverallWidth*s for d in doors if d.OverallWidth]
    narrow = sum(1 for w in widths if w < 0.9)
    # doors per storey
    per_storey = collections.Counter()
    for d in doors:
        st = ue.get_container(d); per_storey[st.Name if st else '?'] += 1
    # space area per storey from quantities
    area = collections.defaultdict(float)
    for sp in f.by_type("IfcSpace"):
        q = ue.get_psets(sp, qtos_only=True)
        a = None
        for d in q.values():
            for k,v in d.items():
                if k in ("NetFloorArea","GrossFloorArea") and isinstance(v,(int,float)): a = a or v
        st = ue.get_aggregate(sp) or ue.get_container(sp)
        if a: area[st.Name if st else '?'] += a
    # door -> spaces via space boundaries
    conn = collections.defaultdict(set)
    for rb in f.by_type("IfcRelSpaceBoundary"):
        el = rb.RelatedBuildingElement
        if el and el.is_a("IfcDoor") and rb.RelatingSpace:
            conn[el.id()].add(rb.RelatingSpace.LongName or rb.RelatingSpace.Name)
    two = [v for v in conn.values() if len(v)==2]
    print(f"== {name}: unit scale {s}; doors {len(doors)}, narrower than 0.90 m: {narrow}; width range {min(widths):.3f}-{max(widths):.3f} m")
    print("   doors per storey:", dict(per_storey))
    print("   space area per storey (m2, from quantities):", {k: round(v,1) for k,v in area.items()})
    print(f"   doors linked to exactly 2 spaces: {len(two)} of {len(doors)}; example: {sorted(two[0]) if two else None}")
