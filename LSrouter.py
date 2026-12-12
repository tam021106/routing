####################################################
# LSrouter.py
# Name:
# HUID:
#####################################################

import heapq
import json
from router import Router
from packet import Packet


class LSrouter(Router):
    """Link state routing protocol implementation."""

    def __init__(self, addr, heartbeat_time):
        Router.__init__(self, addr)  # Initialize base class - DO NOT REMOVE
        self.heartbeat_time = heartbeat_time
        self.last_time = 0

        self.seq_num = 0
        # {port: (endpoint_addr, link_cost)}
        self.neighbors = {}
        # {router_addr: (seq_num, {neighbor_addr: cost})}
        self.lsdb = {self.addr: (0, {})}
        # {dst_addr: out_port}
        self.forwarding_table = {}

    def _update_own_ls(self):
        """Tăng sequence number và cập nhật trạng thái liên kết của chính router."""
        links = {}
        for _, (endpoint, cost) in self.neighbors.items():
            if endpoint not in links or cost < links[endpoint]:
                links[endpoint] = cost

        self.seq_num += 1
        self.lsdb[self.addr] = (self.seq_num, links)

    def _make_lsp_content(self, origin, seq_num, links):
        """Đóng gói Link-State Packet thành chuỗi JSON."""
        return json.dumps({
            "origin": origin,
            "seq": seq_num,
            "links": links,
        })

    def _flood(self, origin, content, exclude_port=None):
        """Phát tán LSP ra tất cả các cổng trừ exclude_port."""
        for port, (endpoint, _) in self.neighbors.items():
            if port == exclude_port:
                continue
            pkt = Packet(Packet.ROUTING, origin, endpoint, content)
            self.send(port, pkt)

    def _recompute_routes(self):
        """Chạy thuật toán Dijkstra trên LSDB để cập nhật bảng chuyển tiếp."""
        # Phần tử trong heap: (tổng_chi_phí, nút_hiện_tại, cổng_đầu_tiên_từ_self)
        pq = [(0, self.addr, None)]
        visited = set()
        new_table = {}

        while pq:
            dist, u, out_port = heapq.heappop(pq)
            if u in visited:
                continue
            visited.add(u)

            if u != self.addr:
                new_table[u] = out_port

            if u == self.addr:
                for port, (v, cost) in self.neighbors.items():
                    if v not in visited:
                        heapq.heappush(pq, (dist + cost, v, port))
            elif u in self.lsdb:
                _, links = self.lsdb[u]
                for v, cost in links.items():
                    if v not in visited:
                        # Đảm bảo tính đối xứng giữa 2 router (vẫn giữ cạnh tới client)
                        if v not in self.lsdb or u in self.lsdb[v][1]:
                            heapq.heappush(pq, (dist + cost, v, out_port))

        self.forwarding_table = new_table

    def handle_packet(self, port, packet):
        """Process incoming packet."""
        if packet.kind != Packet.ROUTING:
            # Gói dữ liệu / traceroute
            out_port = self.forwarding_table.get(packet.dst_addr)
            if out_port is not None:
                self.send(out_port, packet)
        else:
            data = json.loads(packet.content)
            origin = data["origin"]
            seq = data["seq"]
            links = data["links"]

            if origin == self.addr:
                return

            # Chỉ cập nhật và flood nếu là LSP mới hơn
            if origin not in self.lsdb or seq > self.lsdb[origin][0]:
                self.lsdb[origin] = (seq, links)
                self._recompute_routes()
                self._flood(origin, packet.content, exclude_port=port)

    def handle_new_link(self, port, endpoint, cost):
        """Handle new link."""
        self.neighbors[port] = (endpoint, cost)
        self._update_own_ls()
        self._recompute_routes()

        # Phát tán LSP mới của chính mình ra toàn mạng
        seq, links = self.lsdb[self.addr]
        self._flood(self.addr, self._make_lsp_content(self.addr, seq, links))

        # Đồng bộ các LSP hiện có trong LSDB cho hàng xóm mới kết nối
        for origin, (o_seq, o_links) in self.lsdb.items():
            if origin != self.addr:
                content = self._make_lsp_content(origin, o_seq, o_links)
                self.send(port, Packet(Packet.ROUTING, origin, endpoint, content))

    def handle_remove_link(self, port):
        """Handle removed link."""
        if port in self.neighbors:
            del self.neighbors[port]
            self._update_own_ls()
            self._recompute_routes()

            seq, links = self.lsdb[self.addr]
            self._flood(self.addr, self._make_lsp_content(self.addr, seq, links))

    def handle_time(self, time_ms):
        """Handle current time."""
        if time_ms - self.last_time >= self.heartbeat_time:
            self.last_time = time_ms
            self._update_own_ls()
            seq, links = self.lsdb[self.addr]
            self._flood(self.addr, self._make_lsp_content(self.addr, seq, links))

    def __repr__(self):
        """Representation for debugging in the network visualizer."""
        lines = [f"LSrouter(addr={self.addr}, seq={self.seq_num})"]
        for dst, port in sorted(self.forwarding_table.items()):
            lines.append(f"  {dst} -> port {port}")
        return "\n".join(lines)