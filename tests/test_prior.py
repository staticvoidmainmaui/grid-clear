import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gridclear import prior  # noqa: E402
from gridclear.houses import aws_small_house as aws  # noqa: E402
from gridclear.mdp import Params  # noqa: E402
from gridclear.solve import solve  # noqa: E402


def test_contact_prob_matches_homeclear_table():
    for h, p in zip(prior.HEIGHT_M, prior.P_PER_STRIDE):
        assert abs(prior.contact_prob(h) - p) < 1e-12
    assert prior.contact_prob(-1) == 0
    assert prior.contact_prob(1.0) == prior.P_PER_STRIDE[-1]
    assert abs(prior.contact_prob(0.01, lit=False) - 1.5 * 0.00168) < 1e-12


def test_prior_is_a_distribution_over_all_rooms():
    pi = prior.fall_prior(aws.build())
    assert abs(sum(pi) - 1) < 1e-9
    assert min(pi) > 0


def test_top_rooms_unchanged():
    h = aws.build()
    pi = prior.fall_prior(h)
    top = [h.nodes[i].name for i in sorted(range(h.n), key=lambda i: -pi[i])[:4]]
    assert top == ["bedroom", "gym", "living", "dining"]


def test_W_and_min_battery_unchanged_by_prior_values():
    S = solve(aws.build(0.2), Params(B=10, kappa=2), with_policies=False)
    assert len(S["W"]) == 204
    assert S["min_battery"] == [6, 6, 5, 4, 5, 5, 5, 6, 6]


def test_tails_modes_and_stats():
    from gridclear.sim import evaluate, resp_stats
    from gridclear.tails import MODES, true_prior
    pi = prior.fall_prior(aws.build())
    for m in MODES:
        tp = true_prior(pi, m)
        assert abs(sum(tp) - 1) < 1e-9 and sorted(tp) == sorted(pi) or m == "uniform"
    inv = true_prior(pi, "inverted")
    assert max(range(len(pi)), key=lambda i: inv[i]) == min(range(len(pi)), key=lambda i: pi[i])
    st = resp_stats([1, 2, 3, 4, 100])
    assert st["resp_p50"] == 3 and st["resp_max"] == 100 and st["resp_p95"] <= st["resp_max"]
    S = solve(aws.build(0.2), Params(B=10, kappa=2))
    a = evaluate(S, 20, 100, policies=["shield_aware"])
    b = evaluate(S, 20, 100, policies=["shield_aware"], true_prior=true_prior(S["prior"], "correct"))
    assert a == b
