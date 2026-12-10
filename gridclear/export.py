"""Write web/data.js for the demo viewer (data embedded so index.html opens by double-click)."""
from __future__ import annotations

import base64
import io
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from . import prior as prior_mod  # noqa: E402
from .houses import aws_small_house as aws  # noqa: E402
from .houses import procthor  # noqa: E402
from .mdp import Params  # noqa: E402
from .monitors import SPECS  # noqa: E402
from .sim import evaluate  # noqa: E402
from .solve import solve  # noqa: E402

WEB = Path(__file__).resolve().parents[1] / "web"
VIEW = (-9.8, -6.0, 9.8, 5.8)   # AWS crop in map frame (x0, y0, x1, y1)

PRESETS = [
    ("B=10, κ=2, blocked cost 0 (default)", dict(B=10, kappa=2, blocked_cost=0)),
    ("B=6, κ=2, blocked cost 0 (tight battery)", dict(B=6, kappa=2, blocked_cost=0)),
    ("B=10, κ=2, blocked cost 1 (W empty → MaxSat)", dict(B=10, kappa=2, blocked_cost=1)),
]


def _map_png() -> str:
    img, meta = aws.load_map()
    res, (ox, oy) = meta["resolution"], meta["origin"][:2]
    H = meta["height"]
    x0, y0, x1, y1 = VIEW
    c0, c1 = int((x0 - ox) / res), int((x1 - ox) / res)
    r0, r1 = H - int((y1 - oy) / res), H - int((y0 - oy) / res)
    crop = img[r0:r1, c0:c1]
    buf = io.BytesIO()
    plt.imsave(buf, crop, cmap="gray", vmin=0, vmax=255, format="png")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _grid(f, house, P, third):
    return [[[f(v, b, k) for k in range(third)] for b in range(P.B + 1)] for v in range(house.n)]


def config_payload(house, P: Params, episodes: int = 100) -> dict:
    S = solve(house, P)
    K = len(house.fetch_targets)
    W = S["W"]
    resp = {}
    for j, sol in S["responses"].items():
        pol, V = S["response_policy"][j], S["response_maxsat"][j]
        resp[j] = {
            "policy": _grid(lambda v, b, ph: pol.get((v, b, ph)), house, P, 2),
            "maxsat": _grid(lambda v, b, ph: round(V[(v, b, ph)], 4), house, P, 2),
            "inR": _grid(lambda v, b, ph: int((v, b, ph) in sol.asw), house, P, 2),
        }
    rows = evaluate(S, episodes=episodes, steps=300)
    return {
        "params": P.to_dict(),
        "nPatrol": S["n_patrol_states"], "nResponse": S["n_response_states"],
        "solveSeconds": round(S["solve_seconds"], 3),
        "W": _grid(lambda v, b, r: int((v, b, r) in W), house, P, K + 1),
        "Wsize": len(W),
        "minBattery": S["min_battery"],
        "patrolBlind": _grid(lambda v, b, r: S["patrol_blind"].get((v, b, r)), house, P, K + 1),
        "patrolAware": _grid(lambda v, b, r: S["patrol_aware"].get((v, b, r)), house, P, K + 1),
        "resp": resp,
        "metrics": rows,
    }


def house_payload(house, presets) -> dict:
    d = house.to_dict()
    d["prior"] = prior_mod.fall_prior(house)
    d["residentHome"] = next((i for i, nd in enumerate(house.nodes) if "living" in nd.name.lower()), house.dock)
    d["configs"] = []
    for label, kw in presets:
        P = Params(**kw)
        house.set_door_q(P.q, P.edge_q)
        d["configs"].append({"label": label, **config_payload(house, P)})
    return d


def calibrated_preset():
    """(label, params) from out/nav2/params_calibrated.json, if a Nav2 calibration was run (#10)."""
    path = WEB.parent / "out" / "nav2" / "params_calibrated.json"
    if not path.exists():
        return None
    d = json.loads(path.read_text(encoding="utf-8"))
    return ("B=10, κ=2, q calibrated in Nav2 (Gazebo)", dict(B=10, kappa=2, blocked_cost=0, edge_q=d["edge_q"]))


def export(n_heldout: int = 3) -> Path:
    houses = []
    cal = calibrated_preset()
    a = house_payload(aws.build(), PRESETS + ([cal] if cal else []))
    a["map"] = {"png": _map_png(), "extent": VIEW}
    a["label"] = "AWS Small House (design house)"
    houses.append(a)
    for h in procthor.load_heldout()[:n_heldout]:
        d = house_payload(h, PRESETS[:2])
        d["label"] = f"ProcTHOR held-out: {h.name} ({h.n} rooms)"
        houses.append(d)
    data = {"houses": houses, "specs": SPECS}
    WEB.mkdir(exist_ok=True)
    path = WEB / "data.js"
    path.write_text("window.GRIDCLEAR = " + json.dumps(data, separators=(",", ":")) + ";\n", encoding="utf-8")
    return path
