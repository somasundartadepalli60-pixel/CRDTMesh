#!/usr/bin/env python3
"""Usage: python run.py --port 8001 --db node1.db [--peer http://127.0.0.1:8002] [--discover]"""
import argparse
from crdtmesh.node import Node
from crdtmesh.mesh import serve

ap = argparse.ArgumentParser()
ap.add_argument("--host", default="127.0.0.1")
ap.add_argument("--port", type=int, default=8001)
ap.add_argument("--db", default="node.db")
ap.add_argument("--peer", action="append", default=[])
ap.add_argument("--discover", action="store_true", help="LAN UDP peer discovery")
a = ap.parse_args()
node = Node(a.db)
srv, mesh = serve(node, a.host, a.port, a.discover, a.peer)
print("replica %s  ->  http://%s:%d" % (node.id, a.host, a.port))
try:
    srv.serve_forever()
except KeyboardInterrupt:
    mesh.stop.set()
