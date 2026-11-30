"""Runtime LTL monitors, evaluated on every simulated trace (finite-trace semantics).

  M1  G (b > 0  or  at_dock)              never stranded
  M2  G (fall_j -> F at_j)                every fall gets a response  (pending at horizon = fail)
  M3  G (at_j_response -> F at_dock)      after a response, the robot gets back to the dock
  M4  G (patrol -> in_W)                  the shield invariant holds while patrolling
"""
from __future__ import annotations

SPECS = {
    "M1": "G(b>0 ∨ dock)",
    "M2": "G(fall_j → F at_j)",
    "M3": "G(at_j → F dock)",
    "M4": "G(patrol → s∈W)",
}


class Monitors:
    def __init__(self):
        self.violated = {k: False for k in SPECS}
        self.pending_fall = None      # room j while a fall is unanswered
        self.pending_dock = False     # reached j, not yet back at the dock

    def step(self, ev: dict) -> None:
        """ev: v, b, dock, mode ('patrol'|'response'), in_W, fall (j or None), j (current fall room)."""
        if ev["b"] <= 0 and ev["v"] != ev["dock"]:
            self.violated["M1"] = True
        if ev.get("fall") is not None:
            self.pending_fall = ev["fall"]
        if self.pending_fall is not None and ev["v"] == self.pending_fall:
            self.pending_fall = None
            self.pending_dock = True
        if self.pending_dock and ev["v"] == ev["dock"] and self.pending_fall is None:
            self.pending_dock = False
        if ev["mode"] == "patrol" and not ev["in_W"]:
            self.violated["M4"] = True

    def finish(self) -> dict:
        res = dict(self.violated)
        res["M2"] = res["M2"] or self.pending_fall is not None
        res["M3"] = res["M3"] or self.pending_dock
        return {k: (not v) for k, v in res.items()}   # True = satisfied
