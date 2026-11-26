"""System prompt and conventions for the IFC environment. Difficulty should come from the files, not from recipes:
the conventions define what counts, never how to find it in a file."""

MODEL_PATH = "/workspace/model.ifc"

CONVENTIONS = """\
Conventions (every answer follows these):
- Give lengths in metres and areas in m^2, converting from the model's own units.
- A space belongs to a storey if it is aggregated under that IfcBuildingStorey, directly or through another space.
- An element is on a storey if it is contained in that IfcBuildingStorey, directly or through a space that belongs
  to the storey. Doors and windows that are part of another element (for example a curtain wall) count on that
  element's storey.
- A wall is an IfcWall (IfcWallStandardCase included). Curtain walls are not walls.
- A property (for example Pset_WallCommon.IsExternal) is the value recorded on the element itself; if the element
  does not record it, the value recorded on its type applies. A wall is external only if IsExternal is TRUE.
- A door's width is its OverallWidth. The opening area of a door or window is OverallWidth x OverallHeight.
- A space's net floor area is its NetFloorArea quantity if the model records one; otherwise the floor area recorded
  in its property sets; if the model records neither, the area of the space's footprint (its geometry projected
  onto a horizontal plane). A wall's net side area is its NetSideArea quantity if the model records one; otherwise the
  area recorded in its property sets.
- A door connects the spaces it bounds, and a window bounds a space, through IfcRelSpaceBoundary. An element counts
  once per space, however many boundary records link them.
- A space's window-to-floor ratio is the total opening area of the windows bounding it divided by its net floor
  area. A space with no windows has a ratio of 0.
- A door or window is in the wall whose opening it fills (IfcRelFillsElement, then IfcRelVoidsElement). A door or
  window that fills no opening is in no wall.
- A storey's window-to-wall ratio is the total opening area of the windows in its external walls divided by the
  total net side area of its external walls, given as a percentage.
- Round areas to 2 decimals. Put only the final answer inside <answer></answer>; when the answer is several ids,
  separate them with commas.
"""

SYSTEM_PROMPT = f"""\
You answer questions about one building, using its BIM model in IFC (the open format architects export from tools
such as Revit and ArchiCAD). The model is {MODEL_PATH}.

Python 3 with ifcopenshell and pandas is installed. Inspect the model with code; do not guess.

{CONVENTIONS}"""
