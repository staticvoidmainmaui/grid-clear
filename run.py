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
  python run.py waypoints        house nodes -> ros/waypoints.yaml for Nav2 (+ clearance check)
  python run.py nav2 --scenario 1 [--record] | --demo-all   run presets on TurtleBot3 + Nav2 (Ubuntu 22.04 / ROS 2 Humble)
  python run.py calibrate [--hops 10] [--edges a-b,c-d]  open-door Nav2 check per edge -> out/nav2/calibration.csv + params_calibrated.json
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


def cmd_waypoints(P):
    from gridclear import waypoints
    for r in waypoints.check():
        print(f"  {r['node']:8s} ({r['x']:5.1f}, {r['y']:5.1f})  clearance {r['clearance_m']:.2f} m  {'ok' if r['ok'] else 'TOO TIGHT'}")
    print("wrote", waypoints.export())


BLOCK_HOLD_S = 3.0     # seconds a blocked door try stays on screen in a recorded clip


def _h264(path):
    """Re-encode a recorder clip (mp4v) to H.264 so browsers, slides and Overleaf previews play it."""
    import shutil
    import subprocess
    if not path.exists() or shutil.which("ffmpeg") is None:
        return
    tmp = path.with_suffix(".h264.mp4")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-c:v", "libx264",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(tmp)])
    if r.returncode == 0:
        tmp.replace(path)


def cmd_nav2(P, scenario=None, demo_all=False, record=False):
    import json
    import subprocess
    from gridclear import scenarios as scn
    from gridclear.backend_nav2 import Nav2Mover, shutdown
    out = OUT / "nav2"
    (out / "clips").mkdir(parents=True, exist_ok=True)
    picks = [str(n) for n in scn.NAV2_DEMOS] if demo_all else [scenario or "1"]
    rows, compare = [], []
    try:
        for pick in picks:
            text = scn.find(pick)
            sc, _ = scn.parse(text)
            if sc["house"] != 0:
                raise SystemExit(f"{sc['title']}: Nav2 runs only on the AWS Small House (house 0)")
            slug = "".join(c if c.isalnum() else "_" for c in sc["title"].lower()).strip("_")
            rec, status = None, None
            clip = out / "clips" / f"{slug}.mp4"
            raw, frames_csv, status_json = (out / "clips" / f".{slug}.raw.mp4", out / "clips" / f".{slug}.frames.csv",
                                            out / "clips" / ".status.json")
            if record:
                status_json.unlink(missing_ok=True)

                def status(d, path=status_json):           # atomic write: the recorder never reads half a file
                    import time
                    tmp = path.with_suffix(".tmp")
                    tmp.write_text(json.dumps(d))
                    tmp.replace(path)
                    if d.get("outcome") == "blocked":      # a blocked try takes no time in Nav2: hold it on
                        time.sleep(BLOCK_HOLD_S)           # screen (wall clock only; steps and battery unchanged)
                rec = subprocess.Popen([sys.executable, str(ROOT / "ros" / "record_overhead.py"),
                                        str(raw), str(status_json), str(frames_csv)])
            try:
                r = scn.run(text, Nav2Mover, status=status)
            finally:
                if rec:
                    import time
                    time.sleep(3.0)                         # hold the final state on screen
                    rec.terminate()
                    rec.wait(timeout=30)
                    sys.path.insert(0, str(ROOT / "ros"))
                    import clip_overlay
                    n, kept = clip_overlay.retime(str(raw), str(frames_csv), str(clip))
                    _h264(clip)
                    for f in (raw, frames_csv, status_json):
                        f.unlink(missing_ok=True)
                    print(f"  clip {clip.name}: {n} frames recorded, {kept} after retiming")
            g = scn.run(text)
            hops = r.pop("hops", [])
            write_csv(out / f"hops_{slug}.csv", hops or [dict(frm="", to="", door="", outcome="", seconds=0)])
            rows.append(scn.rows_for_csv([r])[0])
            moved = [h["seconds"] for h in hops if h["outcome"] == "moved"]
            compare.append(dict(
                scenario=sc["title"], graph_reproduced=g["reproduced"], nav2_reproduced=r["reproduced"],
                graph_monitors=json.dumps(g["monitors"]), nav2_monitors=json.dumps(r["monitors"]),
                verdicts_match=g["monitors"] == r["monitors"] and g["reproduced"] == r["reproduced"],
                hops=len(hops), nav2_fail=sum(h["outcome"] == "nav2_fail" for h in hops),
                blocked_model=sum(h["outcome"] == "blocked_model" for h in hops),
                mean_hop_s=round(sum(moved) / len(moved), 2) if moved else None, steps=r["steps"]))
            print(f"  {sc['title']}: nav2 {'reproduced' if r['reproduced'] else 'NOT reproduced'}, "
                  f"monitors {r['monitors']}, graph match {compare[-1]['verdicts_match']}, "
                  f"{compare[-1]['nav2_fail']} nav2 failures in {len(hops)} hops")
    finally:
        shutdown()
    write_csv(out / "scenarios_nav2.csv", rows)
    write_csv(out / "compare.csv", compare)
    print("wrote", out / "scenarios_nav2.csv", "and", out / "compare.csv")


def cmd_calibrate(P, hops=10, edges=None):
    import json
    from gridclear.backend_nav2 import calibrate, shutdown
    from gridclear.houses import aws_small_house as aws
    house = aws.build(P.q)
    try:
        rows = calibrate(house, hops, set(edges.split(",")) if edges else None)
    finally:
        shutdown()
    out = OUT / "nav2"
    if edges and (out / "calibration.csv").exists():          # re-run of some edges: merge into the full table
        with (out / "calibration.csv").open(newline="", encoding="utf-8") as f:
            old = {r["edge"]: r for r in csv.DictReader(f)}
        old.update({r["edge"]: r for r in rows})
        rows = [old[f"{house.nodes[e.u].name}-{house.nodes[e.v].name}"] for e in house.edges]
        for r in rows:
            r["fail_rate"] = float(r["fail_rate"])
    write_csv(out / "calibration.csv", rows)
    # calibrated q_e: the model's random door blocking and Nav2's measured failures are independent
    edge_q = {}
    for r, e in zip(rows, house.edges):
        q_model = P.q if e.door else 0.0
        q = 1 - (1 - q_model) * (1 - r["fail_rate"])
        if q > 0:
            edge_q[r["edge"]] = round(q, 4)
    (out / "params_calibrated.json").write_text(json.dumps({"edge_q": edge_q, "hops_per_edge": hops}, indent=2))
    for r in rows:
        print(f"  {r['edge']:16s} {r['fails']}/{r['attempts']} failed  mean {r['mean_time_s']} s")
    ok = all(r["fail_rate"] <= 0.05 for r in rows)
    print(f"open-door check: {'every edge >= 95% success' if ok else 'SOME EDGES BELOW 95% (see door fallback in ros/README.md)'}")
    print("wrote", out / "calibration.csv", "and", out / "params_calibrated.json", "(re-run export for the viewer preset)")


def cmd_fetch_procthor(P):
    from gridclear.houses import procthor
    with tempfile.TemporaryDirectory() as d:
        dst = Path(d) / "test.jsonl.gz"
        print("downloading", procthor.TEST_URL)
        urllib.request.urlretrieve(procthor.TEST_URL, dst)
        print("cached", procthor.build_sample(str(dst)), "houses ->", procthor.ASSET)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["solve", "prior", "figures", "sim", "tails", "heldout", "export", "scenarios", "report", "waypoints", "nav2", "calibrate", "fetch-procthor", "all"])
    ap.add_argument("--B", type=int, default=10)
    ap.add_argument("--kappa", type=int, default=2)
    ap.add_argument("--q", type=float, default=0.2)
    ap.add_argument("--blocked-cost", type=int, default=0)
    ap.add_argument("--p-u", type=float, default=0.02)
    ap.add_argument("--p-r", type=float, default=0.15)
    ap.add_argument("--zip", action="store_true", help="report: also write out/report/overleaf.zip")
    ap.add_argument("--scenario", help="nav2: preset number (1-based) or part of its title")
    ap.add_argument("--demo-all", action="store_true", help="nav2: run the thesis demo presets 1, 2, 4, 3")
    ap.add_argument("--record", action="store_true", help="nav2: save an overhead clip to out/nav2/clips/")
    ap.add_argument("--hops", type=int, default=10, help="calibrate: single-hop goals per edge")
    ap.add_argument("--edges", default=None, help="calibrate: only these edges, comma-separated (e.g. living-tv), merged into the CSV")
    a = ap.parse_args()
    P = Params(B=a.B, kappa=a.kappa, q=a.q, blocked_cost=a.blocked_cost, p_u=a.p_u, p_r=a.p_r)
    cmds = {"solve": [cmd_solve], "prior": [cmd_prior], "figures": [cmd_figures], "sim": [cmd_sim], "tails": [cmd_tails], "heldout": [cmd_heldout],
            "export": [cmd_export], "scenarios": [cmd_scenarios],
            "report": [lambda P: cmd_report(P, a.zip)], "fetch-procthor": [cmd_fetch_procthor],
            "waypoints": [cmd_waypoints], "nav2": [lambda P: cmd_nav2(P, a.scenario, a.demo_all, a.record)],
            "calibrate": [lambda P: cmd_calibrate(P, a.hops, a.edges)],
            "all": [cmd_solve, cmd_prior, cmd_figures, cmd_sim, cmd_tails, cmd_heldout, cmd_export, cmd_scenarios,
                    lambda P: cmd_report(P, True)]}
    for f in cmds[a.cmd]:
        f(P)


if __name__ == "__main__":
    main()
