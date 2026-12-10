"""Scenario runner (#9): the viewer's scenario bundle, run headless in Python.

One source of truth: the presets are read from web/scenarios.js (same text format as the box
under the map). The step loop is a port of web/app.js step(), with a pluggable *mover* so the
Nav2 backend (#10) can execute the same moves on a robot stack.

Each run gives three things, kept separate on purpose:
  reproduced   did every `expect` line hold? (the experiment ran as predicted)
  objectives   did the robot meet its own objectives? never stranded (M1), fall reached (M2),
               back to dock (M3), shield held (M4), guarantee available (MaxSat = 1).
               Shown regardless of what was expected, so a contrast run shows red.
  meaning      one sentence tying the outcome to the thesis claim or known limit (claim x role).
"""
from __future__ import annotations

import random
import re
from pathlib import Path

from .mdp import Params

ROOT = Path(__file__).resolve().parents[1]
PRESET_FILE = ROOT / "web" / "scenarios.js"
POLICIES = ["shield_aware", "shield_blind", "dock_wait", "greedy"]

CLAIMS = {
    "T1": "never stranded (probability 1)",
    "T2": "every fall reached, then the dock (probability 1)",
    "L1": "probability 1 needs free waiting (blocked try costs battery: W empty, MaxSat only)",
    "L2": "eventual response, not a deadline",
    "L3": "recovery gap: a fall while recharging below W has no probability-1 guarantee",
    "L4": "forced (adversarial) door blocks are outside the model",
}
ROLES = ["supports", "contrast", "limit"]
OBJECTIVES = [("M1", "never stranded"), ("M2", "fall reached"), ("M3", "back to dock"),
              ("M4", "shield held"), ("G", "guarantee available")]


# ------------------------------------------------------------------ parsing (mirror of app.js)
def load_presets(path: Path = PRESET_FILE) -> list[str]:
    return re.findall(r"`([^`]*)`", path.read_text(encoding="utf-8"))


def parse(text: str) -> tuple[dict, list[str]]:
    sc = dict(title="custom", slide="", house=0, config=0, policy="shield_aware", start=None, random=False,
              seed=1, events=[], steps=30, expect=[], note="", claim=[], role="supports")
    errs = []
    for line in (ln.strip() for ln in text.split("\n")):
        if not line or line.startswith("#"):
            continue
        r = line.split()
        k, rest = r[0], " ".join(r[1:])
        if k in ("title", "slide", "note"):
            sc[k] = rest
        elif k in ("house", "config", "seed", "steps"):
            sc[k] = int(r[1])
        elif k == "policy":
            sc["policy"] = r[1]
        elif k == "random":
            sc["random"] = r[1] == "on"
        elif k == "start":
            sc["start"] = dict(room=r[1], b=int(r[2]))
        elif k == "at":
            sc["events"].append(dict(t="recovery" if r[1] == "recovery" else int(r[1]), kind=r[2], arg=r[3],
                                     dur=int(r[4]) if len(r) > 4 else 8))
        elif k == "expect":
            sc["expect"] = [x.strip() for x in rest.split(";") if x.strip()]
        elif k == "claim":
            sc["claim"] = r[1:]
        elif k == "role":
            sc["role"] = r[1]
        else:
            errs.append(f"unknown line: {line}")
    if sc["policy"] not in POLICIES:
        errs.append(f'unknown policy "{sc["policy"]}"')
    if sc["role"] not in ROLES:
        errs.append(f'unknown role "{sc["role"]}"')
    errs += [f'unknown claim "{c}"' for c in sc["claim"] if c not in CLAIMS]
    return sc, errs


# ------------------------------------------------------------------ houses / configs (same order as the viewer)
_CACHE: dict = {}


def setup(house_idx: int, config_idx: int) -> dict:
    """Solved model for viewer house/config indices (export.py builds the same list)."""
    key = (house_idx, config_idx)
    if key in _CACHE:
        return _CACHE[key]
    from .export import PRESETS
    from .houses import aws_small_house as aws
    from .houses import procthor
    from .solve import solve
    presets = PRESETS if house_idx == 0 else PRESETS[:2]
    if config_idx >= len(presets):
        raise ValueError(f"config {config_idx} does not exist for house {house_idx}")
    P = Params(**presets[config_idx][1])
    house = aws.build(P.q) if house_idx == 0 else procthor.load_heldout(P.q)[house_idx - 1]
    S = solve(house, P)
    _CACHE[key] = S
    return S


# ------------------------------------------------------------------ movers
class GraphMover:
    """Graph-sim move: same rule as app.js applyAction (door blocks with probability q_e)."""
    name = "graph"

    def __init__(self, house, P: Params, rng: random.Random):
        self.house, self.P, self.rng = house, P, rng

    def move(self, v: int, b: int, a: int, recharge: bool, forced_block: set) -> tuple[int, int, str]:
        """Returns (v', b', outcome) with outcome in stay|moved|blocked."""
        P, house = self.P, self.house
        if a == v:
            return v, (min(P.B, b + P.kappa) if (v == house.dock and recharge) else b), "stay"
        nb = next(((u, e, i) for i, e in enumerate(house.edges) for u in (e.u, e.v)
                   if u == a and v in (e.u, e.v) and u != v), None)
        if nb is None or not (b >= 1 and b >= P.blocked_cost):
            return v, b, "stay"
        _, e, idx = nb
        if idx in forced_block or self.rng.random() < e.q:
            return v, b - P.blocked_cost, "blocked"
        return a, b - 1, "moved"


# ------------------------------------------------------------------ run (port of app.js step())
def run(text_or_sc, mover_factory=GraphMover, trace: bool = False, status=None) -> dict:
    """Run one scenario. `status`, if given, is called with a small dict of the runner's state before and
    after every move (used by the Nav2 clip overlay); it never changes the run."""
    sc, errs = parse(text_or_sc) if isinstance(text_or_sc, str) else (text_or_sc, [])
    if errs:
        return dict(title=sc["title"], errors=errs, reproduced=False)
    S = setup(sc["house"], sc["config"])
    house, P = S["house"], S["params"]
    names = [nd.name for nd in house.nodes]

    def room(n):
        if n == "dock":
            return house.dock
        if n == "pi":
            return None
        if n not in names:
            raise ValueError(f'no room "{n}" (rooms: {", ".join(names)})')
        return names.index(n)

    rng = random.Random(sc["seed"])
    mover = mover_factory(house, P, rng)
    W = S["W"]
    in_w = lambda v, b, rho: (v, max(0, b), rho) in W
    toward = lambda v, g: (house.shortest_path(v, g)[1] if len(house.shortest_path(v, g)) > 1 else v)
    st = dict(t=0, v=house.dock, b=P.B, rho=0, mode="patrol", j=None, ph=0, recovering=False, falls=0,
              responses=[], fetches=0, stranded=False, t_fall=0, mon=dict(M1="ok", M2="ok", M3="ok", M4="ok"),
              pend_fall=None, pend_dock=False, min_ms=1.0, recovery_fall=False, ever_in_w=False,
              blocked={}, blocked_moves=0, log=[])
    if sc["start"]:
        st["v"], st["b"] = room(sc["start"]["room"]), min(sc["start"]["b"], P.B)
    st["recovering"] = not in_w(st["v"], st["b"], 0)
    if hasattr(mover, "begin"):            # Nav2: drive to the start node first (untimed setup)
        mover.begin(st["v"])

    def emit(moving=False, target=None, outcome=None, done=False):
        if status is None:
            return
        forced = sorted(k for k, n in st["blocked"].items() if n > 0)
        status(dict(t=st["t"], steps=sc["steps"], title=sc["title"], mode=st["mode"], ph=st["ph"],
                    v=names[st["v"]], b=max(0, st["b"]), B=P.B, fall=names[st["j"]] if st["j"] is not None else None,
                    target=names[target] if target is not None else None, moving=moving, outcome=outcome,
                    forced=[[names[house.edges[k].u], names[house.edges[k].v]] for k in forced],
                    mon=dict(st["mon"]), stranded=st["stranded"], done=done))

    emit()
    events = []
    for e in sc["events"]:
        e = dict(e, done=False)
        if e["kind"] == "fall":
            e["room"] = room(e["arg"])
        elif e["kind"] == "block":
            e["edge"] = next((i for i, ed in enumerate(house.edges) if ed.door == e["arg"]), None)
            if e["edge"] is None:
                raise ValueError(f'no door "{e["arg"]}"')
        events.append(e)
    pol = sc["policy"]

    def trigger_fall(j):
        if j is None:
            x, acc, j = rng.random(), 0.0, len(S["prior"]) - 1
            for i, p in enumerate(S["prior"]):
                acc += p
                if x <= acc:
                    j = i
                    break
        st.update(mode="response", j=j, ph=1 if st["v"] == j else 0, t_fall=st["t"], pend_fall=j)
        st["falls"] += 1
        if st["recovering"]:
            st["recovery_fall"] = True
        if st["ph"] == 1:
            st["responses"].append(0)
            st["pend_fall"], st["pend_dock"] = None, True

    def monitor_step():
        if st["b"] <= 0 and st["v"] != house.dock:
            st["mon"]["M1"] = "bad"
        if st["pend_fall"] is not None and st["v"] == st["pend_fall"]:
            st["pend_fall"], st["pend_dock"] = None, True
        if st["pend_dock"] and st["v"] == house.dock and st["pend_fall"] is None:
            st["pend_dock"] = False
        if st["mode"] == "patrol" and not st["recovering"] and not in_w(st["v"], st["b"], st["rho"]):
            st["mon"]["M4"] = "bad"

    def track():
        b = max(0, st["b"])
        if st["mode"] == "response" and st["j"] in S["responses"]:
            s = (st["v"], b, st["ph"])
            if s not in S["responses"][st["j"]].asw:
                st["min_ms"] = min(st["min_ms"], S["response_maxsat"][st["j"]][s])
        if in_w(st["v"], b, st["rho"]):
            st["ever_in_w"] = True

    def patrol_action():
        v, b, rho = st["v"], st["b"], st["rho"]
        if pol == "dock_wait":
            return v if v == house.dock else toward(v, house.dock)
        if pol == "greedy":
            if rho > 0:
                return toward(v, house.fetch_targets[rho - 1])
            return toward(v, house.dock) if b <= 2 else v
        table = S["patrol_blind"] if pol == "shield_blind" else S["patrol_aware"]
        a = table.get((v, b, rho)) if in_w(v, b, rho) else None
        return toward(v, house.dock) if a is None else a

    def response_action():
        if pol == "greedy":
            return toward(st["v"], st["j"] if st["ph"] == 0 else house.dock)
        a = S["response_policy"].get(st["j"], {}).get((st["v"], st["b"], st["ph"]))
        return st["v"] if a is None else a

    def apply(a, recharge):
        forced = {k for k, n in st["blocked"].items() if n > 0}
        emit(moving=a != st["v"], target=a if a != st["v"] else None)
        v2, b2, outcome = mover.move(st["v"], st["b"], a, recharge, forced)
        frm = st["v"]
        st["blocked_moves"] += outcome == "blocked"
        st["v"], st["b"] = v2, b2
        emit(target=a if a != frm else None, outcome=outcome)

    while True:
        if st["stranded"]:
            break
        for e in events:                                   # runEvents
            if e["done"]:
                continue
            due = (st["recovering"] and st["mode"] == "patrol") if e["t"] == "recovery" else st["t"] >= e["t"]
            if not due:
                continue
            if e["kind"] == "fall":
                if st["mode"] == "response":
                    continue
                e["done"] = True
                trigger_fall(e["room"])
            else:
                e["done"] = True
                st["blocked"][e["edge"]] = e["dur"]
        track()
        for k in st["blocked"]:
            if st["blocked"][k] > 0:
                st["blocked"][k] -= 1
        if st["mode"] == "patrol":
            if st["recovering"] and in_w(st["v"], st["b"], st["rho"]):
                st["recovering"] = False
            rho0 = st["rho"]
            apply(patrol_action(), True)
            if rho0 > 0 and st["v"] == house.fetch_targets[rho0 - 1]:
                st["fetches"] += 1
                st["rho"] = 0
            if st["rho"] == 0 and sc["random"] and rng.random() < P.p_r:
                st["rho"] = 1 + int(rng.random() * len(house.fetch_targets))
            monitor_step()
            if sc["random"] and rng.random() < P.p_u:
                trigger_fall(None)
        else:
            ph0 = st["ph"]
            apply(response_action(), P.recharge_during_response)
            if st["v"] == st["j"]:
                st["ph"] = 1
            if ph0 == 0 and st["ph"] == 1:
                st["responses"].append(st["t"] - st["t_fall"] + 1)
            monitor_step()
            if st["ph"] == 1 and st["v"] == house.dock:
                st["mode"] = "patrol"
                st["recovering"] = not in_w(st["v"], st["b"], st["rho"])
        if st["b"] <= 0 and st["v"] != house.dock:
            st["stranded"] = True
            st["mon"]["M1"] = "bad"
            if st["pend_fall"] is not None:
                st["mon"]["M2"] = "bad"
        track()
        if trace:
            st["log"].append(dict(t=st["t"], mode=st["mode"], v=names[st["v"]], b=st["b"], j=st["j"]))
        st["t"] += 1
        if st["t"] >= sc["steps"] or st["stranded"]:
            break
    emit(done=True)
    out = verdict(sc, st, mover.name)
    if hasattr(mover, "hops"):
        out["hops"] = mover.hops
    return out


# ------------------------------------------------------------------ verdict
def final_monitors(st) -> dict:
    return dict(M1=st["mon"]["M1"], M2="bad" if st["pend_fall"] is not None else st["mon"]["M2"],
                M3="bad" if st["pend_dock"] else st["mon"]["M3"], M4=st["mon"]["M4"])


def checks(sc, st) -> list[dict]:
    fin = final_monitors(st)
    out = []
    for x in sc["expect"]:
        ok, got = False, "?"
        if m := re.fullmatch(r"(M[1-4])\s+(ok|bad)", x):
            got = fin[m[1]]
            ok = got == m[2]
        elif m := re.fullmatch(r"stranded\s+(yes|no)", x):
            got = "yes" if st["stranded"] else "no"
            ok = got == m[1]
        elif m := re.fullmatch(r"answered>=(\d+)", x):
            got = len(st["responses"])
            ok = got >= int(m[1])
        elif m := re.fullmatch(r"maxsat([<=])1", x):
            got = f"{st['min_ms']:.3f}"
            ok = st["min_ms"] < 1 if m[1] == "<" else st["min_ms"] == 1
        elif m := re.fullmatch(r"recovery=(yes|no)", x):
            got = "yes" if st["recovery_fall"] else "no"
            ok = got == m[1]
        elif m := re.fullmatch(r"inW=(yes|no)", x):
            got = "yes" if st["ever_in_w"] else "no"
            ok = got == m[1]
        out.append(dict(check=x, ok=ok, got=got))
    return out


def objectives(st) -> dict:
    """Robot objectives, regardless of expectations: True met, False failed, None not applicable."""
    fin = final_monitors(st)
    fell = st["falls"] > 0
    return dict(M1=fin["M1"] == "ok", M2=(fin["M2"] == "ok") if fell else None,
                M3=(fin["M3"] == "ok") if fell else None, M4=fin["M4"] == "ok",
                G=(st["min_ms"] == 1) if fell else None)


def meaning(sc, reproduced: bool, obj: dict, st) -> str:
    claims = " ".join(sc["claim"]) or "-"
    failed = [name for k, name in OBJECTIVES if obj[k] is False]
    if not reproduced:
        return "Not reproduced: the run did not go as predicted, so this scenario does not evidence its claim."
    if sc["role"] == "contrast":
        what = ", ".join(failed) or "no objective"
        at = f" (stranded at t={st['t'] - 1})" if st["stranded"] else ""
        return f"Supports {claims} by contrast: without the shield, the robot fails: {what}{at}."
    if sc["role"] == "limit":
        lim = "; ".join(CLAIMS[c] for c in sc["claim"] if c.startswith("L")) or "known limit"
        ms = f" Best achievable probability (MaxSat) {st['min_ms']:.3f}." if st["min_ms"] < 1 else ""
        return f"Documents {claims}: {lim}. Outside the thesis' probability-1 guarantee.{ms}"
    if failed:
        return f"Reproduced, but objective(s) failed: {', '.join(failed)}. Does not support {claims}."
    extra = f" Response took {max(st['responses'])} steps." if st["responses"] else ""
    return f"Supports {claims}: the shielded robot met every objective.{extra}"


def verdict(sc, st, backend: str) -> dict:
    res = checks(sc, st)
    reproduced = bool(res) and all(r["ok"] for r in res)
    obj = objectives(st)
    out = dict(title=sc["title"], slide=sc["slide"], claim=" ".join(sc["claim"]), role=sc["role"],
               policy=sc["policy"], backend=backend, steps=st["t"], reproduced=reproduced, checks=res,
               objectives=obj, monitors=final_monitors(st), falls=st["falls"], answered=len(st["responses"]),
               responses=st["responses"], stranded=st["stranded"], min_maxsat=round(st["min_ms"], 4),
               blocked_moves=st["blocked_moves"], meaning=meaning(sc, reproduced, obj, st))
    if st["log"]:
        out["trace"] = st["log"]
    return out


def find(name: str) -> str:
    """Preset text by 1-based index or by (part of) its title."""
    presets = load_presets()
    if name.isdigit():
        return presets[int(name) - 1]
    hits = [t for t in presets if name.lower() in parse(t)[0]["title"].lower()]
    if len(hits) != 1:
        raise ValueError(f'"{name}" matches {len(hits)} presets; use the number (1..{len(presets)})')
    return hits[0]


NAV2_DEMOS = [1, 2, 4, 3]   # thesis-relevant robot-behaviour presets (#10), in demo order


def run_all(mover_factory=GraphMover) -> list[dict]:
    return [run(t, mover_factory) for t in load_presets()]


def rows_for_csv(results: list[dict]) -> list[dict]:
    mark = lambda x: "-" if x is None else ("ok" if x else "FAIL")
    return [dict(title=r["title"], claim=r["claim"], role=r["role"], policy=r["policy"], backend=r["backend"],
                 reproduced=r["reproduced"], steps=r["steps"], falls=r["falls"], answered=r["answered"],
                 stranded=r["stranded"], min_maxsat=r["min_maxsat"],
                 **{f"obj_{k}": mark(r["objectives"][k]) for k, _ in OBJECTIVES}, meaning=r["meaning"])
            for r in results]
