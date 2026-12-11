"""Replica node: causal-per-replica op log, Lamport clock, version vectors, delta sync."""
import threading
import uuid
from .crdt import Doc
from .store import Store


class Node:
    def __init__(self, db_path=":memory:", replica=None):
        self.store = Store(db_path)
        self.id = replica or self.store.meta_get("replica")
        if not self.id:
            self.id = uuid.uuid4().hex[:12]
        self.store.meta_set("replica", self.id)
        self.lock = threading.RLock()
        self.docs, self.vv, self.lamport = {}, {}, 0
        for op in self.store.all_ops():
            self._integrate(op, persist=False)

    def _integrate(self, op, persist=True):
        r, s = op["r"], op["s"]
        if s != self.vv.get(r, 0) + 1:
            return False
        self.docs.setdefault(op["d"], Doc()).apply(op)
        self.vv[r] = s
        self.lamport = max(self.lamport, op["l"])
        if persist:
            self.store.append(op)
        return True

    def local(self, doc, kind, payload):
        with self.lock:
            self.lamport += 1
            op = {"r": self.id, "s": self.vv.get(self.id, 0) + 1, "l": self.lamport,
                  "d": doc, "k": kind, "p": payload}
            self._integrate(op)
            return op

    # --- high-level editing API -------------------------------------------------
    def set_field(self, doc, f, v): return self.local(doc, "set", {"f": f, "v": v})
    def inc(self, doc, f, n=1): return self.local(doc, "inc", {"f": f, "n": int(n)})
    def set_add(self, doc, f, v): return self.local(doc, "sadd", {"f": f, "v": v})

    def set_remove(self, doc, f, value):
        with self.lock:
            s = self.docs.get(doc, Doc()).sets.get(f, {})
            tags = [t for t, v in s.items() if v == value]
            return self.local(doc, "srem", {"f": f, "t": tags}) if tags else None

    def set_text(self, doc, f, new):
        """Diff `new` against current text and emit minimal RGA ops."""
        with self.lock:
            d = self.docs.setdefault(doc, Doc())
            rga = d.texts.get(f)
            old = rga.text() if rga else ""
            if old == new:
                return 0
            pre = 0
            while pre < min(len(old), len(new)) and old[pre] == new[pre]:
                pre += 1
            suf = 0
            while (suf < min(len(old), len(new)) - pre
                   and old[-1 - suf] == new[-1 - suf]):
                suf += 1
            ids = rga.visible_ids() if rga else []
            n = 0
            for tid in ids[pre:len(old) - suf]:
                self.local(doc, "td", {"f": f, "t": list(tid)}); n += 1
            after = list(ids[pre - 1]) if pre > 0 else None
            for ch in new[pre:len(new) - suf]:
                op = self.local(doc, "ti", {"f": f, "a": after, "c": ch})
                after = [op["l"], op["r"]]; n += 1
            return n

    # --- sync -------------------------------------------------------------------
    def ops_since(self, vv, limit=2000):
        out = []
        with self.lock:
            mine = dict(self.vv)
        for r, mx in mine.items():
            if mx > vv.get(r, 0):
                out += self.store.range(r, vv.get(r, 0), limit)
        return out

    def receive(self, ops):
        n = 0
        with self.lock:
            for op in sorted(ops, key=lambda o: (o["r"], o["s"])):
                n += self._integrate(op)
        return n

    def view(self, doc):
        with self.lock:
            return self.docs.setdefault(doc, Doc()).view()

    def doc_names(self):
        with self.lock:
            return sorted(self.docs)
