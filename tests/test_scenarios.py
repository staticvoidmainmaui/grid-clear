import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gridclear import scenarios  # noqa: E402
from gridclear.mdp import Params  # noqa: E402

RESULTS = scenarios.run_all()


def test_every_preset_reproduces_in_python():
    bad = [(r["title"], [c for c in r["checks"] if not c["ok"]]) for r in RESULTS if not r["reproduced"]]
    assert not bad, bad


def test_every_preset_states_claim_and_role():
    for r in RESULTS:
        assert r["claim"] and r["role"] in scenarios.ROLES, r["title"]


def test_contrast_run_reproduces_but_robot_fails():
    g = next(r for r in RESULTS if r["role"] == "contrast")
    assert g["reproduced"] and g["objectives"]["M1"] is False
    assert g["meaning"].startswith("Supports T1 by contrast")


def test_supporting_runs_meet_every_objective():
    for r in RESULTS:
        if r["role"] == "supports":
            assert all(v is not False for v in r["objectives"].values()), r["title"]


def test_parse_errors():
    _, errs = scenarios.parse("policy nope\nrole maybe\nclaim T9\nbogus line")
    assert len(errs) == 4


def test_report_tables_and_numbers():
    from gridclear.report import build_tables_and_numbers, macro_name
    tables, N = build_tables_and_numbers(Params(), RESULTS)
    assert {"params", "scenarios"} <= set(tables)
    assert N["Wsize"] == 204 and N["nReproduced"] == len(RESULTS)
    assert all(macro_name(k).isalpha() for k in N)
