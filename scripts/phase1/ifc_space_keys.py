import sys, ifcopenshell, ifcopenshell.util.element as ue
for path in sys.argv[1:]:
    f = ifcopenshell.open(path); sp = f.by_type("IfcSpace")[0]
    print("==", path.split('/')[-2], sp.LongName or sp.Name)
    for pname, d in ue.get_psets(sp).items():
        keys = [k for k in d if any(w in k.lower() for w in ("area","volume","height","perimeter"))]
        if keys: print("  ", pname, {k: d[k] for k in keys})
