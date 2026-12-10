"""Fix 2: one work-in-progress result for the deck.

Figure A  house map heatmap: each room shaded by the minimum battery needed to be inside W
Figure B  sweep: |W| / |S| vs battery capacity B (marks where W becomes empty), for
          blocked_cost 0 and 1, with the Fix 1 MaxSat value at the dock when W is empty
Figure C  held-out: fraction of ProcTHOR houses with W non-empty vs B (AWS house for reference)
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from .houses import aws_small_house as aws  # noqa: E402
from .mdp import Params  # noqa: E402
from .solve import solve  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "out"


def fig_a(P: Params, path: Path | None = None, figsize=(11, 6.5), title: bool = True) -> Path:
    house = aws.build(P.q)
    S = solve(house, P, with_policies=False)
    img, meta = aws.load_map()
    ox, oy = meta["origin"][:2]
    res, H, Wd = meta["resolution"], meta["height"], meta["width"]
    fig, ax = plt.subplots(figsize=figsize)
    ax.imshow(img, cmap="gray", extent=[ox, ox + Wd * res, oy, oy + H * res], origin="upper", vmin=0, vmax=255)
    mb = S["min_battery"]
    cmap = plt.get_cmap("RdYlGn_r")
    finite = [m for m in mb if m is not None]
    lo, hi = (min(finite), max(finite)) if finite else (0, 1)
    for i, nd in enumerate(house.nodes):
        col = "#888888" if mb[i] is None else cmap((mb[i] - lo) / max(1, hi - lo))
        if nd.rect:
            x0, y0, x1, y1 = nd.rect
            ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, color=col, alpha=0.45, lw=0))
    for e in house.edges:
        a, b = house.nodes[e.u], house.nodes[e.v]
        ax.plot([a.x, b.x], [a.y, b.y], "--" if e.door else "-", color="#333", lw=1.5)
    for i, nd in enumerate(house.nodes):
        mark = "s" if i == house.dock else "o"
        ax.plot(nd.x, nd.y, mark, color="black", ms=9 if i == house.dock else 6)
        lbl = f"{nd.name}\nb≥{mb[i]}" if mb[i] is not None else f"{nd.name}\nnot in W"
        ax.text(nd.x + 0.2, nd.y + 0.2, lbl, fontsize=8 if title else 6, weight="bold")
    ax.set_xlim(-9.8, 9.8)
    ax.set_ylim(-6.0, 5.8)
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=plt.Normalize(lo, hi))
    fig.colorbar(sm, ax=ax, shrink=0.7, label="min battery to be inside W")
    if title:
        ax.set_title(f"Fig A: AWS Small House: min battery to stay inside W  (B={P.B}, κ={P.kappa}, q={P.q}, "
                     f"blocked_cost={P.blocked_cost}; dock = ■ {house.nodes[house.dock].name}; dashed = door)")
    ax.set_xlabel("x [m] (map frame)")
    ax.set_ylabel("y [m]")
    path = path or OUT / "figA_heatmap.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130 if title else 300, bbox_inches="tight")
    plt.close(fig)
    return path


def sweep_B(base: Params, Bs=range(2, 17), house_builder=aws.build) -> list[dict]:
    rows = []
    for bc in (0, 1):
        for B in Bs:
            P = Params(**{**base.to_dict(), "B": B, "blocked_cost": bc})
            house = house_builder(P.q)
            S = solve(house, P, with_policies=False)
            ms = None
            if not S["W"]:
                from .maxsat import maxsat
                vals = []
                for j, sol in S["responses"].items():
                    V, _ = maxsat(sol)
                    vals.append(S["prior"][j] * V[sol.mdp.start_state(house.dock, B)])
                ms = sum(vals) / sum(S["prior"][j] for j in S["responses"])
            rows.append(dict(blocked_cost=bc, B=B, W=len(S["W"]), S=S["n_patrol_states"],
                             frac=len(S["W"]) / S["n_patrol_states"], maxsat_dock=ms))
    return rows


def fig_b(base: Params, path: Path | None = None, figsize=(8, 4.6), title: bool = True, rows=None) -> tuple[Path, list[dict]]:
    rows = rows or sweep_B(base)
    fig, ax = plt.subplots(figsize=figsize)
    for bc, style in ((0, "o-"), (1, "s--")):
        r = [x for x in rows if x["blocked_cost"] == bc]
        ax.plot([x["B"] for x in r], [x["frac"] for x in r], style, label=f"|W|/|S|, blocked_cost={bc}")
    r0 = [x for x in rows if x["blocked_cost"] == 0]
    empty = [x["B"] for x in r0 if x["W"] == 0]
    if empty:
        ax.axvspan(min(empty) - 0.5, max(empty) + 0.5, color="red", alpha=0.08)
        ax.text(max(empty) + 0.6, 0.02, rf"$W = \emptyset$ for $B \leq {max(empty)}$", color="red",
                fontsize=10 if title else 6.5)
    ax2 = ax.twinx()
    r1 = [x for x in rows if x["maxsat_dock"] is not None and x["blocked_cost"] == 1]
    ax2.plot([x["B"] for x in r1], [x["maxsat_dock"] for x in r1], "^:", color="purple",
             label=r"Fix 1: $\pi$-weighted MaxSat from dock ($W=\emptyset$, cost=1)")
    ax2.set_ylim(0, 1.05)
    ax2.set_ylabel("Pr(reach fall room, then dock)", color="purple")
    ax.set_xlabel("battery capacity B")
    ax.set_ylabel("fraction of patrol states in W")
    ax.set_ylim(0, 1.0)
    h1, l1 = ax.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax.legend(h1 + h2, l1 + l2, loc="upper left" if title else "upper center",
              bbox_to_anchor=None if title else (0.5, -0.2), fontsize=8 if title else 6, frameon=title)
    if title:
        ax.set_title(f"Fig B: size of W vs battery capacity (κ={base.kappa}, q={base.q})")
    path = path or OUT / "figB_sweep.png"
    fig.savefig(path, dpi=130 if title else 300, bbox_inches="tight")
    plt.close(fig)
    return path, rows


def heldout_rows(base: Params, Bs=range(2, 17)) -> list[dict]:
    from .houses import procthor
    rows = []
    houses = procthor.load_heldout(base.q)
    for B in Bs:
        P = Params(**{**base.to_dict(), "B": B})
        for h in houses:
            S = solve(h, P, with_policies=False)
            rows.append(dict(house=h.name, rooms=h.n, B=B, W=len(S["W"]), S=S["n_patrol_states"],
                             nonempty=bool(S["W"]), solve_s=round(S["solve_seconds"], 3)))
        S = solve(aws.build(P.q), P, with_policies=False)
        rows.append(dict(house="aws_small_house", rooms=9, B=B, W=len(S["W"]), S=S["n_patrol_states"],
                         nonempty=bool(S["W"]), solve_s=round(S["solve_seconds"], 3)))
    return rows


def fig_c(rows: list[dict], path: Path | None = None, figsize=(7.5, 4), title: bool = True) -> Path:
    Bs = sorted({r["B"] for r in rows})
    held = [r for r in rows if r["house"] != "aws_small_house"]
    frac = [np.mean([r["nonempty"] for r in held if r["B"] == B]) for B in Bs]
    awsr = [next(r["nonempty"] for r in rows if r["house"] == "aws_small_house" and r["B"] == B) for B in Bs]
    fig, ax = plt.subplots(figsize=figsize)
    ax.plot(Bs, frac, "o-", label=f"ProcTHOR held-out (n={len({r['house'] for r in held})})")
    ax.plot(Bs, awsr, "s--", label="AWS Small House (design)")
    ax.set_xlabel("battery capacity B")
    ax.set_ylabel(r"fraction of houses with $W \neq \emptyset$")
    ax.set_ylim(-0.05, 1.05)
    ax.legend()
    if title:
        ax.set_title("Fig C: held-out houses: is a prob-1 response guarantee possible?")
    path = path or OUT / "figC_heldout.png"
    fig.savefig(path, dpi=130 if title else 300, bbox_inches="tight")
    plt.close(fig)
    return path
