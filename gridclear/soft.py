"""Soft tier (Lecture 15 style: almost-sure objective first, reward second).

* Response mode: among the actions that keep the robot inside the almost-sure region R_j,
  pick the one minimizing expected steps to (j, then dock). This is a stochastic shortest
  path with cost 1 per step, so the optimal policy is proper: finite expected time, hence
  the target is reached with probability 1.
* Patrol mode: discounted value iteration for routine reward, over shielded actions only.
  Falls end the patrol episode, so the effective discount is gamma * (1 - p_u).
  lam > 0 (scenario b) adds lam * resident-risk-avoided to each fetch; mu > 0 adds a
  readiness penalty on the prior-weighted distance to the fall room (risk-aware patrol).
"""
from __future__ import annotations

from .hard import ResponseSolution
from .mdp import PatrolMDP


def response_ssp(sol: ResponseSolution, tol: float = 1e-9, max_sweeps: int = 10000):
    m = sol.mdp
    E = {s: 0.0 for s in sol.asw}
    for _ in range(max_sweeps):
        delta = 0.0
        for s in sol.asw:
            if s in m.target:
                continue
            best = min(1.0 + sum(p * E[s2] for s2, p in m.T(s, a)) for a in sol.allowed[s])
            delta = max(delta, abs(best - E[s]))
            E[s] = best
        if delta < tol:
            break
    policy = {}
    for s in sol.asw:
        if s in m.target:
            policy[s] = s[0]
            continue
        qs = [(1.0 + sum(p * E[s2] for s2, p in m.T(s, a)), a) for a in sol.allowed[s]]
        best = min(q for q, _ in qs)
        cands = [a for q, a in qs if q <= best + 1e-9]
        # tie-break toward the attractor witness (guaranteed progress)
        w = sol.witness.get(s)
        policy[s] = w if w in cands else cands[0]
    return E, policy


def patrol_vi(mdp: PatrolMDP, shield: dict, tol: float = 1e-8, max_sweeps: int = 5000):
    P = mdp.P
    g = P.gamma * (1.0 - P.p_u)
    S = list(shield)
    V = {s: 0.0 for s in S}
    q = lambda s, a: sum(p * (r + g * V[s2]) for s2, p, r in mdp.T(s, a))
    for _ in range(max_sweeps):
        delta = 0.0
        for s in S:
            best = max(q(s, a) for a in shield[s])
            delta = max(delta, abs(best - V[s]))
            V[s] = best
        if delta < tol:
            break
    policy = {s: max(shield[s], key=lambda a: q(s, a)) for s in S}
    return V, policy
