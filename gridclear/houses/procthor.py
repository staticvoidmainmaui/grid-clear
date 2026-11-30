"""ProcTHOR houses (held-out test set) -> House graph, in pure Python (no Unity, no `prior`).

Source: https://github.com/allenai/procthor-10k (Apache-2.0),
direct file https://media.githubusercontent.com/media/allenai/procthor-10k/main/test.jsonl.gz
Each line is one house: rooms[].floorPolygon in the x-z plane (y is up), doors[] with
room0/room1 and wall0 = 'wall|<room>|x0|z0|x1|z1', holePolygon = offsets along that wall.

We keep a small cached sample (assets/procthor/heldout_test.json, written by
`python run.py fetch-procthor`) so the repo needs no 5 MB download to run.

Conversion: one node per room at its polygon centroid, one edge per door between two rooms,
doors with an openable door leaf are blockable (q), frames/doorways are open passages. The
dock is placed in the largest living room. ProcTHOR has no rugs, so rug-edge hazards are
absent; chairs/stools/ottomans -> chair_narrowing, lamps/TVs -> cord, floor objects ->
clutter, bathrooms get a wet-floor hazard.
"""
from __future__ import annotations

import gzip
import json
import random
from pathlib import Path

from ..house import Edge, Hazard, House, Node

ASSET = Path(__file__).resolve().parents[2] / "assets" / "procthor" / "heldout_test.json"
TEST_URL = "https://media.githubusercontent.com/media/allenai/procthor-10k/main/test.jsonl.gz"

OBJ_HAZARD = {
    "Chair": "chair_narrowing", "Stool": "chair_narrowing", "Ottoman": "chair_narrowing",
    "ArmChair": "chair_narrowing", "SideTable": "chair_narrowing",
    "FloorLamp": "cord", "Television": "cord", "TVStand": "cord",
    "Box": "clutter", "BasketBall": "toy", "BaseballBat": "clutter", "Boots": "clutter",
    "GarbageBag": "clutter", "DogBed": "clutter", "LaundryHamper": "clutter", "VacuumCleaner": "cord",
}


def _centroid(poly):
    a = cx = cy = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % len(poly)]
        c = x0 * y1 - x1 * y0
        a += c
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    if abs(a) < 1e-9:
        return sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly)
    return cx / (3 * a), cy / (3 * a)


def _area(poly):
    return abs(sum(poly[i][0] * poly[(i + 1) % len(poly)][1] - poly[(i + 1) % len(poly)][0] * poly[i][1]
                   for i in range(len(poly)))) / 2


def minimize(h: dict, source: str) -> dict:
    """Keep only what the graph needs (rooms, doors, hazard objects)."""
    rooms = [{"id": r["id"], "type": r["roomType"],
              "poly": [(round(p["x"], 3), round(p["z"], 3)) for p in r["floorPolygon"]]} for r in h["rooms"]]
    doors = []
    for d in h["doors"]:
        w = d["wall0"].split("|")
        x0, z0, x1, z1 = map(float, w[2:6])
        hole = d.get("holePolygon") or [{"x": 0}, {"x": 0}]
        off = (hole[0]["x"] + hole[1]["x"]) / 2
        L = ((x1 - x0) ** 2 + (z1 - z0) ** 2) ** 0.5 or 1.0
        doors.append({"room0": d["room0"], "room1": d["room1"], "asset": d.get("assetId", ""),
                      "openable": bool(d.get("openable")),
                      "x": round(x0 + (x1 - x0) * off / L, 3), "z": round(z0 + (z1 - z0) * off / L, 3)})
    objs = []

    def walk(o):
        t = o["id"].split("|")[0]
        if t in OBJ_HAZARD:
            objs.append({"type": t, "x": round(o["position"]["x"], 3), "z": round(o["position"]["z"], 3)})
        for c in o.get("children", []) or []:
            walk(c)

    for o in h["objects"]:
        walk(o)
    return {"source": source, "spec": h.get("metadata", {}).get("roomSpecId", ""),
            "rooms": rooms, "doors": doors, "objects": objs}


def to_house(m: dict, door_q: float = 0.2) -> House:
    ids = {r["id"]: i for i, r in enumerate(m["rooms"])}
    counts = {}
    nodes = []
    for r in m["rooms"]:
        t = r["type"].lower()
        counts[t] = counts.get(t, 0) + 1
        cx, cy = _centroid(r["poly"])
        nodes.append(Node(f"{t}_{counts[t]}", round(cx, 2), round(cy, 2), None, [list(p) for p in r["poly"]]))
    edges, seen = [], set()
    for d in m["doors"]:
        if d["room0"] not in ids or d["room1"] not in ids:
            continue
        u, v = ids[d["room0"]], ids[d["room1"]]
        if u == v or (min(u, v), max(u, v)) in seen:
            continue
        seen.add((min(u, v), max(u, v)))
        blockable = d["openable"] or d["asset"].startswith("Door_")
        edges.append(Edge(u, v, f"door_{len(edges)}" if blockable else None, door_q if blockable else 0.0))
    areas = [_area(r["poly"]) for r in m["rooms"]]
    living = [i for i, r in enumerate(m["rooms"]) if r["type"] == "LivingRoom"]
    dock = max(living or range(len(nodes)), key=lambda i: areas[i])
    targets = []
    for typ in ("Kitchen", "Bedroom", "Bathroom", "LivingRoom"):
        for i, r in enumerate(m["rooms"]):
            if r["type"] == typ and i != dock and i not in targets and len(targets) < 3:
                targets.append(i)
                break
    house = House(name=m["source"], nodes=nodes, edges=edges, dock=dock, fetch_targets=targets)
    house.hazards = [Hazard(OBJ_HAZARD[o["type"]], o["x"], o["z"], o["type"]) for o in m["objects"]]
    house.hazards += [Hazard("wet_floor", nodes[i].x, nodes[i].y, "Bathroom")
                      for i, r in enumerate(m["rooms"]) if r["type"] == "Bathroom"]
    return house


def connected(house: House) -> bool:
    D = house.dist()
    return all(d != float("inf") for d in D[house.dock])


def build_sample(src_gz: str, n: int = 20, min_rooms: int = 5, max_rooms: int = 12, seed: int = 7) -> int:
    hs = [json.loads(line) for line in gzip.open(src_gz, "rt", encoding="utf-8")]
    cand = [(i, h) for i, h in enumerate(hs) if min_rooms <= len(h["rooms"]) <= max_rooms]
    random.Random(seed).shuffle(cand)
    out = []
    for i, h in cand:
        m = minimize(h, f"procthor_test_{i}")
        if connected(to_house(m)):
            out.append(m)
        if len(out) >= n:
            break
    ASSET.parent.mkdir(parents=True, exist_ok=True)
    ASSET.write_text(json.dumps(out))
    return len(out)


def load_heldout(door_q: float = 0.2) -> list[House]:
    if not ASSET.exists():
        return []
    return [to_house(m, door_q) for m in json.loads(ASSET.read_text())]
