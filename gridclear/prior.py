"""HomeClear fall-risk prior pi(j).

pi(j) = (per-stride toe-contact probability of the hazards in room j) x (strides taken in j),
normalized over rooms.

Per-stride contact probabilities come from HomeClear's contact table (older adult with a walker),
copied from nrebolloso/homeclear@afd2e4c configs/home.yaml:116-117, which is built on
Frontiers in Human Neuroscience 2014 (DOI 10.3389/fnhum.2014.00243): minimum toe clearance
14.1 +- 8.3 mm, about 1 in 578 strides touch a 1 cm obstacle. See
homeclear_contact_table/docs/homeclear_contact_table.md.

Each hazard kind maps to an obstacle height; the height is looked up in the table. Heights marked
"assumption" are ours (the kind is not a height in HomeClear) and are reported as such.
"""
from __future__ import annotations

import numpy as np

from .house import House

# HomeClear contact table (height in meters -> toe-contact probability per stride)
HEIGHT_M = [0, 0.0025, 0.005, 0.0075, 0.01, 0.0125, 0.015, 0.02, 0.03, 0.05]
P_PER_STRIDE = [0, 8.71e-06, 0.000241, 0.000875, 0.00168, 0.00242, 0.00302, 0.00381, 0.00442, 0.00463]
DARK_MULT = 1.5          # HomeClear assumption: outside nightlight range


def contact_prob(h_m: float, lit: bool = True) -> float:
    """Per-stride toe-contact probability for an obstacle of height h_m (linear interpolation,
    end values held), times 1.5 in the dark, capped at 1. Matches HomeClear's contactProb."""
    return min(1.0, float(np.interp(h_m, HEIGHT_M, P_PER_STRIDE)) * (1.0 if lit else DARK_MULT))


# hazard kind -> (obstacle height in m, source)
HAZARD_HEIGHT_M = {
    "cord":            (0.005,  "HomeClear"),
    "rug_edge":        (0.010,  "HomeClear"),
    "bath_mat":        (0.015,  "HomeClear"),
    "toy":             (0.030,  "assumption"),   # small object left on the floor
    "clutter":         (0.020,  "assumption"),   # shoes, bags, equipment edges
    "chair_narrowing": (0.0125, "assumption"),   # not a height: equivalent obstacle for a narrowed path
    "wet_floor":       (0.015,  "assumption"),   # bathroom: treated like a bath mat
}
DEFAULT_HEIGHT_M = 0.010                         # unknown kinds: a 1 cm obstacle (assumption)
BASE_HEIGHT_M = 0.005                            # every room: thresholds/floor transitions (assumption)
BASE_P = contact_prob(BASE_HEIGHT_M)             # > 0 keeps every room a possible fall room (W unchanged)

STRIDES_PER_ROOM = 8      # strides to cross one room on a route
DEFAULT_STRIDES = {       # strides per day spent in each room type (assumption)
    "bedroom": 500, "living": 700, "kitchen": 600, "dining": 400, "study": 300,
    "gym": 250, "tv": 350, "entry": 150, "hall_w": 200,
}


def hazard_height(kind: str) -> float:
    return HAZARD_HEIGHT_M.get(kind, (DEFAULT_HEIGHT_M, "assumption"))[0]


def hazard_p(kind: str, lit: bool = True) -> float:
    return contact_prob(hazard_height(kind), lit)


def per_stride_risk(house: House, lit: bool = True) -> list[float]:
    """Per-stride contact probability in each room (base floor risk + every hazard in it)."""
    risk = [contact_prob(BASE_HEIGHT_M, lit)] * house.n
    for hz in house.hazards:
        risk[house.nearest_node(hz.x, hz.y)] += hazard_p(hz.kind, lit)
    return risk


def strides_per_day(house: House) -> list[float]:
    out = []
    for nd in house.nodes:
        key = next((k for k in DEFAULT_STRIDES if k in nd.name.lower()), None)
        out.append(DEFAULT_STRIDES.get(key, 300))
    return out


def fall_prior(house: House, lit: bool = True) -> list[float]:
    """pi(j): probability that a fall happens in room j, given that one happens."""
    r, s = per_stride_risk(house, lit), strides_per_day(house)
    w = [ri * si for ri, si in zip(r, s)]
    tot = sum(w)
    return [x / tot for x in w]


def route_risk(house: House, start: int, goal: int, lit: bool = True) -> float:
    """Expected hazard contacts if the resident walks start -> goal (used as 'risk avoided'
    when the robot fetches instead)."""
    r = per_stride_risk(house, lit)
    path = house.shortest_path(start, goal)
    return sum(r[v] * STRIDES_PER_ROOM for v in path[1:])


def hazard_rows() -> list[dict]:
    """One row per hazard kind, for the report."""
    return [dict(kind=k, height_mm=round(h * 1000, 2), p_per_stride=round(contact_prob(h), 6), source=src)
            for k, (h, src) in HAZARD_HEIGHT_M.items()] + [
        dict(kind="(room floor)", height_mm=BASE_HEIGHT_M * 1000, p_per_stride=round(BASE_P, 6), source="assumption")]


def prior_table(house: House) -> list[dict]:
    """One row per room: hazards, per-stride risk, strides/day, pi, for the report."""
    kinds = [[] for _ in range(house.n)]
    for hz in house.hazards:
        kinds[house.nearest_node(hz.x, hz.y)].append(hz.kind)
    r, s, pi = per_stride_risk(house), strides_per_day(house), fall_prior(house)
    return [dict(room=nd.name, hazards=" ".join(sorted(kinds[i])) or "-", per_stride=round(r[i], 6),
                 strides_per_day=s[i], pi=round(pi[i], 4)) for i, nd in enumerate(house.nodes)]
