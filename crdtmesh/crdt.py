"""CRDT library: LWW map, PN counters, OR-set, RGA text. All ops are commutative & idempotent
given node-level dedupe by (replica, seq)."""


class RGAText:
    """Replicated Growable Array for collaborative text."""

    def __init__(self):
        self.nodes = []      # [id(tuple), char, deleted]
        self.pending = []    # ops waiting on causal dependencies

    def _find(self, nid):
        for i, n in enumerate(self.nodes):
            if n[0] == nid:
                return i
        return -1

    def _try(self, kind, a, b):
        if kind == "ti":     # a=id, b=(after, char)
            after, ch = b
            if self._find(a) >= 0:
                return True
            i = 0
            if after is not None:
                j = self._find(after)
                if j < 0:
                    return False
                i = j + 1
            while i < len(self.nodes) and self.nodes[i][0] > a:
                i += 1
            self.nodes.insert(i, [a, ch, False])
            return True
        j = self._find(a)    # "td"
        if j < 0:
            return False
        self.nodes[j][2] = True
        return True

    def apply(self, kind, a, b):
        if not self._try(kind, a, b):
            self.pending.append((kind, a, b))
            return
        progress = True
        while progress and self.pending:
            progress = False
            for item in list(self.pending):
                if self._try(*item):
                    self.pending.remove(item)
                    progress = True

    def text(self):
        return "".join(n[1] for n in self.nodes if not n[2])

    def visible_ids(self):
        return [n[0] for n in self.nodes if not n[2]]


class Doc:
    def __init__(self):
        self.fields = {}      # key -> (lamport, replica, value)
        self.counters = {}    # key -> int
        self.sets = {}        # key -> {tag: value}
        self.tomb = set()     # removed OR-set tags
        self.texts = {}       # field -> RGAText

    def apply(self, op):
        k, p, tag = op["k"], op["p"], (op["l"], op["r"])
        if k == "set":
            cur = self.fields.get(p["f"])
            if cur is None or (cur[0], cur[1]) < tag:
                self.fields[p["f"]] = (op["l"], op["r"], p["v"])
        elif k == "inc":
            self.counters[p["f"]] = self.counters.get(p["f"], 0) + p["n"]
        elif k == "sadd":
            t = "%d:%s" % tag
            if t not in self.tomb:
                self.sets.setdefault(p["f"], {})[t] = p["v"]
        elif k == "srem":
            s = self.sets.setdefault(p["f"], {})
            for t in p["t"]:
                self.tomb.add(t)
                s.pop(t, None)
        elif k in ("ti", "td"):
            r = self.texts.setdefault(p["f"], RGAText())
            if k == "ti":
                after = tuple(p["a"]) if p["a"] is not None else None
                r.apply("ti", tag, (after, p["c"]))
            else:
                r.apply("td", tuple(p["t"]), None)

    def view(self):
        return {
            "fields": {k: v[2] for k, v in self.fields.items()},
            "counters": dict(self.counters),
            "sets": {k: [{"tag": t, "value": v} for t, v in sorted(s.items())]
                     for k, s in self.sets.items()},
            "texts": {k: r.text() for k, r in self.texts.items()},
        }
