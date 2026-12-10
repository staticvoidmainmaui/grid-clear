"""#10 design checks that run without ROS (the Nav2 backend itself needs Ubuntu 22.04 + Humble)."""
import csv
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gridclear import scenarios, waypoints  # noqa: E402
from gridclear.houses import aws_small_house as aws  # noqa: E402
from gridclear.mdp import Params  # noqa: E402
from gridclear.sim import evaluate  # noqa: E402
from gridclear.solve import solve  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def test_waypoints_have_clearance_and_export():
    rows = waypoints.check()
    assert all(r["ok"] for r in rows), [r for r in rows if not r["ok"]]
    text = waypoints.export(path=ROOT / "out" / "_waypoints_test.yaml").read_text()
    assert all(f"  {nd.name}:" in text for nd in aws.build().nodes)
    (ROOT / "out" / "_waypoints_test.yaml").unlink()


class FlakyMover(scenarios.GraphMover):
    """Stands in for Nav2: some successful hops fail for real and are treated as 'blocked' (no battery
    when blocked_cost = 0, robot stays put), exactly like backend_nav2.Nav2Mover does with nav2_fail."""
    name = "flaky"

    def __init__(self, house, P, rng, fail=0.3):
        super().__init__(house, P, rng)
        self.fail_rng, self.fail, self.fails = random.Random(99), fail, 0

    def move(self, v, b, a, recharge, forced_block):
        v2, b2, out = super().move(v, b, a, recharge, forced_block)
        if out == "moved" and self.fail_rng.random() < self.fail:
            self.fails += 1
            return v, b - self.P.blocked_cost, "blocked"
        return v2, b2, out


def test_demo_presets_survive_real_hop_failures():
    for n in scenarios.NAV2_DEMOS:
        text = scenarios.find(str(n)).replace("steps 25", "steps 60").replace("steps 35", "steps 80").replace(
            "steps 40", "steps 80")
        g, f = scenarios.run(text), scenarios.run(text, FlakyMover)
        assert f["reproduced"], (f["title"], f["checks"])
        assert f["monitors"] == g["monitors"], f["title"]


def test_edge_q_override_reaches_the_solver():
    P = Params(edge_q={"living-gym": 0.5})
    S = solve(aws.build(P.q), P, with_policies=False)
    e = next(e for e in S["house"].edges if {S["house"].nodes[e.u].name, S["house"].nodes[e.v].name} == {"living", "gym"})
    assert e.q == 0.5
    assert all(x.q == P.q for x in S["house"].edges if x.door)


def test_graph_backend_outputs_unchanged():
    P = Params(B=10, kappa=2)
    rows = {r["policy"]: r for r in evaluate(solve(aws.build(P.q), P), episodes=200, steps=300)}
    with (ROOT / "out" / "metrics.csv").open() as f:
        for r in csv.DictReader(f):
            assert str(rows[r["policy"]]["fetches"]) == r["fetches"]
            assert str(rows[r["policy"]]["resp_mean"]) == r["resp_mean"]
