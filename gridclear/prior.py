"""HomeClear fall-risk prior pi(j)  --  STUB.

pi(j) = (per-stride contact probability of the hazards in room j) x (strides taken in j),
normalized over rooms. The constants below are placeholders; replace CONTACT_P and
strides_per_day() with the numbers from the HomeClear report (separate issue). The
interface (fall_prior / route_risk) is what the rest of the code depends on.
"""
from __future__ import annotations

from .house import House

# Placeholder per-stride contact probabilities by hazard kind (HomeClear report -> here)
CONTACT_P = {
    "rug_edge": 0.0040,
    "toy": 0.0060,
    "cord": 0.0050,
    "chair_narrowing": 0.0030,
    "clutter": 0.0035,
}
BASE_P = 0.0005           # floor risk of any room with no listed hazard
STRIDES_PER_ROOM = 8      # strides to cross one room on a route
DEFAULT_STRIDES = {       # strides per day spent in each room type (placeholder)
    "bedroom": 500, "living": 700, "kitchen": 600, "dining": 400, "study": 300,
    "gym": 250, "tv": 350, "entry": 150, "hall_w": 200,
}


def per_stride_risk(house: House) -> list[float]:
    """Per-stride contact probability in each room."""
    risk = [BASE_P] * house.n
    for hz in house.hazards:
        risk[house.nearest_node(hz.x, hz.y)] += CONTACT_P.get(hz.kind, 0.003)
    return risk


def strides_per_day(house: House) -> list[float]:
    out = []
    for nd in house.nodes:
        key = next((k for k in DEFAULT_STRIDES if k in nd.name.lower()), None)
        out.append(DEFAULT_STRIDES.get(key, 300))
    return out


def fall_prior(house: House) -> list[float]:
    """pi(j): probability that a fall happens in room j, given that one happens."""
    r, s = per_stride_risk(house), strides_per_day(house)
    w = [ri * si for ri, si in zip(r, s)]
    tot = sum(w)
    return [x / tot for x in w]


def route_risk(house: House, start: int, goal: int) -> float:
    """Expected hazard contacts if the resident walks start -> goal (used as 'risk avoided'
    when the robot fetches instead)."""
    r = per_stride_risk(house)
    path = house.shortest_path(start, goal)
    return sum(r[v] * STRIDES_PER_ROOM for v in path[1:])
