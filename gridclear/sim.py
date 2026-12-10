"""Custom graph simulator (instructor comment 2: GAMMS does not fit indoor maps).

Four policies:
  dock_wait     wait at the dock, respond to falls (attractor/SSP response)
  greedy        chase fetches by shortest path, ignore battery, respond by shortest path
  shield_blind  shielded patrol, risk-blind reward (scenario a, lam = 0)
  shield_aware  shielded patrol, risk-aware reward (scenario b, lam > 0, readiness mu > 0)
"""
from __future__ import annotations

import math
import random
import statistics as st

from .monitors import Monitors
from .solve import patrol_fallback

POLICIES = ["dock_wait", "greedy", "shield_blind", "shield_aware"]


def _sample(rng, dist):
    x, acc = rng.random(), 0.0
    for item in dist:
        acc += item[1]
        if x <= acc:
            return item
    return dist[-1]


def _toward(house, v, goal):
    path = house.shortest_path(v, goal)
    return path[1] if len(path) > 1 else v


def run_episode(S: dict, policy: str, steps: int = 300, rng=None, start=None, trace=False, true_prior=None):
    """One episode. true_prior: distribution falls are actually drawn from (default: the planner's prior)."""
    rng = rng or random.Random()
    house, P = S["house"], S["params"]
    patrol, W = S["patrol_mdp"], S["W"]
    pi, dock = (true_prior or S["prior"]), house.dock
    s = start or (dock, P.B, 0)
    mode, j, rs = "patrol", None, None
    mon = Monitors()
    m = dict(fetches=0, risk_avoided=0.0, falls=0, responses=[], stranded=False, outside_W_steps=0,
             falls_in_recovery=0, stranded_in_recovery=False)
    resp_from_recovery = False    # the open response started while recharging outside W (recovery gap)
    t_fall = None
    recovering = False            # after a response: recharge at the dock until back inside W
    log = []
    t = 0
    while t < steps or mode == "response":   # finish an open response past the horizon
        if t > steps + 200:
            break
        fall = None
        if mode == "patrol":
            v, b, rho = s
            in_W = s in W
            if recovering and in_W:
                recovering = False
            if policy == "dock_wait":
                a = v if v == dock else _toward(house, v, dock)
            elif policy == "greedy":
                if rho > 0:
                    a = _toward(house, v, house.fetch_targets[rho - 1])
                elif b <= 2:
                    a = _toward(house, v, dock)
                else:
                    a = v
            else:
                pol = S["patrol_blind"] if policy == "shield_blind" else S["patrol_aware"]
                a = pol[s] if in_W else patrol_fallback(house, s)
            if a not in patrol.actions(s):
                a = v
            s2, _, r = _sample(rng, patrol.T(s, a))
            if rho > 0 and s2[2] != rho:          # request served
                m["fetches"] += 1
                m["risk_avoided"] += S["risk_bonus"][rho - 1] / 100
            if not in_W and not recovering:
                m["outside_W_steps"] += 1
            s = s2
            if t < steps and rng.random() < P.p_u:   # a fall happens at the new state
                j = _sample(rng, list(enumerate(pi)))[0]
                fall, mode, t_fall = j, "response", t
                m["falls"] += 1
                m["falls_in_recovery"] += recovering
                resp_from_recovery = recovering
                rs = S["responses"][j].mdp.start_state(s[0], s[1])
                if rs[2] == 1:
                    m["responses"].append(0)
            mon.step(dict(v=s[0], b=s[1], dock=dock, mode="recovery" if recovering else "patrol",
                          in_W=in_W, fall=fall))
        else:
            v, b, ph = rs
            sol = S["responses"][j]
            if policy == "greedy":
                a = _toward(house, v, j if ph == 0 else dock)
            else:
                a = S["response_policy"][j].get(rs, v)
            if a not in sol.mdp.actions(rs):
                a = v
            rs2, _ = _sample(rng, sol.mdp.T(rs, a))
            if ph == 0 and rs2[2] == 1:
                m["responses"].append(t - t_fall + 1)
            rs = rs2
            mon.step(dict(v=rs[0], b=rs[1], dock=dock, mode="response", in_W=True, fall=None))
            if rs in sol.mdp.target:
                mode = "patrol"
                s = (rs[0], rs[1], s[2])
                recovering = s not in W
        cur_v, cur_b = (s[0], s[1]) if mode == "patrol" else (rs[0], rs[1])
        if trace:
            log.append(dict(t=t, mode="recovery" if (mode == "patrol" and recovering) else mode,
                            v=cur_v, b=cur_b, j=j, fall=fall))
        t += 1
        if cur_b <= 0 and cur_v != dock:
            m["stranded"] = True
            m["stranded_in_recovery"] = mode == "response" and resp_from_recovery
            break
    m["monitors"] = mon.finish()
    if trace:
        m["trace"] = log
    return m


def resp_stats(resp: list[int]) -> dict:
    """Response-time distribution summary: mean, SD, 95% CI half-width (normal approx.), p50, p95, max."""
    if not resp:
        return dict(resp_mean=None, resp_sd=None, resp_ci95=None, resp_p50=None, resp_p95=None, resp_max=None)
    xs = sorted(resp)
    pct = lambda q: xs[min(len(xs) - 1, math.ceil(q * len(xs)) - 1)]   # nearest-rank percentile
    sd = st.stdev(xs) if len(xs) > 1 else 0.0
    return dict(resp_mean=round(st.mean(xs), 2), resp_sd=round(sd, 2),
                resp_ci95=round(1.96 * sd / math.sqrt(len(xs)), 2),
                resp_p50=pct(0.50), resp_p95=pct(0.95), resp_max=xs[-1])


def evaluate(S: dict, episodes: int = 200, steps: int = 300, seed: int = 0, policies=POLICIES,
             true_prior=None, keep_lists: bool = False) -> list[dict]:
    rows = []
    for policy in policies:
        rng = random.Random(seed)
        eps = [run_episode(S, policy, steps, rng, true_prior=true_prior) for _ in range(episodes)]
        resp = [x for e in eps for x in e["responses"]]
        falls = sum(e["falls"] for e in eps)
        rs = resp_stats(resp)
        rows.append(dict(
            policy=policy,
            stranded_episodes=sum(e["stranded"] for e in eps),
            stranded_in_recovery=sum(e["stranded_in_recovery"] for e in eps),
            monitor_violations=sum(not all(e["monitors"].values()) for e in eps),
            falls=falls,
            unanswered_falls=falls - len(resp),
            **rs,
            fetches=sum(e["fetches"] for e in eps),
            risk_avoided=round(sum(e["risk_avoided"] for e in eps), 3),
            outside_W_steps=sum(e["outside_W_steps"] for e in eps),
            falls_in_recovery=sum(e["falls_in_recovery"] for e in eps),
        ))
        if keep_lists:
            rows[-1]["responses"] = resp
    return rows
