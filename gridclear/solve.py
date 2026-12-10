"""One call that builds and solves everything for a (house, params) pair."""
from __future__ import annotations

import time
from dataclasses import replace

from . import prior as prior_mod
from .hard import min_battery_in_W, solve_hard
from .house import House
from .maxsat import maxsat
from .mdp import Params, PatrolMDP
from .soft import patrol_vi, response_ssp


def resident_home(house: House) -> int:
    return next((i for i, nd in enumerate(house.nodes) if "living" in nd.name.lower()), house.dock)


def solve(house: House, P: Params, risk_aware_lam: float = 1.0, risk_aware_mu: float = 0.05,
          with_policies: bool = True) -> dict:
    t0 = time.perf_counter()
    house.set_door_q(P.q, P.edge_q)
    pi = prior_mod.fall_prior(house)
    D = house.dist()
    maxd = max(max(d for d in row if d != float("inf")) for row in D) or 1
    readiness = [sum(pi[j] * D[v][j] for j in range(house.n)) / maxd for v in range(house.n)]
    home = resident_home(house)
    risk_bonus = [prior_mod.route_risk(house, home, k) * 100 for k in house.fetch_targets]

    blind = PatrolMDP(house, replace(P, lam=0.0, mu=0.0), risk_bonus, readiness)
    hard = solve_hard(house, P, pi, blind)
    out = {
        "house": house, "params": P, "prior": pi, "dist": D, "readiness": readiness,
        "risk_bonus": risk_bonus, "resident_home": home,
        "W": hard["W"], "shield": hard["shield"], "responses": hard["responses"],
        "min_battery": min_battery_in_W(house, P, hard["W"]),
        "n_patrol_states": len(blind.states),
        "n_response_states": len(next(iter(hard["responses"].values())).mdp.states) if hard["responses"] else 0,
    }
    if not with_policies:
        out["solve_seconds"] = time.perf_counter() - t0
        return out

    # response policies: SSP inside R_j, MaxSat (Fix 1) outside
    resp_policy, resp_maxsat, resp_steps = {}, {}, {}
    for j, sol in hard["responses"].items():
        E, pol_in = response_ssp(sol)
        V, pol_out = maxsat(sol)
        resp_policy[j] = {**pol_out, **pol_in}
        resp_maxsat[j] = V
        resp_steps[j] = E
    out.update(response_policy=resp_policy, response_maxsat=resp_maxsat, response_steps=resp_steps)

    # patrol policies over the shield (risk-blind lam=mu=0, risk-aware lam, mu > 0)
    _, pol_blind = patrol_vi(blind, hard["shield"])
    aware = PatrolMDP(house, replace(P, lam=risk_aware_lam, mu=risk_aware_mu), risk_bonus, readiness)
    _, pol_aware = patrol_vi(aware, hard["shield"])
    out.update(patrol_blind=pol_blind, patrol_aware=pol_aware, patrol_mdp=blind)
    out["solve_seconds"] = time.perf_counter() - t0
    return out


def patrol_fallback(house: House, s: tuple) -> int:
    """Outside W (no shield available): head to the dock and recharge -- this maximizes the
    MaxSat value for every fall room at once in our model."""
    v = s[0]
    if v == house.dock:
        return v
    path = house.shortest_path(v, house.dock)
    return path[1] if len(path) > 1 else v
