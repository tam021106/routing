####################################################
# DVrouter.py
# Name:
# HUID:
#####################################################

import json
from router import Router
from packet import Packet


class DVrouter(Router):
    """Distance vector routing protocol implementation."""

    INFINITY = 16

    def __init__(self, addr, heartbeat_time):
        Router.__init__(self, addr)  # Initialize base class - DO NOT REMOVE
        self.heartbeat_time = heartbeat_time
        self.last_time = 0

        # {port: (endpoint_addr, link_cost)}
        self.neighbors = {}
        # {port: {dst_addr: cost}} - DV mới nhất nhận được từ hàng xóm qua từng port
        self.neighbor_dvs = {}
        # {dst_addr: (cost, out_port)} - Distance vector & bảng chuyển tiếp của router
        self.dv = {self.addr: (0, None)}

    def _recompute_dv(self):
        """Tính lại distance vector bằng Bellman-Ford. Trả về True nếu DV thay đổi."""
        all_dests = set(self.dv.keys())
        all_dests.add(self.addr)
        for port, (endpoint, _) in self.neighbors.items():
            all_dests.add(endpoint)
            all_dests.update(self.neighbor_dvs.get(port, {}).keys())

        new_dv = {}
        for dst in all_dests:
            if dst == self.addr:
                new_dv[dst] = (0, None)
                continue

            best_cost = self.INFINITY
            best_port = None

            for port, (endpoint, link_cost) in self.neighbors.items():
                # 1. Đường đi trực tiếp tới hàng xóm (quan trọng với cả router và client)
                if endpoint == dst:
                    cand_cost = min(link_cost, self.INFINITY)
                    if cand_cost < best_cost:
                        best_cost = cand_cost
                        best_port = port

                # 2. Đường đi gián tiếp thông qua DV của hàng xóm
                ndv = self.neighbor_dvs.get(port, {})
                if dst in ndv:
                    cand_cost = min(link_cost + ndv[dst], self.INFINITY)
                    if cand_cost < best_cost:
                        best_cost = cand_cost
                        best_port = port

            new_dv[dst] = (best_cost, best_port)

        changed = (new_dv != self.dv)
        self.dv = new_dv
        return changed

    def _broadcast_dv(self):
        """Gửi DV của router tới tất cả hàng xóm với kỹ thuật Poisoned Reverse."""
        for port, (endpoint, _) in self.neighbors.items():
            advertised_dv = {}
            for dst, (cost, out_port) in self.dv.items():
                # Poisoned Reverse: báo chi phí INFINITY cho tuyến đi ngược lại cổng này
                if out_port == port:
                    advertised_dv[dst] = self.INFINITY
                else:
                    advertised_dv[dst] = cost

            content = json.dumps(advertised_dv)
            pkt = Packet(Packet.ROUTING, self.addr, endpoint, content)
            self.send(port, pkt)

    def handle_packet(self, port, packet):
        """Process incoming packet."""
        if packet.kind != Packet.ROUTING:
            # Gói dữ liệu / traceroute: tra bảng chuyển tiếp
            entry = self.dv.get(packet.dst_addr)
            if entry is not None:
                cost, out_port = entry
                if out_port is not None and cost < self.INFINITY:
                    self.send(out_port, packet)
        else:
            # Bỏ qua nếu gói định tuyến đến từ một link vừa bị xóa
            if port not in self.neighbors:
                return
            received_dv = json.loads(packet.content)
            self.neighbor_dvs[port] = received_dv
            if self._recompute_dv():
                self._broadcast_dv()

    def handle_new_link(self, port, endpoint, cost):
        """Handle new link."""
        self.neighbors[port] = (endpoint, cost)
        self.neighbor_dvs[port] = {}
        self._recompute_dv()
        # Luôn broadcast để hàng xóm mới kết nối nhận được DV ngay lập tức
        self._broadcast_dv()

    def handle_remove_link(self, port):
        """Handle removed link."""
        self.neighbors.pop(port, None)
        self.neighbor_dvs.pop(port, None)
        if self._recompute_dv():
            self._broadcast_dv()

    def handle_time(self, time_ms):
        """Handle current time."""
        if time_ms - self.last_time >= self.heartbeat_time:
            self.last_time = time_ms
            self._broadcast_dv()

    def __repr__(self):
        """Representation for debugging in the network visualizer."""
        lines = [f"DVrouter(addr={self.addr})"]
        for dst, (cost, port) in sorted(self.dv.items()):
            lines.append(f"  {dst}: cost={cost}, port={port}")
        return "\n".join(lines)