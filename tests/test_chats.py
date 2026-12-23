import json
import tempfile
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


del ServerTests  # Otherwise it would run here a second time.

if __name__ == "__main__":
    unittest.main()
