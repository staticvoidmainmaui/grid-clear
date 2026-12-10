"""IEEE report exports (#9): python run.py report [--zip]

Builds out/report/ from the CSVs the other commands write (run `python run.py all` first):

  figures/figA..figD.{pdf,png}   sized for IEEE columns (3.5 in / 7.16 in), no titles (use captions)
  tables/*.tex                   booktabs tables, \\input from the paper
  numbers.tex                    \\newcommand macros for every number quoted in the prose
  results.json                   the same numbers, machine-readable
  main.tex                       IEEEtran skeleton (copied from report/ieee/main.tex) that \\inputs the above
  overleaf.zip                   (--zip) everything above, ready to upload to Overleaf
"""
from __future__ import annotations

import csv
import json
import shutil
import zipfile
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .style import COL, FULL, IEEE  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
REP = OUT / "report"
TEMPLATE = ROOT / "report" / "ieee" / "main.tex"

POLICY_NAME = {"dock_wait": "Wait at dock", "greedy": "Greedy, no shield",
               "shield_blind": "Shielded, risk-blind", "shield_aware": "Shielded, risk-aware (ours)"}


# ------------------------------------------------------------------ helpers
def read_csv(name: str) -> list[dict]:
    path = OUT / name
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(x):
    if x in (None, "", "None"):
        return None
    if x in ("True", "False"):
        return x == "True"
    try:
        f = float(x)
        return int(f) if f.is_integer() and "." not in str(x) else f
    except ValueError:
        return x


def tex(s) -> str:
    s = str(s)
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("$", r"\$"), ("#", r"\#"),
                 ("_", r"\_"), ("{", r"\{"), ("}", r"\}"), ("π", r"$\pi$"), ("≥", r"$\geq$"), ("±", r"$\pm$")):
        s = s.replace(a, b)
    return s


def table(cols: str, header: list[str], rows: list[list], caption: str, label: str, wide: bool = False,
          size: str = r"\footnotesize") -> str:
    env = "table*" if wide else "table"
    width = r"\textwidth" if wide else r"\columnwidth"     # adjustbox only shrinks a table that is too wide
    body = "\n".join(" & ".join(str(c) for c in r) + r" \\" for r in rows)
    return (f"\\begin{{{env}}}[t]\n\\centering\n{size}\n\\caption{{{caption}}}\n\\label{{{label}}}\n"
            f"\\begin{{adjustbox}}{{max width={width}}}\n"
            f"\\begin{{tabular}}{{{cols}}}\n\\toprule\n{' & '.join(header)} \\\\\n\\midrule\n{body}\n"
            f"\\bottomrule\n\\end{{tabular}}\n\\end{{adjustbox}}\n\\end{{{env}}}\n")


def macro_name(key: str) -> str:
    digits = dict(zip("0123456789", ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine"]))
    return "".join(digits.get(c, c) for c in key if c.isalnum())


# ------------------------------------------------------------------ figures
def figures(P) -> list[Path]:
    from .figures import fig_a, fig_b, fig_c
    from .tails import fig_d
    d = REP / "figures"
    d.mkdir(parents=True, exist_ok=True)
    out = []
    with plt.rc_context(IEEE):
        for ext in ("pdf", "png"):
            out.append(fig_a(P, d / f"figA_heatmap.{ext}", figsize=(FULL, 4.3), title=False))
            sweep = [{k: num(v) for k, v in r.items()} for r in read_csv("sweep.csv")]
            if sweep:
                out.append(fig_b(P, d / f"figB_sweep.{ext}", figsize=(COL, 2.3), title=False, rows=sweep)[0])
            held = [{k: num(v) for k, v in r.items()} for r in read_csv("heldout.csv")]
            if held:
                out.append(fig_c(held, d / f"figC_heldout.{ext}", figsize=(COL, 2.2), title=False))
            tails_json = OUT / "tails_responses.json"
            if tails_json.exists():
                lists = {(r["mode"], r["policy"]): r["responses"] for r in json.loads(tails_json.read_text())}
                rows = [dict({k: num(v) for k, v in r.items()}, responses=lists[(r["mode"], r["policy"])])
                        for r in read_csv("tails.csv")]
                out.append(fig_d(rows, d / f"figD_tails.{ext}", figsize=(FULL, 2.6), title=False))
    return out


# ------------------------------------------------------------------ tables + numbers
def build_tables_and_numbers(P, scenario_results: list[dict]) -> tuple[dict, dict]:
    from .houses import aws_small_house as aws
    from .solve import solve
    tables, N = {}, {}

    S = solve(aws.build(P.q), P, with_policies=False)
    names = [nd.name for nd in S["house"].nodes]
    mb = S["min_battery"]
    N.update(nPatrol=S["n_patrol_states"], nResponse=S["n_response_states"], nRooms=len(names),
             Wsize=len(S["W"]), Wpct=round(100 * len(S["W"]) / S["n_patrol_states"]),
             minBDock=mb[S["house"].dock], minBMax=max(x for x in mb if x is not None),
             Bcap=P.B, kappaVal=P.kappa, qVal=P.q, pU=P.p_u, pR=P.p_r, gammaVal=P.gamma)
    tables["params"] = table(
        "lll", ["Symbol", "Meaning", "Value"],
        [["$B$", "battery capacity", P.B], [r"$\kappa$", "recharge per step at the dock", P.kappa],
         ["$q_e$", "door blocking probability per attempt", P.q], ["$p_u$", "fall probability per step", P.p_u],
         ["$p_r$", "fetch request probability per idle step", P.p_r], [r"$\gamma$", "soft-tier discount", P.gamma],
         [r"$\lambda,\mu$", "risk bonus / readiness weight (risk-aware)", "1, 0.05"],
         ["$|S|$", "patrol states $(v,b,\\rho)$", S["n_patrol_states"]],
         ["", "response states per fall room $(v,b,\\mathit{phase})$", S["n_response_states"]]],
        "Model parameters (AWS Small House, default configuration).", "tab:params")

    # prior
    pr = read_csv("prior.csv")
    hz = read_csv("prior_hazards.csv")
    if pr:
        top = max(pr, key=lambda r: float(r["pi"]))
        N.update(priorTopRoom=top["room"].replace("_", " "), priorTop=round(float(top["pi"]), 3))
        tables["prior_rooms"] = table(
            "lrrl", ["Room", r"$\pi(j)$", "Contact/stride", "Hazards"],
            [[tex(r["room"]), f"{float(r['pi']):.3f}", f"{float(r['per_stride']):.2e}", tex(r["hazards"])]
             for r in sorted(pr, key=lambda r: -float(r["pi"]))],
            r"Fall prior $\pi(j)$ per room from the HomeClear toe-contact model.", "tab:prior_rooms")
    if hz:
        tables["prior_hazards"] = table(
            "lrrl", ["Hazard kind", "Height (mm)", "Contact/stride", "Source"],
            [[tex(r["kind"]), r["height_mm"], f"{float(r['p_per_stride']):.2e}", tex(r["source"])] for r in hz],
            "Hazard heights and per-stride toe-contact probabilities (HomeClear table, Frontiers 2014). "
            "Rows marked \\emph{assumption} are ours.", "tab:prior_hazards")

    # policies
    met = {r["policy"]: {k: num(v) for k, v in r.items()} for r in read_csv("metrics.csv")}
    if met:
        def resp(m):
            return f"{m['resp_mean']} $\\pm$ {m['resp_ci95']}" if m.get("resp_mean") is not None else "--"
        tables["policies"] = table(
            "lrrrrrr", ["Policy", "Stranded", "of which L3", "Spec fail", "Resp. mean $\\pm$ CI", "p95 / max", "Fetches"],
            [[("\\textbf{%s}" % POLICY_NAME[p]) if p == "shield_aware" else POLICY_NAME[p], m["stranded_episodes"],
              m.get("stranded_in_recovery", "--"), m["monitor_violations"], resp(m),
              f"{m.get('resp_p95', '--')} / {m['resp_max']}", f"{m['fetches']:,}"] for p, m in met.items()],
            "Policy comparison, 200 runs $\\times$ 300 steps each. Response time in steps from the fall to "
            "reaching the room (95\\% CI of the mean). ``of which L3'' counts strandings inside the recovery gap.",
            "tab:policies", wide=True)
        a, b, g = met.get("shield_aware"), met.get("shield_blind"), met.get("greedy")
        N.update(nRuns=200, strandGreedy=g["stranded_episodes"], specFailGreedy=g["monitor_violations"],
                 strandAware=a["stranded_episodes"], strandBlind=b["stranded_episodes"],
                 strandBlindLThree=b["stranded_in_recovery"], respAware=a["resp_mean"], respAwareCI=a["resp_ci95"],
                 respBlind=b["resp_mean"], respBlindCI=b["resp_ci95"], respAwarePNinetyFive=a["resp_p95"],
                 respBlindPNinetyFive=b["resp_p95"], fetchAware=f"{a['fetches']:,}", fetchBlind=f"{b['fetches']:,}",
                 speedupPct=round(100 * (b["resp_mean"] - a["resp_mean"]) / b["resp_mean"]))

    # tails
    tl = [{k: num(v) for k, v in r.items()} for r in read_csv("tails.csv")]
    if tl:
        modes = ["correct", "uniform", "inverted", "shuffled"]
        cell = lambda r: f"{r['resp_mean']} $\\pm$ {r['resp_ci95']} / {r['resp_p95']} / {r['resp_max']}"
        get = lambda m, p: next(r for r in tl if r["mode"] == m and r["policy"] == p)
        tables["tails"] = table(
            "lll", ["True fall distribution", "Risk-blind", "Risk-aware (ours)"],
            [[m, cell(get(m, "shield_blind")), cell(get(m, "shield_aware"))] for m in modes],
            "Fat-tail comparison: response time mean $\\pm$ 95\\% CI / p95 / max (steps), 1000 runs per cell. "
            "Falls drawn from the planner's prior (correct) or from a misspecified one.", "tab:tails")
        for m in modes:
            for p, short in (("shield_aware", "Aware"), ("shield_blind", "Blind")):
                r = get(m, p)
                N[f"tail{m.capitalize()}{short}"] = r["resp_mean"]
        N["tailStrandAll"] = sum(r["stranded_episodes"] for r in tl)
        N["tailStrandLThree"] = sum(r["stranded_in_recovery"] for r in tl)
        N["tailRuns"] = 1000 * len(tl)

    # sweep
    sw = [{k: num(v) for k, v in r.items()} for r in read_csv("sweep.csv")]
    if sw:
        c0 = [r for r in sw if r["blocked_cost"] == 0]
        N["Bmin"] = min(r["B"] for r in c0 if r["W"] > 0)
        c1 = {r["B"]: r for r in sw if r["blocked_cost"] == 1}
        if P.B in c1 and c1[P.B]["maxsat_dock"] is not None:
            N["maxsatCostOne"] = round(c1[P.B]["maxsat_dock"], 4)
        tables["sweep"] = table(
            "rrrr", ["$B$", "$|W|$", "$|W|/|S|$", "MaxSat (cost 1)"],
            [[r["B"], r["W"], f"{r['frac']:.2f}", f"{c1[r['B']]['maxsat_dock']:.3f}" if r["B"] in c1 and
              c1[r["B"]]["maxsat_dock"] is not None else "--"] for r in c0],
            "Size of the safe set $W$ vs battery capacity (blocked try free), and the $\\pi$-weighted MaxSat "
            "probability from the dock when a blocked try costs one unit ($W=\\emptyset$).", "tab:sweep")

    # held-out
    hd = [{k: num(v) for k, v in r.items()} for r in read_csv("heldout.csv")]
    if hd:
        held = [r for r in hd if r["house"] != "aws_small_house"]
        houses = sorted({r["house"] for r in held})
        Bs = sorted({r["B"] for r in held})
        frac = {B: sum(r["nonempty"] for r in held if r["B"] == B) / len(houses) for B in Bs}
        N.update(nHeldout=len(houses), heldoutAllFrom=min((B for B in Bs if frac[B] == 1.0), default="--"),
                 heldoutAtB=round(100 * frac.get(P.B, 0)))
        rooms = sorted({r["rooms"] for r in held})
        N.update(heldoutRoomsMin=rooms[0], heldoutRoomsMax=rooms[-1])
        tables["heldout"] = table(
            "rrr", ["$B$", "Houses with $W\\neq\\emptyset$", "Mean solve (s)"],
            [[B, f"{sum(r['nonempty'] for r in held if r['B'] == B)}/{len(houses)}",
              f"{sum(r['solve_s'] for r in held if r['B'] == B) / len(houses):.3f}"] for B in Bs],
            f"Held-out ProcTHOR houses ({len(houses)} houses, {rooms[0]}--{rooms[-1]} rooms), re-solved per house.",
            "tab:heldout")

    # scenarios
    if scenario_results:
        mark = lambda x: "--" if x is None else (r"\cmark" if x else r"\xmark")
        tables["scenarios"] = table(
            "llcccccc", ["Scenario", "Claim / role", "Repr.", "M1", "M2", "M3", "M4", "G"],
            [[tex(r["title"]), f"{r['claim']} / {r['role']}", mark(r["reproduced"])] +
             [mark(r["objectives"][k]) for k in ("M1", "M2", "M3", "M4", "G")] for r in scenario_results],
            "Scenario bundle. Repr.: the run went as predicted. M1--M4, G: robot objectives (never stranded, fall "
            "reached, back to dock, shield held, probability-1 guarantee available), shown regardless of what was "
            "expected, so a contrast run shows a failure.", "tab:scenarios", wide=True)
        N.update(nScenarios=len(scenario_results), nReproduced=sum(r["reproduced"] for r in scenario_results))

    # nav2 (after #10)
    tables["nav2_params"] = table(
        "lll", ["Nav2 parameter", "Default", "Ours"],
        [[r"AMCL initial pose", "unset", "dock $(-1.0, 0.5)$"],
         [r"inflation radius", "0.55 m", "0.35 m"],
         [r"cost scaling factor", "3.0", "4.0"],
         [r"goal tolerance $xy$", "0.25 m", "0.25 m"],
         [r"hop stall timeout", "--", r"20 s without 5 cm progress, 1 retry"]],
        "Changes to the ROS~2 Humble Nav2 defaults (\\texttt{ros/nav2\\_params.yaml}).", "tab:nav2_params")
    cal = read_csv("nav2/calibration.csv")
    if cal:
        cal_q = {}
        pc = OUT / "nav2" / "params_calibrated.json"
        if pc.exists():
            cal_q = json.loads(pc.read_text()).get("edge_q", {})
        rows = []
        for r in cal:
            q_model = P.q if r.get("door") else 0.0
            rows.append([tex(r["edge"]), tex(r.get("door") or "--"), f"{int(r['attempts']) - int(r['fails'])}/{r['attempts']}",
                         r["mean_time_s"], f"{q_model:.2f}", f"{cal_q.get(r['edge'], 0.0):.2f}"])
        tables["nav2_calibration"] = table(
            "llrrrr", ["Edge", "Door", "Success", "Time (s)", "$q$ model", "$q$ calibrated"], rows,
            "Nav2 open-door calibration in Gazebo: single-hop success and mean hop time per edge, and the door "
            "blocking probability assumed by the model vs.\\ after folding in the measured failure rate, "
            "$q' = 1-(1-q)(1-f)$.", "tab:nav2_calibration")
        att = sum(int(r["attempts"]) for r in cal)
        fails = sum(int(r["fails"]) for r in cal)
        N.update(navHops=att, navHopSuccess=f"{100 * (att - fails) / att:.0f}",
                 navWorstEdge=f"{100 * min(1 - float(r['fail_rate']) for r in cal):.0f}",
                 navMeanHop=f"{sum(float(r['mean_time_s']) for r in cal) / len(cal):.1f}")
    cmp = read_csv("nav2/compare.csv")
    if cmp:
        tables["nav2_compare"] = table(
            "lccrrr", ["Scenario", "Graph", "Nav2", "Hops", "Nav2 fails", "Mean hop (s)"],
            [[tex(r["scenario"]), r"\cmark" if r["graph_reproduced"] == "True" else r"\xmark",
              (r"\cmark" if r["nav2_reproduced"] == "True" else r"\xmark") +
              ("" if r["verdicts_match"] == "True" else r"$^\dagger$"),
              r["hops"], r["nav2_fail"], r["mean_hop_s"] or "--"] for r in cmp],
            "Demo scenarios run in graph mode and on TurtleBot3 + Nav2 with the same seed. A check mark means the run "
            "reproduced its expected outcome; $\\dagger$ marks a monitor verdict that differs from graph mode.",
            "tab:nav2_compare")
        N.update(navDemos=len(cmp), navDemosMatch=sum(r["verdicts_match"] == "True" for r in cmp))
    return tables, N


def write_numbers(N: dict) -> None:
    lines = ["% generated by python run.py report -- do not edit by hand"]
    for k, v in N.items():
        lines.append(f"\\newcommand{{\\{macro_name(k)}}}{{{tex(v) if isinstance(v, str) else v}}}")
    (REP / "numbers.tex").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (REP / "results.json").write_text(json.dumps(N, indent=2), encoding="utf-8")


def build(P, scenario_results: list[dict], make_zip: bool = False) -> Path:
    REP.mkdir(parents=True, exist_ok=True)
    figures(P)
    tables, N = build_tables_and_numbers(P, scenario_results)
    td = REP / "tables"
    td.mkdir(exist_ok=True)
    for name, body in tables.items():
        (td / f"{name}.tex").write_text(body, encoding="utf-8")
    write_numbers(N)
    if TEMPLATE.exists():
        shutil.copy(TEMPLATE, REP / "main.tex")
    if make_zip:
        z = REP / "overleaf.zip"
        with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as f:
            for p in REP.rglob("*"):
                if p.is_file() and p.suffix in (".tex", ".pdf", ".png", ".json") and p.name != "overleaf.zip":
                    f.write(p, p.relative_to(REP))
    return REP
