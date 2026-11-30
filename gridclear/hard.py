"""Hard tier: probability-1 fall response.

Instructor comment 1: staying inside a safe set W does NOT by itself make the robot reach
the fall room with probability 1 -- that is a reachability objective. So the hard tier is
now two pieces:

  1. R_j = almost-sure attractor (Lecture 13/15 nested fixed point) of the response MDP for
     fall room j: states from which some strategy reaches j and then the dock with prob. 1.
  2. W   = greatest fixed point of { s in  /\\_j R_j : exists a, Post(s, a) subset of W }
     on the patrol MDP. W is the invariant that keeps every response *available*; the
     shield keeps the robot in W.
  When a fall happens the robot switches to the response MDP and plays the attractor
  strategy (rank-decreasing witness actions, refined by the stochastic-shortest-path
  choice in soft.py). That switch is what delivers probability-1 reachability.
"""
from __future__ import annotations

from .mdp import Params, PatrolMDP, ResponseMDP
from .house import House


def almost_sure_attr(states, actions, succ, target):
    """Nested fixed point (ported from assignment 8, almost_sure_attr).

    outer: Y shrinks from all states; inner: X grows from target via
    APre(X, Y) = { s in Y \\ X : exists a, Post(s,a) meets X and Post(s,a) subset of Y }.
    Returns (ASW, rank, witness): rank[s] = inner layer index (0 = target),
    witness[s] = an action that makes progress while staying inside the region.
    """
    target = set(target)
    Y = set(states)
    while True:
        X = set(target & Y)
        rank = {s: 0 for s in X}
        witness = {}
        layer = 0
        while True:
            layer += 1
            new = {}
            for s in Y - X:
                for a in actions(s):
                    post = succ(s, a)
                    if post <= Y and post & X:
                        new[s] = a
                        break
            if not new:
                break
            for s, a in new.items():
                rank[s] = layer
                witness[s] = a
            X |= set(new)
        if X == Y:
            return X, rank, witness
        Y = X


class ResponseSolution:
    """Everything about one fall room j."""

    def __init__(self, house: House, P: Params, j: int):
        self.mdp = ResponseMDP(house, P, j)
        m = self.mdp
        succ = lambda s, a: {s2 for s2, _ in m.T(s, a)}
        self.asw, self.rank, self.witness = almost_sure_attr(m.states, m.actions, succ, m.target)
        # allowed actions inside ASW: never leave the almost-sure region
        self.allowed = {s: [a for a in m.actions(s) if succ(s, a) <= self.asw] for s in self.asw}

    def can_respond(self, v: int, b: int) -> bool:
        return self.mdp.start_state(v, b) in self.asw


def solve_hard(house: House, P: Params, prior: list[float], patrol: PatrolMDP | None = None):
    """Returns dict with per-room ResponseSolution, W (patrol states), shield."""
    responses = {j: ResponseSolution(house, P, j) for j in range(house.n) if prior[j] > 0}
    patrol = patrol or PatrolMDP(house, P)

    W = {s for s in patrol.states if all(r.can_respond(s[0], s[1]) for r in responses.values())}
    while True:   # greatest fixed point: keep s if some action keeps every successor in W
        keep = {s for s in W if any(patrol.post(s, a) <= W for a in patrol.actions(s))}
        if keep == W:
            break
        W = keep
    shield = {s: [a for a in patrol.actions(s) if patrol.post(s, a) <= W] for s in W}
    return {"responses": responses, "W": W, "shield": shield, "patrol": patrol}


def min_battery_in_W(house: House, P: Params, W: set) -> list[int | None]:
    """Fix 2 figure A: per room, the least battery level b with (v, b, rho=0) in W."""
    out = []
    for v in range(house.n):
        bs = [b for b in range(P.B + 1) if (v, b, 0) in W]
        out.append(min(bs) if bs else None)
    return out
