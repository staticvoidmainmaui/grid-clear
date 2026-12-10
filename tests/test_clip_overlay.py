"""Nav2 clip overlay: the status hook never changes a run, and the retiming windows are where they should be."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ros"))
import clip_overlay as co  # noqa: E402
from gridclear import scenarios as scn  # noqa: E402
from gridclear.houses import aws_small_house as aws  # noqa: E402


def _frames(log):
    """Fake recording: 40 frames per moving state, 2 per other state, as the recorder logs them."""
    rows = []
    for d in log:
        for _ in range(40 if d["moving"] else 2):
            rows.append(dict(fall=d["fall"] or "", v=d["v"], mode=d["mode"], moving=str(int(d["moving"]))))
    return rows


def test_status_hook_does_not_change_runs():
    for n in scn.NAV2_DEMOS:
        text = scn.find(str(n))
        log = []
        a, b = scn.run(text), scn.run(text, status=log.append)
        assert a == b and log and log[-1]["done"]


def test_slow_windows():
    log = []
    scn.run(scn.find("2"), status=log.append)        # door blocked mid-response: fall in study
    rows = _frames(log)
    n = len(rows)
    slow = co.slow_mask(rows, n)
    head, around, tail = int(co.HEAD_S * co.FPS), int(co.AROUND_S * co.FPS), int(co.TAIL_S * co.FPS)
    arrive = next(i for i, r in enumerate(rows) if r["fall"] and r["v"] == r["fall"])
    leave = next(i for i in range(arrive + 1, n) if rows[i]["moving"] == "1")
    assert all(slow[:head]) and all(slow[n - tail:])                  # start and last 3 s at 1x
    assert all(slow[arrive - around:leave + around])                  # 2 s before reaching ... 2 s after leaving
    assert not slow[head] and not slow[arrive - around - 1] and not slow[leave + around]
    later = [i for i, r in enumerate(rows) if r["fall"] and r["v"] == r["fall"] and i > leave + around]
    assert not any(slow[i] for i in later if i < n - tail)            # only the first arrival is slowed


def test_overlay_draws_inside_frame():
    h = aws.build()
    nodes = {nd.name: (nd.x, nd.y) for nd in h.nodes}
    for x, y in nodes.values():
        u, v = co.px(x, y)
        assert 0 <= u < co.W and 0 <= v < co.H
    log = []
    scn.run(scn.find("2"), status=log.append)
    frame = np.zeros((co.H, co.W, 3), np.uint8)
    out = co.draw(frame, next(d for d in log if d["outcome"] == "blocked"), nodes, h.nodes[h.dock].name)
    assert out.shape == frame.shape and out.any()
