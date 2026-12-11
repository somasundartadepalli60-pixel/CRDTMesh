import os, random, sys, unittest, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from crdtmesh import codec
from crdtmesh.node import Node


def sync(a, b):
    for _ in range(2):
        b.receive(a.ops_since(b.vv)); a.receive(b.ops_since(a.vv))


class T(unittest.TestCase):
    def test_codec_roundtrip(self):
        for v in [None, True, False, 0, -1, 2**70, -2**70, 3.5, "héllo", b"\x00\xff",
                  [1, [2, {"a": None}]], {"x": {"y": [1, 2]}}]:
            self.assertEqual(codec.loads(codec.dumps(v)), v)

    def test_frame_corruption(self):
        f = bytearray(codec.pack_frame(1, {"a": 1})); f[-1] ^= 1
        with self.assertRaises(codec.CodecError): codec.unpack_frame(bytes(f))

    def test_concurrent_text_converges(self):
        a, b = Node(), Node()
        a.set_text("d", "t", "hello world"); sync(a, b)
        a.set_text("d", "t", "hello brave world"); b.set_text("d", "t", "HELLO world!")
        sync(a, b)
        self.assertEqual(a.view("d")["texts"]["t"], b.view("d")["texts"]["t"])

    def test_random_three_way_convergence(self):
        random.seed(7)
        ns = [Node() for _ in range(3)]
        for _ in range(60):
            n = random.choice(ns); cur = n.view("d")["texts"].get("t", "")
            i = random.randint(0, len(cur)); j = min(len(cur), i + random.randint(0, 2))
            n.set_text("d", "t", cur[:i] + random.choice("abcxyz") * random.randint(0, 3) + cur[j:])
            n.inc("d", "c", random.randint(-2, 3)); n.set_add("d", "s", random.randint(0, 5))
            if random.random() < .3:
                x, y = random.sample(ns, 2); sync(x, y)
        for x in ns:
            for y in ns: sync(x, y)
        views = [n.view("d") for n in ns]
        self.assertTrue(all(v == views[0] for v in views))

    def test_orset_add_wins_over_concurrent_remove(self):
        a, b = Node(), Node()
        a.set_add("d", "s", "x"); sync(a, b)
        b.set_remove("d", "s", "x"); a.set_add("d", "s", "x"); sync(a, b)
        self.assertEqual([t["value"] for t in a.view("d")["sets"]["s"]], ["x"])
        self.assertEqual(a.view("d"), b.view("d"))

    def test_lww_and_idempotence(self):
        a, b = Node(), Node()
        a.set_field("d", "k", 1); b.set_field("d", "k", 2); sync(a, b); sync(a, b)
        self.assertEqual(a.view("d"), b.view("d"))
        ops = a.ops_since({}); self.assertEqual(b.receive(ops), 0)

    def test_persistence(self):
        p = os.path.join(tempfile.mkdtemp(), "n.db")
        n = Node(p); n.set_text("d", "t", "persist"); n.inc("d", "c", 5); rid = n.id
        m = Node(p)
        self.assertEqual((m.id, m.view("d")["texts"]["t"], m.view("d")["counters"]["c"]), (rid, "persist", 5))


if __name__ == "__main__":
    unittest.main()
