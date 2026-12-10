"""Overlay and retiming for the Nav2 demo clips (`python run.py nav2 --record`).

Drawing: the overhead camera (ros/overhead_camera.sdf) is fixed and looks straight down, so a map point (x, y)
lands on a known pixel. Every frame gets
  * a circle + name at every node (the dock as a square),
  * a star on the fall room while the robot is on its way (green once reached),
  * the current hop: a yellow line from the robot's node to a yellow ring on the target node,
  * a blocked try: the edge in red with an X; forced (adversarial) blocks as a red edge,
  * a panel: scenario, step, mode, battery bar and the M1-M4 status dots.
The runner's state comes from out/nav2/.status.json, written by run.py on every move.

Retiming (after recording): 1x for the first 2 s, 4x after that, back to 1x from 2 s before the robot first
reaches the fall room until 2 s after it starts moving again, 4x again, and 1x for the last 3 s.
"""
from __future__ import annotations

import csv
import math

import cv2
import numpy as np

# camera: ros/overhead_camera.sdf (pose 0 -0.3 17, looking down, hfov 1.15, 1280x720)
CAM_X, CAM_Y, CAM_Z, HFOV, W, H = 0.0, -0.3, 17.0, 1.15, 1280, 720
PX_PER_M = (W / 2) / math.tan(HFOV / 2) / CAM_Z

# BGR colours, close to the web viewer's palette
INK = (40, 34, 30)
PAPER = (250, 248, 245)
OK = (94, 160, 46)
BAD = (60, 60, 214)
AMBER = (0, 176, 245)
TARGET = (0, 215, 255)
MUTED = (150, 145, 140)
FONT = cv2.FONT_HERSHEY_SIMPLEX

FPS = 10
SPEED = 4
HEAD_S, AROUND_S, TAIL_S = 2.0, 2.0, 3.0


def px(x: float, y: float) -> tuple[int, int]:
    return int(round(W / 2 + (x - CAM_X) * PX_PER_M)), int(round(H / 2 - (y - CAM_Y) * PX_PER_M))


def _text(img, s, org, scale=0.5, color=INK, thick=1, bg=PAPER):
    cv2.putText(img, s, org, FONT, scale, bg, thick + 3, cv2.LINE_AA)
    cv2.putText(img, s, org, FONT, scale, color, thick, cv2.LINE_AA)


def _star(img, c, r, color):
    pts = []
    for k in range(10):
        a = -math.pi / 2 + k * math.pi / 5
        rr = r if k % 2 == 0 else r * 0.45
        pts.append((int(c[0] + rr * math.cos(a)), int(c[1] + rr * math.sin(a))))
    pts = np.array(pts, np.int32)
    cv2.fillPoly(img, [pts], color, cv2.LINE_AA)
    cv2.polylines(img, [pts], True, PAPER, 2, cv2.LINE_AA)


def _dot(img, c, state):
    col = OK if state == "ok" else BAD if state == "bad" else MUTED
    cv2.circle(img, c, 6, col, -1, cv2.LINE_AA)


def draw(frame, st: dict | None, nodes: dict[str, tuple[float, float]], dock: str) -> np.ndarray:
    """Draw the overlay onto a copy of `frame`. nodes: name -> (x, y) in the map frame."""
    img = frame.copy()
    st = st or {}
    P = {n: px(*xy) for n, xy in nodes.items()}

    # current hop
    tgt = st.get("target")
    if tgt and st.get("moving") and st.get("v") in P:
        cv2.line(img, P[st["v"]], P[tgt], TARGET, 3, cv2.LINE_AA)
    # forced (adversarial) blocks on top, and the latest blocked try
    for u, v in st.get("forced", []):
        a, b = P[u], P[v]
        cv2.line(img, a, b, BAD, 5, cv2.LINE_AA)
        _text(img, "door held shut", ((a[0] + b[0]) // 2 + 12, (a[1] + b[1]) // 2 + 22), 0.5, BAD, 1)
    if st.get("outcome") == "blocked" and st.get("target") and st.get("v"):
        a, b = P[st["v"]], P[st["target"]]
        cv2.line(img, a, b, BAD, 4, cv2.LINE_AA)
        m = ((a[0] + b[0]) // 2, (a[1] + b[1]) // 2)
        for d in (1, -1):
            cv2.line(img, (m[0] - 10, m[1] - 10 * d), (m[0] + 10, m[1] + 10 * d), BAD, 4, cv2.LINE_AA)
        _text(img, "door blocked", (m[0] + 14, m[1] - 8), 0.5, BAD, 1)

    # nodes
    for n, c in P.items():
        if n == dock:
            cv2.rectangle(img, (c[0] - 11, c[1] - 11), (c[0] + 11, c[1] + 11), PAPER, -1, cv2.LINE_AA)
            cv2.rectangle(img, (c[0] - 11, c[1] - 11), (c[0] + 11, c[1] + 11), INK, 2, cv2.LINE_AA)
            _text(img, f"{n} (dock)", (c[0] + 22, c[1] + 5), 0.5, INK, 1)
        else:
            cv2.circle(img, c, 10, PAPER, -1, cv2.LINE_AA)
            cv2.circle(img, c, 10, INK, 2, cv2.LINE_AA)
            _text(img, n, (c[0] + 22, c[1] + 5), 0.5, INK, 1)
    if tgt and st.get("moving") and tgt in P:
        cv2.circle(img, P[tgt], 18, TARGET, 4, cv2.LINE_AA)

    # fall room
    fall = st.get("fall")
    if fall in P and st.get("mode") == "response":
        reached = st.get("ph", 0) == 1
        _star(img, P[fall], 22, OK if reached else BAD)
        _text(img, "fall reached" if reached else "FALL", (P[fall][0] - 30, P[fall][1] - 28), 0.6,
              OK if reached else BAD, 2)

    # panel
    x0, y0, w, h = 12, 12, 330, 118
    over = img.copy()
    cv2.rectangle(over, (x0, y0), (x0 + w, y0 + h), PAPER, -1)
    img = cv2.addWeighted(over, 0.85, img, 0.15, 0)
    cv2.rectangle(img, (x0, y0), (x0 + w, y0 + h), INK, 1)
    title = st.get("title", "")
    cv2.putText(img, title[:34], (x0 + 10, y0 + 22), FONT, 0.55, INK, 1, cv2.LINE_AA)
    if st.get("stranded"):
        mode = "STRANDED (battery 0 away from dock)"
    elif st.get("mode") == "response":
        mode = f"response: to {fall}" if st.get("ph", 0) == 0 else "response: back to dock"
    else:
        mode = "patrol"
    cv2.putText(img, f"step {st.get('t', 0)}/{st.get('steps', 0)}   {mode}", (x0 + 10, y0 + 46), FONT, 0.45,
                BAD if st.get("stranded") else INK, 1, cv2.LINE_AA)
    B, b = max(1, st.get("B", 1)), st.get("b", 0)
    cv2.putText(img, "battery", (x0 + 10, y0 + 72), FONT, 0.45, INK, 1, cv2.LINE_AA)
    bx, bw = x0 + 80, 200
    cv2.rectangle(img, (bx, y0 + 61), (bx + bw, y0 + 75), MUTED, 1)
    frac = b / B
    cv2.rectangle(img, (bx + 1, y0 + 62), (bx + 1 + int((bw - 2) * frac), y0 + 74),
                  OK if frac > 0.5 else AMBER if frac > 0.2 else BAD, -1)
    cv2.putText(img, f"{b}/{B}", (bx + bw + 8, y0 + 73), FONT, 0.45, INK, 1, cv2.LINE_AA)
    mon = st.get("mon", {})
    for i, m in enumerate(("M1", "M2", "M3", "M4")):
        cx = x0 + 18 + i * 78
        _dot(img, (cx, y0 + 98), mon.get(m, "idle"))
        cv2.putText(img, m, (cx + 11, y0 + 103), FONT, 0.45, INK, 1, cv2.LINE_AA)
    return img


# ------------------------------------------------------------------ retiming
def slow_mask(rows: list[dict], n: int) -> list[bool]:
    """Which frames play at 1x. rows: per-frame status log written by the recorder."""
    slow = [False] * n
    head, around, tail = int(HEAD_S * FPS), int(AROUND_S * FPS), int(TAIL_S * FPS)
    for i in range(min(head, n)):
        slow[i] = True
    for i in range(max(0, n - tail), n):
        slow[i] = True
    arrive = next((i for i, r in enumerate(rows) if r["fall"] and r["v"] == r["fall"] and r["mode"] == "response"),
                  None)
    if arrive is not None:
        move = next((i for i in range(arrive + 1, n) if rows[i]["moving"] == "1"), n - 1)   # leaves again
        for i in range(max(0, arrive - around), min(n, move + around)):
            slow[i] = True
    return slow


def retime(src: str, log_csv: str, dst: str) -> tuple[int, int]:
    """Write `dst` from `src`: slow frames all kept, other frames every SPEED-th, with a '4x' badge."""
    with open(log_csv, newline="") as f:
        rows = list(csv.DictReader(f))
    cap = cv2.VideoCapture(src)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or len(rows)     # one log row per written frame
    rows = (rows + [rows[-1]] * n)[:n] if rows else [dict(fall="", v="", mode="", moving="0")] * n
    slow = slow_mask(rows, n)
    out = None
    kept, fast_i, i = 0, 0, -1
    while True:                                                  # stream: a clip is ~1500 HD frames
        ok, fr = cap.read()
        if not ok:
            break
        i += 1
        if i >= n:
            slow.append(True)
        if not slow[i]:
            fast_i += 1
            if fast_i % SPEED:
                continue
            fr = fr.copy()
            cv2.rectangle(fr, (W - 86, 12), (W - 12, 48), PAPER, -1)
            cv2.rectangle(fr, (W - 86, 12), (W - 12, 48), INK, 1)
            cv2.putText(fr, f"{SPEED}x >>", (W - 80, 38), FONT, 0.65, INK, 2, cv2.LINE_AA)
        else:
            fast_i = 0
        if out is None:
            out = cv2.VideoWriter(dst, cv2.VideoWriter_fourcc(*"mp4v"), FPS, (fr.shape[1], fr.shape[0]))
        out.write(fr)
        kept += 1
    cap.release()
    if out is not None:
        out.release()
    return n, kept
