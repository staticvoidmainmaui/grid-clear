"""#6 repro: force the policy's first door shut for 10 steps at the start of every response.

blocked_cost 0: a blocked try is free, so the robot waits at the door and is delayed, never stranded
(the eventual-response guarantee). blocked_cost 1: W is empty, every blocked try drains battery, and a
forced block is an adversary outside the model (L4), so strandings are expected and only reported.
"""
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gridclear.houses import aws_small_house as aws  # noqa: E402
from gridclear.mdp import Params  # noqa: E402
from gridclear.scenarios import GraphMover  # noqa: E402
from gridclear.solve import solve  # noqa: E402

BLOCK = 10


def forced_block_strandings(blocked_cost: int, seed: int = 0) -> tuple[int, int]:
    P = Params(B=10, kappa=2, blocked_cost=blocked_cost)
    S = solve(aws.build(P.q), P)
    house, rng = S["house"], random.Random(seed)
    mover = GraphMover(house, P, rng)
    if S["W"]:
        starts = sorted({(v, b) for v, b, _ in S["W"]})
    else:
        starts = [(v, b) for v in range(house.n) for b in range(1, P.B + 1)]
    n = stranded = 0
    for j, sol in S["responses"].items():
        pol = S["response_policy"][j]
        for v, b in starts:
            rs = sol.mdp.start_state(v, b)
            if rs in sol.mdp.target:
                continue
            a0 = pol.get(rs, v)
            edge = next((i for i, e in enumerate(house.edges) if {e.u, e.v} == {v, a0}), None)
            if edge is None or not house.edges[edge].door:
                continue                          # first move is not through a door: nothing to block
            n += 1
            for t in range(300):
                if rs in sol.mdp.target:
                    break
                vv, bb, ph = rs
                forced = {edge} if t < BLOCK else set()
                v2, b2, _ = mover.move(vv, bb, pol.get(rs, vv), P.recharge_during_response, forced)
                rs = (v2, b2, 1 if (ph == 1 or v2 == j) else 0)
                if b2 <= 0 and v2 != house.dock:
                    stranded += 1
                    break
    return stranded, n


def test_forced_block_free_waiting_never_strands():
    stranded, n = forced_block_strandings(0)
    assert n > 100
    assert stranded == 0, f"{stranded}/{n} starts stranded with blocked_cost 0"


def test_forced_block_with_cost_is_outside_the_model():
    stranded, n = forced_block_strandings(1)
    print(f"blocked_cost 1: {stranded}/{n} starts stranded under a forced {BLOCK}-step block (L4)")
    assert n > 0
