"""Prompt text shared by the taskset and the task generator. The conventions make every key well defined."""

SITE_PATH = "/workspace/site.csv"

CONVENTIONS = """\
Conventions (every answer follows these):
- The site file has one row per element. Rows with entity_type "area" are spaces; their size is the area of
  their polygon in m^2 (coordinates are metres).
- An apartment is identified by its apartment_id. Its areas are the "area" rows with that apartment_id and
  unit_usage RESIDENTIAL.
- Habitable rooms are areas of type ROOM, BEDROOM, LIVING_ROOM, LIVING_DINING, KITCHEN, DINING or OFFICE.
- A window or door touches an area if its polygon intersects the area's polygon enlarged by 0.10 m
  (shapely: area.buffer(0.10).intersects(opening)). Openings are only compared with areas on the same floor_id.
- A room has a window if at least one WINDOW touches it.
- You can only move between two areas through a door (DOOR or ENTRANCE_DOOR) that touches both.
  The apartment's entrance doors are the ENTRANCE_DOOR elements that touch one of its areas.
- Give areas in m^2 rounded to 2 decimals. Put only the final answer inside <answer></answer>.
"""

SYSTEM_PROMPT = f"""\
You answer questions about one residential building site, using its digitized floor plans.

The data is in {SITE_PATH}: one row per building element, with columns apartment_id, building_id, plan_id,
floor_id, unit_id, area_id, unit_usage, entity_type (area, separator, opening, feature), entity_subtype
(for example ROOM, KITCHEN, BATHROOM, WALL, DOOR, ENTRANCE_DOOR, WINDOW), geometry (a WKT polygon in metres),
elevation and height.

Python 3 with pandas and shapely is installed. Inspect the data with code; do not guess.

{CONVENTIONS}"""


EXTRA_CONVENTIONS_V2 = """\
- A window's area is its width times its height: the width is the length of the longer side of the window
  polygon's minimum rotated rectangle (shapely: polygon.minimum_rotated_rectangle), the height is its "height".
- The daylight rule: a habitable room passes if the total area of the windows that touch it is at least 10% of
  its floor area.
- A habitable room is a through-room if, after removing it, at least one other area of the apartment can no
  longer be reached from the apartment's entrance doors (moving only through doors, as above).
"""

SYSTEM_PROMPT_V2 = SYSTEM_PROMPT + EXTRA_CONVENTIONS_V2
