"""Fix 1: MaxSat fallback outside the almost-sure region.

Outside R_j no strategy reaches the fall room (then the dock) with probability 1. Instead
of an absorbing penalty state, the robot maximizes Pr(reach j, then dock) by value
iteration with gamma = 1 (target value 1, stranded value 0). gamma = 1 matters:
discounting prefers fast-but-risky actions (worksheet state 2: V^a = 0.3 < V^b = 0.4, but a
discounted solver picks a).
"""
from __future__ import annotations

from .hard import ResponseSolution


def maxsat(sol: ResponseSolution, tol: float = 1e-10, max_sweeps: int = 5000):
    m = sol.mdp
    V = {s: (1.0 if s in sol.asw else 0.0) for s in m.states}
    for _ in range(max_sweeps):
        delta = 0.0
        for s in m.states:
            if s in sol.asw:
                continue
            best = max(sum(p * V[s2] for s2, p in m.T(s, a)) for a in m.actions(s))
            delta = max(delta, abs(best - V[s]))
            V[s] = best
        if delta < tol:
            break
    policy = {}
    for s in m.states:
        if s in sol.asw:
            continue
        qs = [(sum(p * V[s2] for s2, p in m.T(s, a)), a) for a in m.actions(s)]
        best = max(q for q, _ in qs)
        # among maximizers prefer a move over 'stay' so the robot does not idle at 0 progress
        cands = [a for q, a in qs if q >= best - 1e-12]
        policy[s] = next((a for a in cands if a != s[0]), cands[0])
    return V, policy
