"""Saved conversations, in one file on this computer."""
import json
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path


class Chats:
    def __init__(self, path):
        self.path = Path(path)
        with closing(self._open()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, title TEXT, "
                       "folder TEXT, updated REAL, messages TEXT, shown TEXT)")

    def _open(self):
        db = sqlite3.connect(self.path, timeout=60)  # A save file of many chats takes a while.
        db.execute("PRAGMA secure_delete = ON")  # Overwrite what is deleted.
        return db

    def list(self, search=""):
        """Every chat, or those containing the search words, newest first."""
        query, values = "SELECT id, title, folder, updated FROM chats", []
        words = search.split()
        if words:
            query += " WHERE " + " AND ".join(["(title || ' ' || shown) LIKE ? ESCAPE '\\'"] * len(words))
            for word in words:
                for special in "\\%_":
                    word = word.replace(special, "\\" + special)
                values.append(f"%{word}%")
        with closing(self._open()) as db:
            rows = db.execute(query + " ORDER BY updated DESC", values).fetchall()
        return [dict(zip(("id", "title", "folder", "updated"), row)) for row in rows]

    def load(self, chat):
        with closing(self._open()) as db:
            row = db.execute("SELECT folder, messages, shown FROM chats WHERE id = ?", (chat,)).fetchone()
        if not row:
            raise KeyError(chat)
        return row[0], json.loads(row[1]), json.loads(row[2])

    def made(self, most=300):
        """Every file that was made in a saved chat and is still there, newest chat first."""
        found = {}
        with closing(self._open()) as db:
            for chat, title, updated, shown in db.execute(
                    "SELECT id, title, updated, shown FROM chats WHERE shown LIKE '%\"role\": \"file\"%' ORDER BY updated DESC"):
                for path in [m["path"] for m in json.loads(shown) if m["role"] == "file"][::-1]:
                    if path not in found and len(found) < most and Path(path).is_file():
                        found[path] = {"path": path, "chat": chat, "title": title, "updated": updated}
        return list(found.values())

    def save(self, chat, folder, messages, shown):
        """Save a conversation and return its id. A new one is named after its first message."""
        messages, asked = json.dumps(messages, ensure_ascii=False), shown[0]["text"]
        shown = json.dumps(shown, ensure_ascii=False)
        with closing(self._open()) as db, db:
            if chat and db.execute("UPDATE chats SET messages = ?, shown = ?, updated = ? WHERE id = ?",
                                   (messages, shown, time.time(), chat)).rowcount:
                return chat
            chat, title = secrets.token_hex(8), " ".join(asked.split())
            title = title if len(title) <= 60 else title[:59].rstrip() + "…"
            db.execute("INSERT INTO chats (id, title, folder, updated, messages, shown) VALUES (?, ?, ?, ?, ?, ?)",
                       (chat, title, folder, time.time(), messages, shown))
        return chat

    def edit(self, chat, title, folder):
        title, folder = " ".join(title.split())[:100], " ".join(folder.split())[:60]
        if not title:
            raise ValueError("A chat needs a name.")
        with closing(self._open()) as db, db:
            if not db.execute("UPDATE chats SET title = ?, folder = ? WHERE id = ?",
                              (title, folder, chat)).rowcount:
                raise KeyError(chat)

    def delete(self, chat=None):
        """Delete one chat, or all of them."""
        with closing(self._open()) as db, db:
            if chat is None:
                db.execute("DELETE FROM chats")
                return
            if not db.execute("DELETE FROM chats WHERE id = ?", (chat,)).rowcount:
                raise KeyError(chat)
