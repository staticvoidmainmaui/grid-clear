"""Nav2 backend (#10): execute the MDP's moves on TurtleBot3 + Nav2 in Gazebo.

Imported only by `run.py nav2 | calibrate` (needs ROS 2 Humble: rclpy, nav2_msgs). The graph code
(solve, mdp, hard, monitors, sim) is untouched: this module only replaces the *move step*.

Design (matches the graph model):
  * one hop per goal: Nav2 only ever gets the adjacent node's waypoint, never a far room, so it
    cannot reroute through rooms the MDP did not plan for;
  * door blocking uses the same q_e draw from the same RNG as GraphMover, before any goal is sent:
    blocked -> no goal, robot stays put. A real Nav2 failure is also treated as "blocked" and
    logged separately as nav2_fail (the robot is driven back to the node it left);
  * battery stays logical: one unit per hop, so a slow hop can never strand the robot (M1),
    and the monitors count logical steps, not seconds;
  * progress-based timeout: a hop is aborted only after stall_s seconds without 5 cm of progress
    (Nav2 recoveries run meanwhile), then retried once. A slow hop that is still moving is kept.
"""
from __future__ import annotations

import math
import time

import rclpy
from action_msgs.msg import GoalStatus
from geometry_msgs.msg import PoseStamped, PoseWithCovarianceStamped
from nav2_msgs.action import NavigateToPose
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.parameter import Parameter
from rclpy.qos import DurabilityPolicy, QoSProfile


class Nav2Client(Node):
    def __init__(self, house, stall_s: float = 20.0, max_hop_s: float = 180.0):
        super().__init__("gridclear_nav2")
        self.set_parameters([Parameter("use_sim_time", Parameter.Type.BOOL, True)])
        self.house, self.stall_s, self.max_hop_s = house, stall_s, max_hop_s
        self.ac = ActionClient(self, NavigateToPose, "navigate_to_pose")
        self._pos = None

    def locate(self, timeout: float = 10.0) -> int:
        """Nearest node to the AMCL pose (the robot may be left anywhere by an earlier run)."""
        got = []
        sub = self.create_subscription(PoseWithCovarianceStamped, "amcl_pose", got.append,
                                       QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL))
        t0 = time.monotonic()
        while not got and time.monotonic() - t0 < timeout:
            rclpy.spin_once(self, timeout_sec=0.2)
        self.destroy_subscription(sub)
        if not got:
            return self.house.dock
        p = got[-1].pose.pose.position
        return min(range(len(self.house.nodes)), key=lambda i: math.dist((p.x, p.y), (self.house.nodes[i].x, self.house.nodes[i].y)))

    def wait_ready(self, timeout: float = 120.0) -> bool:
        return self.ac.wait_for_server(timeout_sec=timeout)

    def _pose(self, u: int, yaw: float) -> PoseStamped:
        p = PoseStamped()
        p.header.frame_id = "map"
        p.header.stamp = self.get_clock().now().to_msg()
        nd = self.house.nodes[u]
        p.pose.position.x, p.pose.position.y = float(nd.x), float(nd.y)
        p.pose.orientation.z, p.pose.orientation.w = math.sin(yaw / 2), math.cos(yaw / 2)
        return p

    def _feedback(self, msg):
        # progress = how far the robot itself has moved. distance_remaining is 0.0 until Nav2 has a plan
        # and jumps on replans, so it cannot tell a stalled robot from a moving one.
        p = msg.feedback.current_pose.pose.position
        self._pos = (p.x, p.y)

    def _attempt(self, u: int, yaw: float) -> bool:
        goal = NavigateToPose.Goal()
        goal.pose = self._pose(u, yaw)
        self._pos = None
        fut = self.ac.send_goal_async(goal, feedback_callback=self._feedback)
        rclpy.spin_until_future_complete(self, fut, timeout_sec=30.0)
        handle = fut.result()
        if handle is None or not handle.accepted:
            return False
        res = handle.get_result_async()
        t0 = best_t = time.monotonic()
        anchor = None                     # last pose at which the robot had made 5 cm of progress
        while not res.done():
            rclpy.spin_once(self, timeout_sec=0.2)
            now = time.monotonic()
            if self._pos is not None and (anchor is None or math.dist(self._pos, anchor) > 0.05):
                anchor, best_t = self._pos, now
            if now - best_t > self.stall_s or now - t0 > self.max_hop_s:
                cf = handle.cancel_goal_async()
                rclpy.spin_until_future_complete(self, cf, timeout_sec=10.0)
                return False
        return res.result().status == GoalStatus.STATUS_SUCCEEDED

    def go(self, v: int, u: int, retries: int = 1) -> tuple[bool, float]:
        """Drive the single hop v -> u. Returns (success, seconds)."""
        yaw = math.atan2(self.house.nodes[u].y - self.house.nodes[v].y, self.house.nodes[u].x - self.house.nodes[v].x) \
            if u != v else 0.0
        t0 = time.monotonic()
        for _ in range(1 + retries):
            if self._attempt(u, yaw):
                return True, time.monotonic() - t0
        return False, time.monotonic() - t0

    def drive_to(self, path: list[int]) -> bool:
        """Setup moves (not part of a run): follow a node path hop by hop."""
        for a, b in zip(path, path[1:]):
            if not self.go(a, b, retries=3)[0]:
                return False
        return True


_CLIENT: Nav2Client | None = None
_LOCATION: int | None = None          # node the robot physically stands at


def client(house) -> Nav2Client:
    global _CLIENT
    if _CLIENT is None:
        if not rclpy.ok():
            rclpy.init()
        _CLIENT = Nav2Client(house)
        if not _CLIENT.wait_ready():
            raise RuntimeError("Nav2 action server navigate_to_pose not available: is ros/launch/gridclear_sim.launch.py running?")
    return _CLIENT


def shutdown():
    global _CLIENT
    if _CLIENT is not None:
        _CLIENT.destroy_node()
        _CLIENT = None
    if rclpy.ok():
        rclpy.shutdown()


class Nav2Mover:
    """Same interface as gridclear.scenarios.GraphMover."""
    name = "nav2"

    def __init__(self, house, P, rng):
        self.house, self.P, self.rng = house, P, rng
        self.nav = client(house)
        self.hops: list[dict] = []        # per-hop log for out/nav2/

    def begin(self, v: int) -> None:
        """Before a run: drive the robot to the scenario's start node (untimed setup)."""
        global _LOCATION
        here = self.nav.locate() if _LOCATION is None else _LOCATION
        if here != v and not self.nav.drive_to(self.house.shortest_path(here, v)):
            raise RuntimeError(f"could not drive to the start node {self.house.nodes[v].name}")
        _LOCATION = v

    def move(self, v: int, b: int, a: int, recharge: bool, forced_block: set) -> tuple[int, int, str]:
        global _LOCATION
        P, house = self.P, self.house
        if a == v:
            return v, (min(P.B, b + P.kappa) if (v == house.dock and recharge) else b), "stay"
        nb = next(((u, e, i) for i, e in enumerate(house.edges) for u in (e.u, e.v)
                   if u == a and v in (e.u, e.v) and u != v), None)
        if nb is None or not (b >= 1 and b >= P.blocked_cost):
            return v, b, "stay"
        _, e, idx = nb
        rec = dict(frm=house.nodes[v].name, to=house.nodes[a].name, door=e.door or "", outcome="", seconds=0.0)
        if idx in forced_block or self.rng.random() < e.q:       # same draw as GraphMover: no goal is sent
            rec["outcome"] = "blocked_model"
            self.hops.append(rec)
            return v, b - P.blocked_cost, "blocked"
        ok, secs = self.nav.go(v, a)
        rec["seconds"] = round(secs, 2)
        if ok:
            rec["outcome"] = "moved"
            self.hops.append(rec)
            _LOCATION = a
            return a, b - 1, "moved"
        rec["outcome"] = "nav2_fail"                              # real failure = blocked; go back to v
        self.hops.append(rec)
        self.nav.go(v, v, retries=2)                              # back onto node v's pose
        _LOCATION = v
        return v, b - P.blocked_cost, "blocked"


def calibrate(house, hops: int = 10, only: set | None = None) -> list[dict]:
    """Open-door check: every edge (or the names in `only`, e.g. {"living-tv"}), `hops` single-hop goals
    alternating direction, no q_e draws."""
    global _LOCATION
    nav = client(house)
    here = nav.locate() if _LOCATION is None else _LOCATION
    rows = []
    for e in house.edges:
        if only and f"{house.nodes[e.u].name}-{house.nodes[e.v].name}" not in only:
            continue
        if not nav.drive_to(house.shortest_path(here, e.u)):
            raise RuntimeError(f"could not reach {house.nodes[e.u].name}")
        here, times, fails = e.u, [], 0
        for k in range(hops):
            dst = e.v if here == e.u else e.u
            ok, secs = nav.go(here, dst, retries=0)
            if ok:
                times.append(secs)
                here = dst
            else:
                fails += 1
                nav.go(here, here, retries=2)                   # back onto the node; retry the same hop
        mean = sum(times) / len(times) if times else float("nan")
        sd = (sum((t - mean) ** 2 for t in times) / (len(times) - 1)) ** 0.5 if len(times) > 1 else 0.0
        rows.append(dict(edge=f"{house.nodes[e.u].name}-{house.nodes[e.v].name}", door=e.door or "",
                         attempts=hops, fails=fails, fail_rate=round(fails / hops, 3),
                         mean_time_s=round(mean, 2), sd_time_s=round(sd, 2)))
    _LOCATION = here
    return rows
