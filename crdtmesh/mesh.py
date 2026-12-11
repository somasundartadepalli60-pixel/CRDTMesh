"""Mesh networking: HTTP binary anti-entropy gossip, optional UDP LAN discovery, local web UI."""
import json
import os
import socket
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from . import codec

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
DISCOVERY_PORT = 47474
MIME = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}


class Mesh:
    def __init__(self, node, url, interval=1.5):
        self.node, self.url, self.interval = node, url, interval
        self.peers = set(filter(None, (node.store.meta_get("peers") or "").split(",")))
        self.last_sync = {}
        self.stop = threading.Event()

    def add_peer(self, url):
        url = url.rstrip("/")
        if url and url != self.url:
            self.peers.add(url)
            self.node.store.meta_set("peers", ",".join(sorted(self.peers)))

    def _post(self, peer, vv, ops):
        body = codec.pack_frame(codec.MSG_SYNC, {"vv": vv, "ops": ops, "from": self.url})
        req = urllib.request.Request(peer + "/sync", data=body, method="POST")
        with urllib.request.urlopen(req, timeout=4) as r:
            return codec.unpack_frame(r.read())[1]

    def sync_with(self, peer):
        resp = self._post(peer, dict(self.node.vv), [])
        self.node.receive(resp["ops"])
        push = self.node.ops_since(resp["vv"])
        if push:
            self._post(peer, dict(self.node.vv), push)
        self.last_sync[peer] = time.time()

    def _gossip(self):
        while not self.stop.wait(self.interval):
            for p in list(self.peers):
                try:
                    self.sync_with(p)
                except Exception:
                    pass

    def _beacon(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        while not self.stop.wait(3):
            try:
                s.sendto(codec.pack_frame(codec.MSG_BEACON, {"url": self.url}),
                         ("255.255.255.255", DISCOVERY_PORT))
            except OSError:
                pass

    def _listen(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("", DISCOVERY_PORT))
        except OSError:
            return
        s.settimeout(1)
        while not self.stop.is_set():
            try:
                data, _ = s.recvfrom(4096)
                t, o = codec.unpack_frame(data)
                if t == codec.MSG_BEACON:
                    self.add_peer(o["url"])
            except (socket.timeout, codec.CodecError, KeyError):
                pass

    def start(self, discover=False):
        threading.Thread(target=self._gossip, daemon=True).start()
        if discover:
            threading.Thread(target=self._beacon, daemon=True).start()
            threading.Thread(target=self._listen, daemon=True).start()


def make_handler(mesh):
    node = mesh.node

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def _send(self, code, body, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj).encode())

        def _body(self):
            return self.rfile.read(int(self.headers.get("Content-Length", 0)))

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            if u.path == "/api/state":
                doc = q.get("doc", ["main"])[0]
                return self._json({"doc": doc, "state": node.view(doc), "docs": node.doc_names()})
            if u.path == "/api/status":
                return self._json({"replica": node.id, "url": mesh.url, "vv": node.vv,
                                   "lamport": node.lamport, "peers": sorted(mesh.peers),
                                   "last_sync": mesh.last_sync})
            path = "/index.html" if u.path == "/" else u.path
            full = os.path.normpath(os.path.join(WEB, path.lstrip("/")))
            if full.startswith(WEB) and os.path.isfile(full):
                with open(full, "rb") as f:
                    return self._send(200, f.read(), MIME.get(os.path.splitext(full)[1], "text/plain"))
            self._json({"error": "not found"}, 404)

        def do_POST(self):
            u = urlparse(self.path)
            raw = self._body()
            if u.path == "/sync":
                try:
                    _, m = codec.unpack_frame(raw)
                except codec.CodecError as e:
                    return self._json({"error": str(e)}, 400)
                node.receive(m["ops"])
                if m.get("from"):
                    mesh.add_peer(m["from"])
                out = node.ops_since(m["vv"])
                return self._send(200, codec.pack_frame(codec.MSG_SYNC, {
                    "vv": dict(node.vv), "ops": out, "from": mesh.url}), "application/octet-stream")
            try:
                d = json.loads(raw or b"{}")
                doc = d.get("doc", "main")
                if u.path == "/api/text":
                    node.set_text(doc, d.get("field", "body"), d["value"])
                elif u.path == "/api/set":
                    node.set_field(doc, d["field"], d["value"])
                elif u.path == "/api/inc":
                    node.inc(doc, d["field"], d.get("n", 1))
                elif u.path == "/api/sadd":
                    node.set_add(doc, d["field"], d["value"])
                elif u.path == "/api/srem":
                    node.set_remove(doc, d["field"], d["value"])
                elif u.path == "/api/peers":
                    mesh.add_peer(d["url"])
                else:
                    return self._json({"error": "not found"}, 404)
                return self._json({"ok": True})
            except (KeyError, ValueError) as e:
                return self._json({"error": str(e)}, 400)

    return H


def serve(node, host, port, discover=False, peers=()):
    mesh = Mesh(node, "http://%s:%d" % (host if host != "0.0.0.0" else "127.0.0.1", port))
    for p in peers:
        mesh.add_peer(p)
    mesh.start(discover)
    srv = ThreadingHTTPServer((host, port), make_handler(mesh))
    return srv, mesh
