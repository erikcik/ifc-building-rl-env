"""The Swiss Dwellings world for one site, plus the conventions every answer key follows.

The same conventions go into the agent's system prompt, so a key is never a matter of opinion.
"""
from __future__ import annotations

from dataclasses import dataclass
import pandas as pd
from shapely import wkt
from shapely.geometry.base import BaseGeometry

HABITABLE = {"ROOM", "BEDROOM", "LIVING_ROOM", "LIVING_DINING", "KITCHEN", "DINING", "OFFICE"}
DOORS = {"DOOR", "ENTRANCE_DOOR"}
TOLERANCES = (0.05, 0.10, 0.20)   # metres; a geometric key is kept only if all three agree
DEFAULT_TOL = 0.10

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


@dataclass
class Site:
    site_id: int
    df: pd.DataFrame

    @classmethod
    def load(cls, path: str) -> "Site":
        df = pd.read_csv(path)
        df["geom"] = df["geometry"].map(wkt.loads)
        site_id = int(path.rsplit("site_", 1)[1].split(".")[0])
        return cls(site_id, df)

    # --- selections -------------------------------------------------------------------------------
    def areas(self) -> pd.DataFrame:
        a = self.df[self.df.entity_type == "area"].copy()
        a["m2"] = a.geom.map(lambda g: g.area)
        return a

    def apartment_areas(self, apt: str) -> pd.DataFrame:
        a = self.areas()
        return a[(a.apartment_id == apt) & (a.unit_usage == "RESIDENTIAL")]

    def openings(self, floor_id, kinds) -> list[tuple[int, str, BaseGeometry]]:
        o = self.df[(self.df.entity_type == "opening") & (self.df.floor_id == floor_id)
                    & (self.df.entity_subtype.isin(kinds))]
        return [(int(i), s, g) for i, s, g in zip(o.index, o.entity_subtype, o.geom)]

    def apartments(self) -> list[str]:
        a = self.areas()
        return sorted(a[a.unit_usage == "RESIDENTIAL"].apartment_id.dropna().unique())


def touches(area: BaseGeometry, opening: BaseGeometry, tol: float) -> bool:
    return area.buffer(tol).intersects(opening)
