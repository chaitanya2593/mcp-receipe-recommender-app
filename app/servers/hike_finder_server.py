"""Launch the third-party `hike-finder-mcp` server with faster access checks.

Runs inside hike-finder's own uvx environment (it needs mcp>=2), so this file
must not import anything from `app`.

Why: profiling showed ~100% of a `find_hikes` call is spent in
`access.car_accessible` / `access.transit_access`. For a circular route every
vertex is an access point, so they compare thousands of route points against
every parking lot / transit stop in a route-sized bounding box with haversine
(~10^8 calls for a city-sized area, 30-100 s).

The drop-in replacements below return identical results: same bbox prune, same
exact haversine test, same tie-breaking order. The only difference is that each
candidate is compared just against route points in the neighbouring cells of a
grid whose cells are at least the radius wide - any point within the radius is
guaranteed to be in those cells.
"""

import math
from collections import defaultdict
from typing import Any

from hike_finder import access, filters
from hike_finder.access import TRANSIT_KINDS, _bbox_pad, _transit_radius
from hike_finder.geometry import haversine_m

Coord = tuple[float, float]

# Metres per degree of latitude on hike-finder's sphere (R = 6,371,000 m), with a
# safety margin so the grid never under-covers the radius.
_M_PER_DEG = 6_371_000.0 * math.pi / 180.0
_MARGIN = 1.05


class _PointGrid:
    """Bucket route points so a radius query only touches the 3x3 neighbouring cells."""

    def __init__(self, points: list[Coord], radius_m: float) -> None:
        worst_lat = min(89.0, max(abs(p[0]) for p in points) + 0.5)
        self.cell_lat = radius_m * _MARGIN / _M_PER_DEG
        self.cell_lon = radius_m * _MARGIN / (_M_PER_DEG * max(0.01, math.cos(math.radians(worst_lat))))
        self.cells: dict[tuple[int, int], list[Coord]] = defaultdict(list)
        for p in points:
            self.cells[self._key(p)].append(p)

    def _key(self, p: Coord) -> tuple[int, int]:
        return (math.floor(p[0] / self.cell_lat), math.floor(p[1] / self.cell_lon))

    def near(self, p: Coord) -> list[Coord]:
        ki, kj = self._key(p)
        out: list[Coord] = []
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                out.extend(self.cells.get((ki + di, kj + dj), ()))
        return out


def fast_car_accessible(endpoints: list[Coord], parking: list[dict], radius_m: float = 300.0) -> bool:
    """Same contract and result as ``access.car_accessible``."""
    if not endpoints or not parking:
        return False
    lo_lat, hi_lat, lo_lon, hi_lon = _bbox_pad(endpoints, radius_m)
    grid = _PointGrid(endpoints, radius_m)
    for p in parking:
        plat, plon = p["coord"]
        if not (lo_lat <= plat <= hi_lat and lo_lon <= plon <= hi_lon):
            continue
        if any(haversine_m(e, p["coord"]) <= radius_m for e in grid.near(p["coord"])):
            return True
    return False


def fast_transit_access(
    endpoints: list[Coord],
    transit: list[dict],
    *,
    rail_radius_m: float = access.TRANSIT_RAIL_RADIUS_M,
    stop_radius_m: float = access.TRANSIT_STOP_RADIUS_M,
) -> tuple[bool, Any]:
    """Same contract and result as ``access.transit_access`` (rail wins, then nearest)."""
    if not endpoints or not transit:
        return (False, None)
    max_radius = max(rail_radius_m, stop_radius_m)
    lo_lat, hi_lat, lo_lon, hi_lon = _bbox_pad(endpoints, max_radius)
    grid = _PointGrid(endpoints, max_radius)
    best_rail: tuple[float, str] | None = None
    best_road: tuple[float, str] | None = None
    for stop in transit:
        kind = str(stop.get("kind") or "")
        spec = TRANSIT_KINDS.get(kind)
        if spec is None:
            continue
        slat, slon = stop["coord"]
        if not (lo_lat <= slat <= hi_lat and lo_lon <= slon <= hi_lon):
            continue
        radius = _transit_radius(kind, rail_radius_m, stop_radius_m)
        for e in grid.near(stop["coord"]):
            d = haversine_m(e, stop["coord"])
            if d > radius:
                continue
            slot = best_rail if spec.rail else best_road
            if slot is None or d < slot[0]:
                if spec.rail:
                    best_rail = (d, kind)
                else:
                    best_road = (d, kind)
    best = best_rail or best_road
    return (best is not None, best[1] if best else None)


def install() -> None:
    # filters.py imported the originals by name, so patch both namespaces.
    for module in (access, filters):
        module.car_accessible = fast_car_accessible  # type: ignore[attr-defined]
        module.transit_access = fast_transit_access  # type: ignore[attr-defined]


if __name__ == "__main__":
    install()
    from hike_finder.server import main

    main()
