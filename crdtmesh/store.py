"""Local storage engine: append-only operation log in SQLite (serverless, offline)."""
import sqlite3
import threading
from . import codec


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.executescript("""
            CREATE TABLE IF NOT EXISTS ops(
                replica TEXT NOT NULL, seq INTEGER NOT NULL, doc TEXT NOT NULL,
                body BLOB NOT NULL, PRIMARY KEY(replica, seq));
            CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
            """)
            self.db.commit()

    def meta_get(self, k, default=None):
        with self.lock:
            r = self.db.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r[0] if r else default

    def meta_set(self, k, v):
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", (k, v))
            self.db.commit()

    def append(self, op):
        with self.lock:
            self.db.execute("INSERT OR IGNORE INTO ops VALUES(?,?,?,?)",
                            (op["r"], op["s"], op["d"], codec.dumps(op)))
            self.db.commit()

    def all_ops(self):
        with self.lock:
            rows = self.db.execute("SELECT body FROM ops ORDER BY replica, seq").fetchall()
        return [codec.loads(r[0]) for r in rows]

    def range(self, replica, after_seq, limit=2000):
        with self.lock:
            rows = self.db.execute(
                "SELECT body FROM ops WHERE replica=? AND seq>? ORDER BY seq LIMIT ?",
                (replica, after_seq, limit)).fetchall()
        return [codec.loads(r[0]) for r in rows]
