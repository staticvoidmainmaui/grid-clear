"""House graph G = (V, E): room/doorway nodes in map-frame meters, door edges, one dock.

A House is the only thing the solver needs from a map. The AWS Small House is the
main (design) house; ProcTHOR houses (gridclear/houses/procthor.py) are converted to
the same structure and used as the held-out set.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field


@dataclass
class Node:
    name: str
    x: float
    y: float
    rect: tuple | None = None        # (x0, y0, x1, y1) room extent for shading, map frame
    polygon: list | None = None      # [(x, y), ...] alternative to rect (ProcTHOR rooms)


@dataclass
class Edge:
    u: int
    v: int
    door: str | None = None          # door name if this passage is a door (can be blocked)
    q: float = 0.0                   # per-step blocking probability q_e


@dataclass
class Hazard:
    kind: str                        # rug_edge | toy | cord | chair_narrowing | clutter
    x: float
    y: float
    source: str = ""                 # model / asset id it came from


@dataclass
class House:
    name: str
    nodes: list[Node]
    edges: list[Edge]
    dock: int
    hazards: list[Hazard] = field(default_factory=list)
    fetch_targets: list[int] = field(default_factory=list)
    map_image: dict | None = None    # {"path", "resolution", "origin", "width", "height"}

    # ---------- graph helpers ----------
    @property
    def n(self) -> int:
        return len(self.nodes)

    def index(self, name: str) -> int:
        return next(i for i, nd in enumerate(self.nodes) if nd.name == name)

    def neighbors(self, v: int) -> list[tuple[int, Edge]]:
        out = []
        for e in self.edges:
            if e.u == v:
                out.append((e.v, e))
            elif e.v == v:
                out.append((e.u, e))
        return out

    def dist(self) -> list[list[float]]:
        """All-pairs hop distance (BFS); inf if disconnected."""
        D = [[float("inf")] * self.n for _ in range(self.n)]
        for s in range(self.n):
            D[s][s] = 0
            dq = deque([s])
            while dq:
                a = dq.popleft()
                for b, _ in self.neighbors(a):
                    if D[s][b] == float("inf"):
                        D[s][b] = D[s][a] + 1
                        dq.append(b)
        return D

    def shortest_path(self, a: int, b: int) -> list[int]:
        prev = {a: None}
        dq = deque([a])
        while dq:
            x = dq.popleft()
            if x == b:
                break
            for y, _ in self.neighbors(x):
                if y not in prev:
                    prev[y] = x
                    dq.append(y)
        if b not in prev:
            return []
        path = [b]
        while prev[path[-1]] is not None:
            path.append(prev[path[-1]])
        return path[::-1]

    def nearest_node(self, x: float, y: float) -> int:
        """Room containing (x, y) if rects/polygons are known, else nearest node."""
        for i, nd in enumerate(self.nodes):
            if nd.rect:
                x0, y0, x1, y1 = nd.rect
                if x0 <= x <= x1 and y0 <= y <= y1:
                    return i
            if nd.polygon and _point_in_poly(x, y, nd.polygon):
                return i
        return min(range(self.n), key=lambda i: (self.nodes[i].x - x) ** 2 + (self.nodes[i].y - y) ** 2)

    def set_door_q(self, q: float, edge_q: dict | None = None) -> None:
        """Every door blocks with probability q; edge_q {"u-v": q} overrides single edges (any edge)."""
        for e in self.edges:
            if e.door:
                e.q = q
            key = f"{self.nodes[e.u].name}-{self.nodes[e.v].name}"
            if edge_q and key in edge_q:
                e.q = float(edge_q[key])

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "nodes": [{"name": nd.name, "x": nd.x, "y": nd.y, "rect": nd.rect, "polygon": nd.polygon} for nd in self.nodes],
            "edges": [{"u": e.u, "v": e.v, "door": e.door, "q": e.q} for e in self.edges],
            "dock": self.dock,
            "hazards": [{"kind": h.kind, "x": h.x, "y": h.y, "source": h.source} for h in self.hazards],
            "fetch_targets": self.fetch_targets,
        }


def _point_in_poly(x: float, y: float, poly: list) -> bool:
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi:
            inside = not inside
        j = i
    return inside
