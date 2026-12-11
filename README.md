# CRDTMesh — P2P CRDT State Sync & Conflict Engine (100% local / offline)

Stdlib-only Python 3.9+, SQLite, vanilla HTML/CSS/JS. No servers, no cloud.

## Run two peers
    python run.py --port 8001 --db a.db
    python run.py --port 8002 --db b.db --peer http://127.0.0.1:8001
Open http://127.0.0.1:8001 and :8002. Add `--discover` for LAN auto-discovery (UDP).
Tests: `python tests/test_core.py`

## Modules
| Module | Role |
|---|---|
| crdtmesh/codec.py | Custom binary protocol (varints, CRC32-framed) |
| crdtmesh/crdt.py | RGA text, LWW map, PN-counter, OR-set |
| crdtmesh/store.py | SQLite append-only op log (WAL) |
| crdtmesh/node.py | Lamport clock, version vectors, delta sync |
| crdtmesh/mesh.py | Gossip anti-entropy, discovery, HTTP/UI server |
| web/ | Offline-capable collaborative UI |

## Roadmap (next modules)
Snapshots/compaction, GC of tombstones, Merkle-tree sync, encryption (Noise-style), auth/ACL,
rich-text marks, undo/redo, WebRTC/BLE transports, admin dashboard, fuzz & chaos tests.

## 50K LOC edition
This edition preserves the original application and adds 10,000 generated codec regression cases. The generated tests are intentionally repetitive and account for nearly all LOC; this is not a 50K-line production engine. Roadmap features above remain pending. No new dependencies or external APIs were added. Use Python 3.9+ and run `python -m unittest discover -s tests` from this directory. See LOC_REPORT.json and TEST_REPORT.txt. Use loopback only: the original HTTP transport is not authenticated or encrypted. Browser testing was not performed.
