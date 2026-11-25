import sys, collections, ifcopenshell, ifcopenshell.util.element as ue
for path in sys.argv[1:]:
    f = ifcopenshell.open(path)
    name = path.split('/')[-2]
    cnt = {t: len(f.by_type(t)) for t in ("IfcBuildingStorey","IfcSpace","IfcDoor","IfcWindow","IfcWall","IfcSlab","IfcStair","IfcRelSpaceBoundary","IfcZone")}
    try: bounds = len(f.by_type("IfcRelSpaceBoundary"))
    except: bounds = 0
    spaces = f.by_type("IfcSpace")
    with_area = 0; names = collections.Counter(); 
    for s in spaces:
        q = ue.get_psets(s, qtos_only=True)
        if any('Area' in k for d in q.values() for k in d): with_area += 1
        names[(s.LongName or s.Name or '?')[:20]] += 1
    doors = f.by_type("IfcDoor")
    door_w = sum(1 for d in doors if getattr(d,'OverallWidth',None))
    fire = 0
    for w in f.by_type("IfcWall") + doors:
        ps = ue.get_psets(w)
        if any('FireRating' in k and v not in (None,'') for d in ps.values() for k,v in d.items()): fire += 1
    psets_per_door = round(sum(len(ue.get_psets(d)) for d in doors)/max(1,len(doors)),1)
    print(f"{name:26s} {f.schema:7s} storeys {cnt['IfcBuildingStorey']:3d} spaces {cnt['IfcSpace']:4d} (with area qto {with_area}) doors {cnt['IfcDoor']:4d} (width {door_w}) windows {cnt['IfcWindow']:4d} walls {cnt['IfcWall']:4d} space-boundaries {cnt['IfcRelSpaceBoundary']:5d} fire-rated {fire:4d} psets/door {psets_per_door}")
    print("   top space names:", names.most_common(6))
