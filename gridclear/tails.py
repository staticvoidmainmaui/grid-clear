"""Sprint 3 (#11): fat-tail comparison, risk-aware vs risk-blind.

Risk-aware waits near rooms where the prior says falls are likely; risk-blind waits wherever fetches pay
off. Both share the shield W and the fall response. If the prior is wrong, risk-aware may wait in the
wrong place and the response-time tail grows: it trades the worst case for the average. So we compare
the whole response-time distribution (mean, p95, max), with falls drawn from:

  correct   the planner's prior pi (the HomeClear prior)
  uniform   every room equally likely
  inverted  pi's values reassigned in reverse rank order (likely rooms become unlikely)
  shuffled  pi's values permuted at random (fixed seed)
"""
from __future__ import annotations

import random
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .sim import evaluate  # noqa: E402

MODES = ["correct", "uniform", "inverted", "shuffled"]
TAIL_POLICIES = ["shield_blind", "shield_aware"]
COLOR = {"shield_blind": "#9aa0a6", "shield_aware": "#1f6feb"}
LABEL = {"shield_blind": "risk-blind", "shield_aware": "risk-aware (ours)"}
OUT = Path(__file__).resolve().parents[1] / "out"


def true_prior(pi: list[float], mode: str, seed: int = 7) -> list[float]:
    n = len(pi)
    if mode == "correct":
        return list(pi)
    if mode == "uniform":
        return [1 / n] * n
    order = sorted(range(n), key=lambda i: -pi[i])        # most likely first
    vals = sorted(pi, reverse=True)
    out = [0.0] * n
    if mode == "inverted":
        for rank, i in enumerate(order):
            out[i] = vals[n - 1 - rank]
        return out
    if mode == "shuffled":
        perm = list(range(n))
        random.Random(seed).shuffle(perm)
        return [pi[perm[i]] for i in range(n)]
    raise ValueError(mode)


def tails_rows(S: dict, episodes: int = 1000, steps: int = 300) -> list[dict]:
    rows = []
    for mode in MODES:
        tp = true_prior(S["prior"], mode)
        for r in evaluate(S, episodes, steps, policies=TAIL_POLICIES, true_prior=tp, keep_lists=True):
            rows.append(dict(mode=mode, **r))
    return rows


def fig_d(rows: list[dict], path: Path | None = None, figsize=(11, 4.2), title: bool = True) -> Path:
    fig, (a, b) = plt.subplots(1, 2, figsize=figsize)
    for r in rows:
        if r["mode"] != "correct":
            continue
        xs = sorted(r["responses"])
        a.step(xs, [(i + 1) / len(xs) for i in range(len(xs))], where="post", color=COLOR[r["policy"]],
               label=f"{LABEL[r['policy']]}: mean {r['resp_mean']}, p95 {r['resp_p95']}, max {r['resp_max']}")
    a.set_xlabel("response time (steps from fall to reaching the room)")
    a.set_ylabel("fraction of falls answered")
    a.set_title("(a) response-time CDF, falls drawn from the HomeClear prior" if title else "(a) response-time CDF (prior correct)")
    a.legend(fontsize=8 if title else 6, loc="lower right")
    a.grid(alpha=0.3)
    width = 0.13
    stats = [("resp_mean", "mean", ""), ("resp_p95", "p95", "//"), ("resp_max", "max", "..")]
    for k, (pol, color) in enumerate(zip(TAIL_POLICIES, ["#9aa0a6", "#1f6feb"])):
        for m, (key, name, hatch) in enumerate(stats):
            xs = [i + (k * 3 + m - 2.5) * width for i in range(len(MODES))]
            ys = [next(r[key] for r in rows if r["mode"] == mode and r["policy"] == pol) for mode in MODES]
            b.bar(xs, ys, width, color=color, hatch=hatch, edgecolor="white",
                  label=f"{LABEL[pol]} {name}")
    b.set_title("(b) true fall distribution vs the planner's prior" if title else "(b) misspecified prior")
    b.set_xticks(range(len(MODES)))
    b.set_xticklabels(["prior correct", "uniform", "inverted", "shuffled"])
    b.set_ylabel("response time (steps)")
    b.set_ylim(0, 1.35 * max(r["resp_max"] for r in rows))
    b.legend(fontsize=7 if title else 5.5, ncol=2, loc="upper center")
    if title:
        fig.suptitle("Fig D: fat tail, risk-aware vs risk-blind (shield and fall response identical)")
    fig.tight_layout()
    path = path or OUT / "figD_tails.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=130 if title else 300, bbox_inches="tight")
    plt.close(fig)
    return path
