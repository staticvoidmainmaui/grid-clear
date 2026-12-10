"""Record /overhead/image_raw with the scenario overlay (started and stopped by `python run.py nav2 --record`).

    python3 ros/record_overhead.py <raw.mp4> <status.json> <frames.csv> [fps]

Each frame gets the overlay from ros/clip_overlay.py, drawn from the runner's latest state in <status.json>.
<frames.csv> logs that state per frame, so run.py can retime the clip afterwards (clip_overlay.retime).
"""
import csv
import json
import os
import signal
import sys

import cv2
import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from sensor_msgs.msg import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import clip_overlay  # noqa: E402
from gridclear.houses import aws_small_house as aws  # noqa: E402

LOG_FIELDS = ["frame", "t", "mode", "ph", "v", "fall", "target", "moving", "outcome"]


class Recorder(Node):
    def __init__(self, path: str, status_path: str, log_path: str, fps: float):
        super().__init__("gridclear_recorder")
        self.path, self.status_path, self.fps, self.writer, self.frames = path, status_path, fps, None, 0
        self.bridge = CvBridge()
        house = aws.build()
        self.nodes = {n.name: (n.x, n.y) for n in house.nodes}
        self.dock = house.nodes[house.dock].name
        self.status, self.mtime = None, None
        self.log_f = open(log_path, "w", newline="")
        self.log = csv.DictWriter(self.log_f, LOG_FIELDS)
        self.log.writeheader()
        self.create_subscription(Image, "/overhead/image_raw", self.on_image, 5)

    def read_status(self):
        try:
            m = os.stat(self.status_path).st_mtime_ns
            if m != self.mtime:
                with open(self.status_path) as f:
                    self.status = json.load(f)
                self.mtime = m
        except (OSError, ValueError):
            pass                                  # no status yet, or mid-write: keep the last one

    def on_image(self, msg: Image):
        self.read_status()
        if self.status is None:                   # still driving to the start node (untimed setup): skip
            return
        frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        frame = clip_overlay.draw(frame, self.status, self.nodes, self.dock)
        if self.writer is None:
            h, w = frame.shape[:2]
            self.writer = cv2.VideoWriter(self.path, cv2.VideoWriter_fourcc(*"mp4v"), self.fps, (w, h))
        self.writer.write(frame)
        s = self.status or {}
        self.log.writerow(dict(frame=self.frames, t=s.get("t", ""), mode=s.get("mode", ""), ph=s.get("ph", 0),
                               v=s.get("v", ""), fall=s.get("fall") or "", target=s.get("target") or "",
                               moving=int(bool(s.get("moving"))), outcome=s.get("outcome") or ""))
        self.frames += 1

    def close(self):
        if self.writer is not None:
            self.writer.release()
        self.log_f.close()
        self.get_logger().info(f"wrote {self.frames} frames to {self.path}")


def main():
    path, status_path, log_path = sys.argv[1:4]
    fps = float(sys.argv[4]) if len(sys.argv) > 4 else 10.0
    rclpy.init()
    node = Recorder(path, status_path, log_path, fps)
    stop = {"now": False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(now=True))
    signal.signal(signal.SIGINT, lambda *_: stop.update(now=True))
    while rclpy.ok() and not stop["now"]:
        rclpy.spin_once(node, timeout_sec=0.2)
    node.close()
    node.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
