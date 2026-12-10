"""Long-term memory: facts about you + conversation history, stored in a local SQLite file."""
import sqlite3
import threading
from datetime import datetime


class Memory:
    def __init__(self, path: str):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.lock:
            self.db.executescript(
                """
                CREATE TABLE IF NOT EXISTS facts (
                    id INTEGER PRIMARY KEY, fact TEXT NOT NULL, created TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY, role TEXT NOT NULL,
                    content TEXT NOT NULL, created TEXT NOT NULL);
                """
            )
            self.db.commit()

    # --- facts ---
    def add_fact(self, fact: str) -> None:
        with self.lock:
            self.db.execute("INSERT INTO facts (fact, created) VALUES (?, ?)",
                            (fact.strip(), datetime.now().isoformat(timespec="seconds")))
            self.db.commit()

    def forget(self, keyword: str) -> int:
        with self.lock:
            cur = self.db.execute("DELETE FROM facts WHERE fact LIKE ?", (f"%{keyword}%",))
            self.db.commit()
            return cur.rowcount

    def facts(self) -> list[str]:
        with self.lock:
            return [r[0] for r in self.db.execute("SELECT fact FROM facts ORDER BY id")]

    # --- conversation ---
    def log(self, role: str, content: str) -> None:
        with self.lock:
            self.db.execute("INSERT INTO messages (role, content, created) VALUES (?, ?, ?)",
                            (role, content, datetime.now().isoformat(timespec="seconds")))
            self.db.commit()

    def recent(self, n: int) -> list[dict]:
        with self.lock:
            rows = self.db.execute(
                "SELECT role, content FROM messages ORDER BY id DESC LIMIT ?", (n,)).fetchall()
        return [{"role": r, "content": c} for r, c in reversed(rows)]
