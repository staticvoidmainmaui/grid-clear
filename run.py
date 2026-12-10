"""grid-clear command line.

  python run.py solve            print W, min battery per room, state counts (AWS house)
  python run.py prior            HomeClear fall prior -> out/prior.csv + out/prior_hazards.csv
  python run.py figures          Fix 2: out/figA_heatmap.png + out/figB_sweep.png (+ out/sweep.csv)
  python run.py sim              4-policy evaluation -> out/metrics.csv
  python run.py tails            fat-tail comparison (1000 runs x 4 true-prior modes) -> out/tails.csv + out/figD_tails.png
  python run.py heldout          ProcTHOR held-out sweep -> out/heldout.csv + out/figC_heldout.png
  python run.py export           web/data.js for the viewer (then open web/index.html)
  python run.py scenarios        run the viewer's scenario bundle headless -> out/scenarios.csv (thesis verdicts)
  python run.py report [--zip]   IEEE report kit -> out/report/ (figures, LaTeX tables, numbers.tex, main.tex)
  python run.py fetch-procthor   re-download ProcTHOR test.jsonl.gz and re-cache the sample
  python run.py all              figures + sim + heldout + export

Common flags: --B 10 --kappa 2 --q 0.2 --blocked-cost 0 --p-u 0.02 --p-r 0.15
"""
from __future__ import annotations

import argparse
import csv
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from gridclear.mdp import Params  # noqa: E402

OUT = ROOT / "out"


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def cmd_solve(P):
    from gridclear.houses import aws_small_house as aws
    from gridclear.solve import solve
    h = aws.build(P.q)
    S = solve(h, P, with_policies=False)
    print(f"patrol states {S['n_patrol_states']}, response states per fall room {S['n_response_states']}, "
          f"solve {S['solve_seconds']:.2f}s")
    print(f"|W| = {len(S['W'])}  ({len(S['W']) / S['n_patrol_states']:.0%} of patrol states)")
    for nd, mb, p in zip(h.nodes, S["min_battery"], S["prior"]):
        print(f"  {nd.name:8s} prior={p:.3f}  min battery in W = {mb}")


def cmd_prior(P):
    from gridclear import prior
    from gridclear.houses import aws_small_house as aws
    rows = prior.prior_table(aws.build(P.q))
    write_csv(OUT / "prior.csv", rows)
    write_csv(OUT / "prior_hazards.csv", prior.hazard_rows())
    for r in rows:
        print(f"  {r['room']:8s} pi={r['pi']:.3f}  per-stride={r['per_stride']:.5f}  hazards: {r['hazards']}")
    print("wrote", OUT / "prior.csv", "and", OUT / "prior_hazards.csv")


def cmd_figures(P):
    from gridclear.figures import fig_a, fig_b
    print("wrote", fig_a(P))
    path, rows = fig_b(P)
    write_csv(OUT / "sweep.csv", rows)
    print("wrote", path, "and", OUT / "sweep.csv")


def cmd_sim(P):
    from gridclear.houses import aws_small_house as aws
    from gridclear.sim import evaluate
    from gridclear.solve import solve
    S = solve(aws.build(P.q), P)
    rows = evaluate(S, episodes=200, steps=300)
    write_csv(OUT / "metrics.csv", rows)
    for r in rows:
        print(r)
    print("wrote", OUT / "metrics.csv")


def cmd_tails(P, episodes=1000):
    from gridclear.houses import aws_small_house as aws
    from gridclear.solve import solve
    from gridclear.tails import fig_d, tails_rows
    rows = tails_rows(solve(aws.build(P.q), P), episodes=episodes)
    write_csv(OUT / "tails.csv", [{k: v for k, v in r.items() if k != "responses"} for r in rows])
    import json
    (OUT / "tails_responses.json").write_text(json.dumps(
        [{"mode": r["mode"], "policy": r["policy"], "responses": r["responses"]} for r in rows]), encoding="utf-8")
    for r in rows:
        print(f"  {r['mode']:9s} {r['policy']:13s} mean {r['resp_mean']} +/- {r['resp_ci95']}  p95 {r['resp_p95']}  "
              f"max {r['resp_max']}  stranded {r['stranded_episodes']} (recovery gap {r['stranded_in_recovery']})")
    print("wrote", OUT / "tails.csv", "and", fig_d(rows))


def cmd_heldout(P):
    from gridclear.figures import fig_c, heldout_rows
    rows = heldout_rows(P)
    write_csv(OUT / "heldout.csv", rows)
    print("wrote", OUT / "heldout.csv", "and", fig_c(rows))


def cmd_scenarios(P):
    from gridclear.scenarios import OBJECTIVES, rows_for_csv, run_all
    res = run_all()
    write_csv(OUT / "scenarios.csv", rows_for_csv(res))
    for r in res:
        dots = " ".join(f"{k}:{'-' if r['objectives'][k] is None else ('ok' if r['objectives'][k] else 'FAIL')}"
                        for k, _ in OBJECTIVES)
        print(f"  {'reproduced' if r['reproduced'] else 'NOT REPRODUCED':14s} {r['title'][:38]:38s} "
              f"{r['claim']:6s} {r['role']:9s} {dots}")
    print(f"{sum(r['reproduced'] for r in res)}/{len(res)} reproduced; wrote", OUT / "scenarios.csv")
    return res


def cmd_report(P, make_zip=False):
    from gridclear.report import build
    from gridclear.scenarios import run_all
    path = build(P, run_all(), make_zip=make_zip)
    print("wrote", path, "(main.tex, numbers.tex, tables/, figures/" + (", overleaf.zip)" if make_zip else ")"))


def cmd_export(P):
    from gridclear.export import export
    print("wrote", export(), "-> open web/index.html")


def cmd_fetch_procthor(P):
    from gridclear.houses import procthor
    with tempfile.TemporaryDirectory() as d:
        dst = Path(d) / "test.jsonl.gz"
        print("downloading", procthor.TEST_URL)
        urllib.request.urlretrieve(procthor.TEST_URL, dst)
        print("cached", procthor.build_sample(str(dst)), "houses ->", procthor.ASSET)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["solve", "prior", "figures", "sim", "tails", "heldout", "export", "scenarios", "report", "fetch-procthor", "all"])
    ap.add_argument("--B", type=int, default=10)
    ap.add_argument("--kappa", type=int, default=2)
    ap.add_argument("--q", type=float, default=0.2)
    ap.add_argument("--blocked-cost", type=int, default=0)
    ap.add_argument("--p-u", type=float, default=0.02)
    ap.add_argument("--p-r", type=float, default=0.15)
    ap.add_argument("--zip", action="store_true", help="report: also write out/report/overleaf.zip")
    a = ap.parse_args()
    P = Params(B=a.B, kappa=a.kappa, q=a.q, blocked_cost=a.blocked_cost, p_u=a.p_u, p_r=a.p_r)
    cmds = {"solve": [cmd_solve], "prior": [cmd_prior], "figures": [cmd_figures], "sim": [cmd_sim], "tails": [cmd_tails], "heldout": [cmd_heldout],
            "export": [cmd_export], "scenarios": [cmd_scenarios],
            "report": [lambda P: cmd_report(P, a.zip)], "fetch-procthor": [cmd_fetch_procthor],
            "all": [cmd_solve, cmd_prior, cmd_figures, cmd_sim, cmd_tails, cmd_heldout, cmd_export, cmd_scenarios,
                    lambda P: cmd_report(P, True)]}
    for f in cmds[a.cmd]:
        f(P)


if __name__ == "__main__":
    main()
