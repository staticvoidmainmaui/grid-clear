import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gridclear.houses import aws_small_house as aws, procthor  # noqa: E402
from gridclear.mdp import Params  # noqa: E402
from gridclear.sim import run_episode  # noqa: E402
from gridclear.solve import solve  # noqa: E402

P = Params(B=10, kappa=2)
S = solve(aws.build(P.q), P)


def test_state_count_in_suggested_range():
    assert 100 <= S["n_patrol_states"] <= 500


def test_nodes_on_free_cells():
    img, meta = aws.load_map()
    for nd in aws.build().nodes:
        r, c = aws.world_to_pixel(nd.x, nd.y, meta)
        assert img[r, c] == 254, nd.name


def test_transitions_sum_to_one():
    m = S["patrol_mdp"]
    for s in m.states[:200]:
        for a in m.actions(s):
            assert abs(sum(p for _, p, _ in m.T(s, a)) - 1) < 1e-9
    for sol in S["responses"].values():
        for s in sol.mdp.states:
            for a in sol.mdp.actions(s):
                assert abs(sum(p for _, p in sol.mdp.T(s, a)) - 1) < 1e-9


def test_W_nonempty_and_empty_for_small_B():
    assert S["W"]
    assert not solve(aws.build(), Params(B=3), with_policies=False)["W"]


def test_W_inside_every_R_j():
    for v, b, _ in S["W"]:
        for sol in S["responses"].values():
            assert sol.can_respond(v, b)


def test_shield_keeps_W():
    m = S["patrol_mdp"]
    for s, acts in S["shield"].items():
        assert acts
        for a in acts:
            assert m.post(s, a) <= S["W"]


def test_maxsat_one_inside_lt_one_outside():
    for j, sol in S["responses"].items():
        V = S["response_maxsat"][j]
        for s in sol.asw:
            assert V[s] == 1.0
        assert any(V[s] < 1 for s in sol.mdp.states if s not in sol.asw)


def test_response_reaches_with_prob_one_empirically():
    rng = random.Random(1)
    for j, sol in S["responses"].items():
        pol = S["response_policy"][j]
        starts = [s for s in sol.asw if s[2] == 0][:20]
        for s0 in starts:
            for _ in range(50):
                s = s0
                for _ in range(500):
                    if s in sol.mdp.target:
                        break
                    outs = sol.mdp.T(s, pol[s])
                    x, acc = rng.random(), 0
                    for s2, p in outs:
                        acc += p
                        if x <= acc:
                            break
                    s = s2
                assert s in sol.mdp.target


def test_shielded_sim_never_stranded():
    rng = random.Random(0)
    for _ in range(50):
        m = run_episode(S, "shield_aware", 300, rng)
        assert not m["stranded"] and all(m["monitors"].values())


def test_procthor_heldout_loads():
    hs = procthor.load_heldout()
    assert len(hs) >= 3
    for h in hs:
        assert procthor.connected(h)
