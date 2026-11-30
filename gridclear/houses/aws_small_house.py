"""AWS RoboMaker Small House World (MIT-0) -> House graph.

Map: assets/aws_small_house/map.pgm + map.yaml, copied from
https://github.com/aws-robotics/aws-robomaker-small-house-world (branch ros2,
maps/turtlebot3_waffle_pi/). 500x500 px at 0.05 m/px, origin (-12.5, -12.5).
This map replaces the SLAM step: Nav2 can load it directly (see ros/README.md).

Node coordinates were placed by hand over the occupancy grid (tests check each one
sits on a free cell). Hazards are furniture models from worlds/small_house.world,
mapped to HomeClear hazard kinds.
"""
from __future__ import annotations

import re
from pathlib import Path

import numpy as np

from ..house import Edge, Hazard, House, Node

ASSET_DIR = Path(__file__).resolve().parents[2] / "assets" / "aws_small_house"

# name, x, y, room extent (x0, y0, x1, y1) in map frame (meters)
NODES = [
    ("bedroom",  -6.0,  0.0, (-9.4, -1.5, -2.5,  3.0)),
    ("study",    -6.0, -3.3, (-9.4, -5.5, -2.5, -1.5)),
    ("hall_w",   -3.2, -1.2, None),                      # doorway junction node
    ("living",   -1.0,  0.5, (-2.5, -3.2,  4.7,  2.6)),
    ("gym",       1.5,  3.6, (-2.4,  2.6,  4.7,  5.5)),
    ("tv",        1.0, -4.3, (-2.5, -5.5,  4.7, -3.2)),
    ("dining",    6.0, -1.0, ( 4.7, -1.8,  9.4,  3.1)),
    ("kitchen",   7.5, -3.0, ( 7.0, -5.5,  9.4, -1.8)),
    ("entry",     5.8, -4.3, ( 4.7, -5.5,  7.0, -1.8)),
]

# u, v, door name (None = open passage, never blocked)
EDGES = [
    ("bedroom", "hall_w", "bedroom_door"),
    ("study", "hall_w", "study_door"),
    ("hall_w", "living", "hall_arch"),
    ("living", "gym", None),
    ("living", "tv", None),
    ("living", "dining", "dining_door"),
    ("tv", "entry", None),
    ("dining", "kitchen", None),
    ("dining", "entry", "entry_door"),
    ("entry", "kitchen", None),
]

DOCK = "living"
FETCH_TARGETS = ["kitchen", "bedroom", "entry"]

# HomeClear hazard kinds for furniture in worlds/small_house.world (model -> kind)
HAZARD_KIND = {
    "Carpet_01": "rug_edge",
    "Ball_01": "toy",
    "Dumbbell_01": "clutter",
    "FitnessEquipment_01": "clutter",
    "ChairA_01": "chair_narrowing",
    "ChairD_01": "chair_narrowing",
    "TVCabinet_01": "cord",
    "ReadingDesk_01": "cord",
    "Trash_01": "clutter",
    "ShoeRack_01": "clutter",
}

# Furniture poses (x, y) copied from worlds/small_house.world (ros2 branch)
WORLD_MODELS = [
    ("Carpet_01", 0.79, -1.11), ("Carpet_01", 2.85, 3.45),
    ("Ball_01", -3.67, -0.49), ("Ball_01", -6.95, -4.22), ("Ball_01", 3.30, 4.23),
    ("Dumbbell_01", 2.51, 2.72), ("FitnessEquipment_01", 3.48, 3.17),
    ("ChairA_01", -8.27, 1.92), ("ChairD_01", -8.27, -4.50),
    ("ChairD_01", -1.38, 4.10), ("ChairD_01", 0.33, 4.10),
    ("ChairA_01", 6.07, 1.68), ("ChairA_01", 6.26, 0.22), ("ChairA_01", 7.00, 1.67), ("ChairA_01", 7.12, 0.21),
    ("TVCabinet_01", 0.62, -5.11), ("ReadingDesk_01", -8.99, 2.06),
    ("Trash_01", -8.70, 1.00), ("Trash_01", 2.36, -0.80),
    ("ShoeRack_01", 4.30, -5.17),
]


def load_map() -> tuple[np.ndarray, dict]:
    """Read map.pgm/map.yaml without ROS. Returns (img[H, W] uint8, meta)."""
    meta = {}
    for line in (ASSET_DIR / "map.yaml").read_text().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    meta["resolution"] = float(meta["resolution"])
    meta["origin"] = [float(t) for t in re.findall(r"-?\d+\.?\d*", meta["origin"])]
    raw = (ASSET_DIR / meta["image"]).read_bytes()
    tokens, pos = [], 0
    tok = re.compile(rb"(#[^\n]*\n)|(\S+)")
    while len(tokens) < 4:
        m = tok.search(raw, pos)
        pos = m.end()
        if m.group(2):
            tokens.append(m.group(2))
    w, h = int(tokens[1]), int(tokens[2])
    img = np.frombuffer(raw[pos + 1: pos + 1 + w * h], dtype=np.uint8).reshape(h, w)
    meta["width"], meta["height"] = w, h
    return img, meta


def world_to_pixel(x: float, y: float, meta: dict) -> tuple[int, int]:
    """Map-frame meters -> (row, col) in the PGM (row 0 is the top)."""
    res, (ox, oy) = meta["resolution"], meta["origin"][:2]
    col = int((x - ox) / res)
    row = meta["height"] - 1 - int((y - oy) / res)
    return row, col


def build(door_q: float = 0.2) -> House:
    nodes = [Node(n, x, y, rect) for n, x, y, rect in NODES]
    idx = {nd.name: i for i, nd in enumerate(nodes)}
    edges = [Edge(idx[a], idx[b], door, door_q if door else 0.0) for a, b, door in EDGES]
    house = House(
        name="aws_small_house",
        nodes=nodes,
        edges=edges,
        dock=idx[DOCK],
        fetch_targets=[idx[t] for t in FETCH_TARGETS],
        map_image={"path": "assets/aws_small_house/map.pgm", "resolution": 0.05, "origin": [-12.5, -12.5]},
    )
    house.hazards = [Hazard(HAZARD_KIND[m], x, y, m) for m, x, y in WORLD_MODELS]
    return house
