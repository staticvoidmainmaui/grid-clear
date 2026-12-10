"""Record /overhead/image_raw to an mp4 (started and stopped by `python run.py nav2 --record`).

    python3 ros/record_overhead.py out/nav2/clips/<name>.mp4 [fps]
"""
import signal
import sys

import cv2
import rclpy
from cv_bridge import CvBridge
from rclpy.node import Node
from sensor_msgs.msg import Image


class Recorder(Node):
    def __init__(self, path: str, fps: float):
        super().__init__("gridclear_recorder")
        self.path, self.fps, self.writer, self.frames = path, fps, None, 0
        self.bridge = CvBridge()
        self.create_subscription(Image, "/overhead/image_raw", self.on_image, 5)

    def on_image(self, msg: Image):
        frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        if self.writer is None:
            h, w = frame.shape[:2]
            self.writer = cv2.VideoWriter(self.path, cv2.VideoWriter_fourcc(*"mp4v"), self.fps, (w, h))
        self.writer.write(frame)
        self.frames += 1

    def close(self):
        if self.writer is not None:
            self.writer.release()
        self.get_logger().info(f"wrote {self.frames} frames to {self.path}")


def main():
    path = sys.argv[1]
    fps = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0
    rclpy.init()
    node = Recorder(path, fps)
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
