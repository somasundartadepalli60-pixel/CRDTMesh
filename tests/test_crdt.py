"""Behavioral tests for crdtmesh.crdt: LWW fields, counters, OR-set, RGA text."""
import random
import unittest

from crdtmesh.crdt import Doc, RGAText


def op(kind, payload, lamport, replica):
    return {"k": kind, "p": payload, "l": lamport, "r": replica}


class LWWFieldTests(unittest.TestCase):
    def test_higher_lamport_wins(self):
        d = Doc()
        d.apply(op("set", {"f": "t", "v": "old"}, 1, "a"))
        d.apply(op("set", {"f": "t", "v": "new"}, 2, "a"))
        self.assertEqual(d.view()["fields"]["t"], "new")

    def test_late_arrival_of_older_write_is_ignored(self):
        d = Doc()
        d.apply(op("set", {"f": "t", "v": "new"}, 2, "a"))
        d.apply(op("set", {"f": "t", "v": "old"}, 1, "a"))
        self.assertEqual(d.view()["fields"]["t"], "new")

    def test_replica_id_breaks_lamport_ties(self):
        a, b = Doc(), Doc()
        x = op("set", {"f": "t", "v": "from-a"}, 1, "a")
        y = op("set", {"f": "t", "v": "from-b"}, 1, "b")
        a.apply(x); a.apply(y)
        b.apply(y); b.apply(x)
        self.assertEqual(a.view(), b.view())
        self.assertEqual(a.view()["fields"]["t"], "from-b")


class CounterTests(unittest.TestCase):
    def test_increments_accumulate(self):
        d = Doc()
        d.apply(op("inc", {"f": "n", "n": 2}, 1, "a"))
        d.apply(op("inc", {"f": "n", "n": 3}, 2, "b"))
        self.assertEqual(d.view()["counters"]["n"], 5)

    def test_negative_increment_decrements(self):
        d = Doc()
        d.apply(op("inc", {"f": "n", "n": 5}, 1, "a"))
        d.apply(op("inc", {"f": "n", "n": -2}, 2, "a"))
        self.assertEqual(d.view()["counters"]["n"], 3)


class ORSetTests(unittest.TestCase):
    def test_add_then_remove(self):
        d = Doc()
        d.apply(op("sadd", {"f": "s", "v": "x"}, 1, "a"))
        d.apply(op("srem", {"f": "s", "t": ["1:a"]}, 2, "a"))
        self.assertEqual(d.view()["sets"]["s"], [])

    def test_remove_before_add_still_removes(self):
        d = Doc()
        d.apply(op("srem", {"f": "s", "t": ["1:a"]}, 2, "b"))
        d.apply(op("sadd", {"f": "s", "v": "x"}, 1, "a"))
        self.assertEqual(d.view()["sets"]["s"], [])

    def test_concurrent_add_survives_unrelated_remove(self):
        d = Doc()
        d.apply(op("sadd", {"f": "s", "v": "x"}, 1, "a"))
        d.apply(op("sadd", {"f": "s", "v": "x"}, 1, "b"))
        d.apply(op("srem", {"f": "s", "t": ["1:a"]}, 2, "a"))
        values = [e["value"] for e in d.view()["sets"]["s"]]
        self.assertEqual(values, ["x"])


class RGATextTests(unittest.TestCase):
    def test_sequential_inserts(self):
        t = RGAText()
        t.apply("ti", (1, "a"), (None, "a"))
        t.apply("ti", (2, "a"), ((1, "a"), "b"))
        self.assertEqual(t.text(), "ab")

    def test_duplicate_insert_is_idempotent(self):
        t = RGAText()
        t.apply("ti", (1, "a"), (None, "a"))
        t.apply("ti", (1, "a"), (None, "a"))
        self.assertEqual(t.text(), "a")

    def test_insert_buffered_until_dependency_arrives(self):
        t = RGAText()
        t.apply("ti", (2, "a"), ((1, "a"), "b"))
        self.assertEqual(t.text(), "")
        self.assertEqual(len(t.pending), 1)
        t.apply("ti", (1, "a"), (None, "a"))
        self.assertEqual(t.text(), "ab")
        self.assertEqual(t.pending, [])

    def test_delete_hides_character(self):
        t = RGAText()
        t.apply("ti", (1, "a"), (None, "a"))
        t.apply("td", (1, "a"), None)
        self.assertEqual(t.text(), "")
        self.assertEqual(t.visible_ids(), [])

    def test_delete_before_insert_applies_after_insert(self):
        t = RGAText()
        t.apply("td", (1, "a"), None)
        t.apply("ti", (1, "a"), (None, "a"))
        self.assertEqual(t.text(), "")

    def test_concurrent_inserts_converge(self):
        x = ((1, "a"), (None, "x"))
        y = ((1, "b"), (None, "y"))
        t1, t2 = RGAText(), RGAText()
        t1.apply("ti", *x); t1.apply("ti", *y)
        t2.apply("ti", *y); t2.apply("ti", *x)
        self.assertEqual(t1.text(), t2.text())


class ConvergenceTests(unittest.TestCase):
    OPS = [
        op("set", {"f": "title", "v": "A"}, 1, "a"),
        op("set", {"f": "title", "v": "B"}, 1, "b"),
        op("inc", {"f": "n", "n": 2}, 2, "a"),
        op("inc", {"f": "n", "n": 3}, 3, "b"),
        op("sadd", {"f": "tags", "v": "x"}, 4, "a"),
        op("srem", {"f": "tags", "t": ["4:a"]}, 5, "b"),
        op("ti", {"f": "doc", "a": None, "c": "h"}, 6, "a"),
        op("ti", {"f": "doc", "a": [6, "a"], "c": "i"}, 7, "a"),
        op("td", {"f": "doc", "t": [7, "a"]}, 8, "b"),
    ]

    def test_any_delivery_order_gives_same_view(self):
        rng = random.Random(0)
        expected = {
            "fields": {"title": "B"},
            "counters": {"n": 5},
            "sets": {"tags": []},
            "texts": {"doc": "h"},
        }
        for _ in range(200):
            ops = list(self.OPS)
            rng.shuffle(ops)
            d = Doc()
            for o in ops:
                d.apply(o)
            self.assertEqual(d.view(), expected)


if __name__ == "__main__":
    unittest.main()
