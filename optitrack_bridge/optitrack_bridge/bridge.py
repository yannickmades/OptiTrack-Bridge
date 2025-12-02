#!/usr/bin/env python3
import threading
import argparse
import time
import math
from typing import Dict, Tuple, Iterable, List

import rclpy
from rclpy.node import Node

from geometry_msgs.msg import PoseStamped

from new_natnet_client.Client import NatNetClient, NatNetParams


# ---------- Hilfsfunktionen  ----------
def _mat3_to_quat(m: Iterable[float]) -> Tuple[float, float, float, float]:
    m = tuple(m)[:9]
    m00, m01, m02, m10, m11, m12, m20, m21, m22 = m
    t = m00 + m11 + m22
    if t > 0.0:
        s = math.sqrt(t + 1.0) * 2.0
        w = 0.25 * s
        x = (m21 - m12) / s
        y = (m02 - m20) / s
        z = (m10 - m01) / s
    elif (m00 > m11) and (m00 > m22):
        s = math.sqrt(1.0 + m00 - m11 - m22) * 2.0
        w = (m21 - m12) / s
        x = 0.25 * s
        y = (m01 + m10) / s
        z = (m02 + m20) / s
    elif m11 > m22:
        s = math.sqrt(1.0 + m11 - m00 - m22) * 2.0
        w = (m02 - m20) / s
        x = (m01 + m10) / s
        y = 0.25 * s
        z = (m12 + m21) / s
    else:
        s = math.sqrt(1.0 + m22 - m00 - m11) * 2.0
        w = (m10 - m01) / s
        x = (m02 + m20) / s
        y = (m12 + m21) / s
        z = 0.25 * s
    return (x, y, z, w)

def _q_norm(q: Tuple[float, float, float, float]) -> Tuple[float, float, float, float]:
    x, y, z, w = q
    n = math.sqrt(x*x + y*y + z*z + w*w)
    if n > 1e-12:
        inv = 1.0 / n
        return (x*inv, y*inv, z*inv, w*inv)
    return q


class OptiTrackBridge(Node):
    """
    Liest NatNet-Datenstream aus UDP-Port 1511 und publisht für jede ausgewählte RB-ID die Pose
    als geometry_msgs/msg/PoseStamped auf ein Topic /rb_<id>/pose.

    """

    def __init__(
        self,
        local_ip: str,
        rb_ids: List[int],
        server_ip: str = "192.168.1.100",
        frame_id: str = "optitrack_world",
        multicast_address: str = "239.255.42.99",   # Standard-Multicast-Adresse von NatNet
        cmd_port: int = 1510,
        data_port: int = 1511,
    ):
        super().__init__("optitrack_bridge")

        self.frame_id = frame_id
        self.want_ids = list(dict.fromkeys(rb_ids))  # IDs in eindeutiger Reihenfolge behalten
        if not self.want_ids:
            raise ValueError("Es wurden keine --rb-ids angegeben.")

        self._pubs: Dict[int, rclpy.publisher.Publisher] = {}

        # RB-ID -> ((x,y,z),(qx,qy,qz,qw))
        self._latest: Dict[int, Tuple[Tuple[float, float, float], Tuple[float, float, float, float]]] = {}
        self._lock = threading.Lock()

        params = NatNetParams(
            local_ip_address=local_ip,
            server_address=server_ip,
            use_multicast=True,
            multicast_address=multicast_address,
            command_port=cmd_port,
            data_port=data_port,
        )
        self.client = NatNetClient(params)

        # Timer fürs Daten auslesen und in ROS veröffentlichen
        self.create_timer(0.1, self._capture_pose)  # 10 Hz
        self.create_timer(0.1, self._publish_latest)    # 10 Hz

        # Client starten
        self._start_client(self.client)
        self.get_logger().info(
            f"Bridge gestartet: server={server_ip}, local={local_ip}, ids={self.want_ids}"
        )


    # ---------- NatNet Hilfe ----------
    def _rigid_bodies_iter(self, snap):
        if not hasattr(snap, "rigid_body_data"):
            return []
        rbd = getattr(snap, "rigid_body_data")

        for attr in ("bodies", "rigid_bodies"):
            if hasattr(rbd, attr):
                val = getattr(rbd, attr)
                return list(val) if hasattr(val, "__iter__") else [val]

        if hasattr(rbd, "__iter__") and not isinstance(rbd, (str, bytes)):
            return list(rbd)

        return [rbd]

    def _pose_from_rb(self, rb):
        # nur wenn Tracking aktiv, falls Flag existiert
        if hasattr(rb, "tracking") and not getattr(rb, "tracking"):
            return None

        # Position
        pos = None
        if hasattr(rb, "pos"):
            p = rb.pos
            if hasattr(p, "__iter__"):
                p = tuple(p)
                if len(p) >= 3:
                    pos = (float(p[0]), float(p[1]), float(p[2]))
            elif all(hasattr(p, a) for a in ("x", "y", "z")):
                pos = (float(p.x), float(p.y), float(p.z))
        elif hasattr(rb, "position"):
            p = rb.position
            pos = (p.x, p.y, p.z) if hasattr(p, "x") else tuple(p)

        # Orientierung
        quat = None
        if hasattr(rb, "rot"):
            q = rb.rot
            if all(hasattr(q, a) for a in ("x", "y", "z", "w")):
                quat = (float(q.x), float(q.y), float(q.z), float(q.w))
            elif hasattr(q, "__iter__"):
                qv = tuple(q)
                if len(qv) == 4:
                    if all(abs(v) <= 1.0 for v in qv):
                        quat = (float(qv[0]), float(qv[1]), float(qv[2]), float(qv[3]))
                    else:
                        quat = (float(qv[1]), float(qv[2]), float(qv[3]), float(qv[0]))
                elif len(qv) == 9:
                    quat = _mat3_to_quat(qv)
        elif hasattr(rb, "orientation"):
            q = rb.orientation
            quat = (q.x, q.y, q.z, q.w) if hasattr(q, "x") else tuple(q)

        if pos is None or quat is None:
            return None

        # normieren
        quat = _q_norm(quat)

        return (pos, quat)


    # ---------- Pose-Daten erfassen und speichern ----------
    def _capture_pose(self):
        snap = getattr(self.client, "last_mocap_data", None)
        now_ns = self.get_clock().now().nanoseconds

        if snap is None:
            return
            
        rbs = self._rigid_bodies_iter(snap)

        if not hasattr(self, "_rb_list_logged"):
            info = []
            for rb in rbs:
                rid = getattr(rb, "identifier", None)
                info.append(f"id={rid}")
            self.get_logger().info(f"[NatNet] gefundene RBs: {', '.join(info) if info else '<keine>'}")
            self._rb_list_logged = True

        selected = [rb for rb in rbs if getattr(rb, "identifier", None) in self.want_ids]

        updated_any = False
        for rb in selected:
            rid = getattr(rb, "identifier", None)
            pose = self._pose_from_rb(rb)
            if not pose:
                continue
            with self._lock:
                self._latest[rid] = pose
            updated_any = True

        if updated_any and (not hasattr(self, "_last_log") or now_ns - self._last_log > 1_000_000_000):
            lines = []
            for rid in self.want_ids:
                p = self._latest.get(rid)
                lines.append(f"id={rid} pos={p[0] if p else None}")
            self.get_logger().info("[Auswahl] " + "; ".join(lines))
            self._last_log = now_ns


    # ---------- Publish der aktuellsten Pose-Daten ----------
    def _publish_latest(self):
        with self._lock:
            ordered = [(rid, self._latest.get(rid)) for rid in self.want_ids]
        if not ordered:
            return

        now = self.get_clock().now().to_msg()
        for rid, data in ordered:
            if not data:
                continue
            (x, y, z), (qx, qy, qz, qw) = data

            # Quaternion-Komponenten normieren
            qnx, qny, qnz, qnw = _q_norm((qx, qy, qz, qw))

            # Publisher erstellen, falls noch nicht vorhanden
            if rid not in self._pubs:
                topic = f"/rb_{rid}/pose"
                self._pubs[rid] = self.create_publisher(PoseStamped, topic, 10)
                self.get_logger().info(f"[ROS] Publisher aktiv: {topic}")

            msg = PoseStamped()
            msg.header.stamp = now
            msg.header.frame_id = self.frame_id
            msg.pose.position.x = x
            msg.pose.position.y = y
            msg.pose.position.z = z
            msg.pose.orientation.x = qnx
            msg.pose.orientation.y = qny
            msg.pose.orientation.z = qnz
            msg.pose.orientation.w = qnw
            self._pubs[rid].publish(msg)


    # ---------- Client-Start-Hilfe ----------
    def _start_client(self, c):
        for m in ("connect", "start", "run"):
            if hasattr(c, m):
                try:
                    getattr(c, m)()
                    self.get_logger().info(f"[NatNet] {m}() aufgerufen")
                    break
                except Exception as e:
                    self.get_logger().warn(f"[NatNet] {m}() schlug fehl: {e}")


        def _pump():
            methods = [m for m in (
                "recv_loop", "loop", "spin",
                "update", "poll", "receive",
                "run_once"
            ) if hasattr(c, m)]
            if not methods:
                self.get_logger().warn("[NatNet] Keine Loop-/Poll-Methode gefunden; lese nur Snapshots.")
            while True:
                did = False
                for m in methods:
                    try:
                        getattr(c, m)()
                        did = True
                    except TypeError:
                        try:
                            getattr(c, m)(0.01)
                            did = True
                        except Exception:
                            pass
                    except Exception:
                        pass
                if not did:
                    time.sleep(0.02)

        t = threading.Thread(target=_pump, daemon=True)
        t.start()
        return t


def main():
    rclpy.init()
    p = argparse.ArgumentParser()
    p.add_argument("--local-ip", required=True, help="IP des Raspberry Pi")
    p.add_argument("--rb-ids", type=int, nargs="+", required=True, help="Liste von RB-IDs (z. B. --rb-ids 29 39)")
    p.add_argument("--server-ip", default="192.168.1.100", help="IP des Motive/OptiTrack-PCs")
    p.add_argument("--frame-id", default="optitrack_world")
    p.add_argument("--multicast-address", default="239.255.42.99")
    p.add_argument("--cmd-port", type=int, default=1510)
    p.add_argument("--data-port", type=int, default=1511)
    args, _ = p.parse_known_args()

    node = OptiTrackBridge(
        local_ip=args.local_ip,
        rb_ids=args.rb_ids,
        server_ip=args.server_ip,
        frame_id=args.frame_id,
        multicast_address=args.multicast_address,
        cmd_port=args.cmd_port,
        data_port=args.data_port,
    )
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
