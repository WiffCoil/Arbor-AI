import json
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

from spedicus.agent.chats import Chats
from spedicus.agent.loop import Agent
from tests.test_agent import FakeModel, ServerTests, call


class ChatsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "chats.db"
        self.chats = Chats(self.path)

    def save(self, text, folder="", chat=None):
        said = [{"role": "user", "text": text}]
        return self.chats.save(chat, folder, [{"role": "user", "content": text}], said)

    def test_save_load_and_order(self):
        first, second = self.save("Oak\n trees  " + "x" * 80), self.save("Elm", "Garden")
        self.assertEqual(self.save("Oak again", chat=first), first)
        listed = Chats(self.path).list()  # As after a restart.
        self.assertEqual([c["id"] for c in listed], [first, second])
        self.assertTrue(listed[0]["title"].startswith("Oak trees xxx"))
        self.assertLessEqual(len(listed[0]["title"]), 60)
        folder, messages, shown = self.chats.load(second)
        self.assertEqual((folder, messages[0]["content"], shown[0]["text"]), ("Garden", "Elm", "Elm"))

    def test_search(self):
        oak, sale = self.save("Caf\u00e9 by the oak"), self.save("50% off_sale")
        self.assertEqual([c["id"] for c in self.chats.list("OAK caf\u00e9")], [oak])
        self.assertEqual([c["id"] for c in self.chats.list("50% off_")], [sale])
        self.assertEqual(self.chats.list("5_%"), [])
        self.assertEqual(self.chats.list("'; DROP TABLE chats; --"), [])

    def test_edit_and_delete(self):
        chat = self.save("Oak")
        self.chats.edit(chat, " Big  oak ", " Garden ")
        self.assertEqual([(c["title"], c["folder"]) for c in self.chats.list()], [("Big oak", "Garden")])
        with self.assertRaises(ValueError):
            self.chats.edit(chat, "  ", "")
        self.chats.delete(chat)
        for action in (lambda: self.chats.load(chat), lambda: self.chats.delete(chat),
                       lambda: self.chats.edit(chat, "a", "")):
            self.assertRaises(KeyError, action)


class ChatServerTests(ServerTests):
    """Also runs every ServerTests check with saving turned on."""
    def setUp(self):
        super().setUp()
        self.agent.chats = Chats(self.root / "chats.db")

    def post(self, path, **body):
        status, text = self.request("POST", path, json.dumps(body))
        return status, json.loads(text.splitlines()[0]) if text else None

    def test_whole_life_of_a_chat(self):
        self.post("/api/new", folder="Garden")
        self.agent.llm = FakeModel([call("list_files")], [{"content": "Empty."}])
        self.post("/api/chat", message="what is here?")
        state = json.loads(self.request("GET", "/api/state")[1])
        first = state["chat"]
        self.assertEqual([(c["id"], c["folder"]) for c in state["chats"]], [(first, "Garden")])
        self.post("/api/new")
        self.post("/api/chat", message="second")
        self.assertEqual([m["role"] for m in self.agent.messages], ["user", "assistant"])
        status, state = self.post("/api/open", chat=first)
        self.assertEqual([m["role"] for m in state["messages"]], ["user", "tool", "assistant"])
        self.assertEqual([m["role"] for m in self.agent.messages], ["user", "assistant", "tool", "assistant"])
        self.post("/api/chat", message="carry on")
        self.assertEqual(len(self.agent.chats.list()), 2)
        self.assertEqual(self.post("/api/edit", chat=first, title="Tidy", folder="Work")[0], 200)
        self.assertEqual(self.agent.folder, "Work")
        self.assertEqual(json.loads(self.request("GET", "/api/search?q=what%20here")[1])[0]["title"], "Tidy")
        self.assertEqual(self.post("/api/delete", chat=first)[1]["messages"], [])
        self.assertEqual(self.post("/api/open", chat=first)[0], 404)
        self.assertEqual(self.post("/api/edit", chat=first, title=5)[0], 400)

    def test_question_is_saved_even_if_the_model_fails(self):
        from spedicus.agent.llm import ModelError
        self.agent.llm = FakeModel(ModelError("gone"))
        self.post("/api/chat", message="hello?")
        self.assertEqual(self.agent.chats.list()[0]["title"], "hello?")


class PrivateTests(ServerTests):
    def setUp(self):
        super().setUp()
        self.agent.chats = Chats(self.root / "chats.db")
        self.home, self.work = self.root / "home", self.box.folder
        self.box.remember("Likes tea")

    post = ChatServerTests.post

    def everything_saved(self):
        self.agent.chats.list()
        return b"".join(p.read_bytes() for p in self.root.rglob("*") if p.is_file())

    def test_private_chat_leaves_nothing_behind(self):
        kept = self.work / "mine.txt"
        kept.write_text("mine")
        self.agent.llm = FakeModel([call("write_file", path="a.txt", content="zebra-secret")],
                                   [call("run_command", command="echo zebra-secret")],
                                   [call("remember", fact="zebra-secret")], [{"content": "zebra-secret"}])
        self.assertTrue(self.post("/api/new", private=True)[1]["private"])
        folder = self.box.folder
        self.assertEqual(folder.parent, self.home / "private")
        self.post("/api/chat", message="my zebra-secret", private=True)
        self.assertEqual((folder / "a.txt").read_text(), "zebra-secret")
        self.assertNotIn("Likes tea", self.agent.llm.seen[0][0]["content"])
        self.assertIn("private chat", self.agent.llm.seen[0][0]["content"])
        self.assertIn("no tool called remember", self.agent.llm.seen[3][-1]["content"])
        self.assertEqual(self.post("/api/feedback", good=True)[0], 400)
        self.assertEqual(self.agent.chats.list(), [])
        self.assertEqual(self.post("/api/close")[0], 200)
        self.assertFalse(folder.exists())
        self.assertNotIn(b"zebra", self.everything_saved())
        self.assertEqual((self.agent.messages, self.agent.shown, self.box.folder), ([], [], self.work))
        self.assertEqual(kept.read_text(), "mine")
        self.assertIn("remember", [s["function"]["name"] for s in self.box.specs])

    def test_a_private_message_is_never_saved_by_mistake(self):
        self.post("/api/new", private=True)
        self.post("/api/close")
        self.assertEqual(self.post("/api/chat", message="secret", private=True)[0], 409)
        for _ in range(50):  # The answer can arrive just before the server is free again.
            if self.post("/api/new", private=True)[0] == 200:
                break
            time.sleep(0.02)
        self.assertTrue(self.box.private)
        self.assertEqual(self.post("/api/chat", message="not private")[0], 409)
        self.assertEqual(self.agent.messages, [])

    def test_closing_leaves_ordinary_chats_alone(self):
        self.post("/api/chat", message="hi")
        self.post("/api/close")
        self.assertEqual(len(self.agent.messages), 2)
        saved = self.agent.chat
        self.post("/api/new", private=True)
        folder = self.box.folder
        self.post("/api/open", chat=saved)  # Leaving for another chat also ends it.
        self.assertFalse(folder.exists() or self.box.private)

    def test_closing_while_it_works_stops_it(self):
        self.post("/api/new", private=True)
        folder = self.box.folder
        self.agent.llm = FakeModel([call("run_command", command=f'"{sys.executable}" -c "import time; time.sleep(30)"'
                                         if os.name != "nt" else "Start-Sleep 30")])
        thread = threading.Thread(target=self.post, args=("/api/chat",), kwargs={"message": "go", "private": True})
        start = time.monotonic()
        thread.start()
        time.sleep(1)
        self.post("/api/close")
        thread.join(10)
        self.assertLess(time.monotonic() - start, 15)
        self.assertFalse(self.box.private)
        self.assertFalse(folder.exists())

    def test_deleting_a_chat_removes_its_traces(self):
        ids = []
        for word in ("zebra", "horse"):
            self.agent.llm = FakeModel([call("list_files", path=f"{word}-folder")], [{"content": word}])
            self.post("/api/new")
            self.post("/api/chat", message=f"about {word}")
            self.post("/api/feedback", good=True)
            ids.append(self.agent.chat)
        self.post("/api/delete", chat=ids[0])
        left = self.everything_saved()
        self.assertNotIn(b"zebra", left)
        self.assertIn(b"horse", (self.home / "actions.jsonl").read_bytes())
        self.assertIn(b"horse", (self.home / "feedback.jsonl").read_bytes())
        self.assertEqual(self.agent.chat, ids[1])
        self.assertEqual(self.post("/api/delete-all")[1]["chats"], [])
        self.assertNotIn(b"horse", self.everything_saved())
        self.assertEqual(self.box.facts(), ["Likes tea"])


del ServerTests  # Otherwise it would run here a second time.

if __name__ == "__main__":
    unittest.main()
