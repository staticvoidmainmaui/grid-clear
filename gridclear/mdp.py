"""The two MDPs the robot switches between.

Patrol MDP   s = (v, b, rho)     v room, b battery in 0..B, rho = 0 (no request) or k+1
                                 (fetch request for fetch_targets[k]).
Response MDP s = (v, b, phase)   one per fall room j; phase 0 = going to j, 1 = going to dock.

Dynamics (shared):
  * action = target node u (a neighbor = move, u == v = stay)
  * move through edge e: succeeds w.p. 1 - q_e  -> (u, b - 1)
                         blocked  w.p. q_e      -> (v, b - blocked_cost)
    moves need b >= 1 (and b >= blocked_cost so the blocked outcome is defined)
  * stay: at the dock b -> min(B, b + kappa), elsewhere b unchanged (idling is free)
  * b = 0 away from the dock: only 'stay' is possible -> the robot is stranded forever.
Falls arrive with probability p_u per patrol step; the fall room j ~ pi (HomeClear prior).
Fetch requests arrive with probability p_r when none is pending, target uniform.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .house import House


@dataclass
class Params:
    B: int = 10                # battery capacity
    kappa: int = 2             # recharge per step at the dock
    p_u: float = 0.02          # fall (urgent request) probability per step
    p_r: float = 0.15          # routine fetch request probability per step (when idle)
    q: float = 0.2             # door blocking probability per step (every door)
    blocked_cost: int = 0      # battery lost on a blocked move attempt (0 or 1)
    gamma: float = 0.95        # discount of the soft tier
    lam: float = 0.0           # scenario (b): weight on resident risk avoided by a fetch
    mu: float = 0.0            # risk-aware readiness: penalty on expected distance to the fall room
    fetch_reward: float = 1.0
    recharge_during_response: bool = False   # may the robot top up at the dock before reaching j?
    edge_q: dict = field(default_factory=dict)   # per-edge override {"u-v": q} (Nav2-calibrated preset)

    def to_dict(self) -> dict:
        return asdict(self)


def actions(house: House, v: int, b: int, P: Params) -> list[int]:
    acts = [v]
    if b >= 1 and b >= P.blocked_cost:
        acts += [u for u, _ in house.neighbors(v)]
    return acts


def move_outcomes(house: House, v: int, b: int, a: int, P: Params, recharge: bool = True) -> list[tuple[int, int, float]]:
    """[(v', b', prob)] for the robot part of the state."""
    if a == v:
        nb = min(P.B, b + P.kappa) if (v == house.dock and recharge) else b
        return [(v, nb, 1.0)]
    e = next(e for u, e in house.neighbors(v) if u == a)
    out = [(a, b - 1, 1.0 - e.q)]
    if e.q > 0:
        out.append((v, b - P.blocked_cost, e.q))
    return [o for o in out if o[2] > 0]


# ------------------------------------------------------------------ patrol MDP
class PatrolMDP:
    def __init__(self, house: House, P: Params, risk_bonus: list[float] | None = None,
                 readiness: list[float] | None = None):
        self.house, self.P = house, P
        self.K = len(house.fetch_targets)
        self.states = [(v, b, r) for v in range(house.n) for b in range(P.B + 1) for r in range(self.K + 1)]
        self.risk_bonus = risk_bonus or [0.0] * self.K       # route risk avoided per fetch target
        self.readiness = readiness or [0.0] * house.n        # expected distance to the fall room from v
        self._T = {}

    def actions(self, s):
        v, b, _ = s
        return actions(self.house, v, b, self.P)

    def T(self, s, a) -> list[tuple[tuple, float, float]]:
        """[(s', prob, reward)]"""
        key = (s, a)
        if key in self._T:
            return self._T[key]
        v, b, rho = s
        P, out = self.P, {}
        for v2, b2, p in move_outcomes(self.house, v, b, a, P):
            rew = -P.mu * self.readiness[v2]
            rho_mid = rho
            if rho > 0 and v2 == self.house.fetch_targets[rho - 1]:
                rew += P.fetch_reward + P.lam * self.risk_bonus[rho - 1]
                rho_mid = 0
            if rho_mid == 0:
                nxt = [(0, 1.0 - P.p_r)] + [(k + 1, P.p_r / self.K) for k in range(self.K)]
            else:
                nxt = [(rho_mid, 1.0)]
            for r2, pr in nxt:
                if p * pr > 0:
                    s2 = (v2, b2, r2)
                    pp, rr = out.get(s2, (0.0, 0.0))
                    out[s2] = (pp + p * pr, rr + p * pr * rew)
        res = [(s2, pp, rr / pp) for s2, (pp, rr) in out.items()]
        self._T[key] = res
        return res

    def post(self, s, a) -> set:
        return {s2 for s2, _, _ in self.T(s, a)}


# ---------------------------------------------------------------- response MDP
class ResponseMDP:
    """Reach fall room j, then the dock, without being stranded. Target = (dock, *, 1)."""

    def __init__(self, house: House, P: Params, j: int):
        self.house, self.P, self.j = house, P, j
        self.states = [(v, b, ph) for v in range(house.n) for b in range(P.B + 1) for ph in (0, 1)]
        self.target = {s for s in self.states if s[2] == 1 and s[0] == house.dock}
        self._T = {}

    def start_state(self, v: int, b: int) -> tuple:
        return (v, b, 1 if v == self.j else 0)

    def actions(self, s):
        v, b, _ = s
        return actions(self.house, v, b, self.P)

    def T(self, s, a) -> list[tuple[tuple, float]]:
        key = (s, a)
        if key in self._T:
            return self._T[key]
        v, b, ph = s
        out = []
        for v2, b2, p in move_outcomes(self.house, v, b, a, self.P, recharge=self.P.recharge_during_response):
            ph2 = 1 if (ph == 1 or v2 == self.j) else 0
            out.append(((v2, b2, ph2), p))
        self._T[key] = out
        return out
