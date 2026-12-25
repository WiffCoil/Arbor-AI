import http.client
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import Spedicus
from Spedicus import keep_old_data
from spedicus.agent.llm import ModelError
from spedicus.agent.loop import MAX_STEPS, Agent, fit
from spedicus.agent.server import make_server
from spedicus.agent.tools import Toolbox


def call(name, **args):
    return {"tool_calls": [{"function": {"name": name, "arguments": args}}]}


class FakeModel:
    """Plays back a script. Each entry is the list of pieces of one reply."""
    model, context, speed = "fake", 16384, None

    def __init__(self, *script):
        self.script, self.seen, self.thought = list(script), [], []

    def unload(self):
        pass

    def chat(self, messages, tools, think=False, limit=None, shape=None, steady=False):
        self.thought.append(think)
        self.steady = steady
        self.seen.append(json.loads(json.dumps(messages)))
        reply = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(reply, Exception):
            raise reply
        yield from reply

    def cancel(self):
        pass

    def can_see(self):
        return True

    def on_graphics_card(self):
        return None


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.box = Toolbox(self.root / "work", self.root / "home")

    def ok(self, name, **args):
        worked, text = self.box.run(name, args)
        self.assertTrue(worked, text)
        return text

    def bad(self, name, **args):
        worked, text = self.box.run(name, args)
        self.assertFalse(worked, text)
        return text


class ToolTests(Base):
    def test_files(self):
        self.ok("write_file", path="a/notes.txt", content="one\ntwo\n")
        self.assertIn("two", self.ok("read_file", path="a/notes.txt"))
        self.ok("edit_file", path="a/notes.txt", old="two", new="2")
        self.assertEqual((self.box.folder / "a/notes.txt").read_text(), "one\n2\n")
        self.assertIn("a/", self.ok("list_files"))

    def test_edit_needs_one_match_and_keeps_line_endings(self):
        target = self.box.folder / "w.txt"
        target.write_bytes(b"a\r\nb\r\na\r\n")
        self.assertIn("2 times", self.bad("edit_file", path="w.txt", old="a", new="c"))
        self.ok("edit_file", path="w.txt", old="a\nb", new="x\ny")
        self.assertEqual(target.read_bytes(), b"x\r\ny\r\na\r\n")

    def test_long_file_can_be_read_to_the_end(self):
        lines = [f"line {i}" for i in range(3000)]
        (self.box.folder / "big.txt").write_text("\n".join(lines))
        seen, start = [], 1
        while start:
            text = self.ok("read_file", path="big.txt", start_line=start)
            body, _, more = text.partition("\n[")
            seen += body.splitlines()
            start = int(more.split("start_line=")[1].rstrip("]")) if more else None
        self.assertEqual(seen, lines)

    def test_shell_renames_are_sent_to_move_files(self):
        (self.box.folder / "a.txt").write_text("a")
        for command in ("mv a.txt b.txt", "cd . && mv a.txt b.txt", 'for f in *; do mv "$f" x; done',
                        "Get-ChildItem | Rename-Item -NewName b.txt", "ls; Move-Item a.txt b.txt"):
            self.assertIn("move_files", self.bad("run_command", command=command))
        self.assertTrue((self.box.folder / "a.txt").exists())
        for command in ("echo remove mv", "echo git mv a b"):
            self.ok("run_command", command=command)

    def test_run_python(self):
        (self.box.folder / "a.txt").write_text("caf\u00e9", encoding="utf-8")
        self.assertEqual(self.ok("run_python", code="print(open('a.txt').read() + ' \u2713')"), "caf\u00e9 \u2713")
        self.assertIn("ZeroDivisionError", self.bad("run_python", code="1/0"))
        self.assertIn("Stopped after 1", self.bad("run_python", code="while True: pass", timeout=1))

    def test_move_files(self):
        for name in ("a.txt", "b c.txt", "d.txt"):
            self.ok("write_file", path=name, content=name)
        self.ok("move_files", moves=[{"from": "a.txt", "to": "new/deep/"},
                                     {"from": "b c.txt", "to": "new/e.txt"}])
        self.assertEqual((self.box.folder / "new/deep/a.txt").read_text(), "a.txt")
        text = self.bad("move_files", moves=[{"from": "d.txt", "to": "new/e.txt"},
                                             {"from": "gone.txt", "to": "x"},
                                             {"from": "d.txt", "to": "D2.txt"}])
        self.assertIn("Moved 1 of 3", text)
        self.assertEqual((self.box.folder / "new/e.txt").read_text(), "b c.txt")

    def test_commands(self):
        self.assertIn("hello", self.ok("run_command", command="echo hello"))
        self.assertIn("Exit code", self.bad("run_command", command="exit 3"))
        start = time.monotonic()
        self.assertIn("after 1 seconds", self.bad(
            "run_command", command=f'& "{sys.executable}" -c "import time; time.sleep(30)"'
            if sys.platform == "win32" else "sleep 30", timeout=1))
        self.assertLess(time.monotonic() - start, 10)

    @unittest.skipIf(sys.platform == "win32", "sh syntax")
    def test_background_program_does_not_hang(self):
        start = time.monotonic()
        self.ok("run_command", command="sleep 5 & echo started")
        self.assertLess(time.monotonic() - start, 3)

    def test_mistakes_are_reported_not_raised(self):
        self.bad("no_such_tool")
        self.bad("read_file")
        self.bad("read_file", path="missing.txt")
        self.bad("read_file", path="x", colour="red")

    def test_memory_and_math(self):
        self.ok("remember", fact="Likes trees")
        self.assertEqual(Toolbox(self.root / "work", self.root / "home").facts(), ["Likes trees"])
        self.ok("forget", fact="Likes trees")
        self.assertEqual(self.box.facts(), [])
        self.assertEqual(self.ok("math", question="17 * 23"), "391")

    def test_guardrail_point_covers_every_action_and_log(self):
        self.box.approve = lambda name, args: "not today"
        self.assertIn("not today", self.bad("write_file", path="a", content="b"))
        self.assertFalse((self.box.folder / "a").exists())
        entry = json.loads((self.root / "home/actions.jsonl").read_text().splitlines()[-1])
        self.assertEqual((entry["tool"], entry["status"]), ("write_file", "failed"))


class LoopTests(Base):
    def test_uses_tool_then_answers(self):
        model = FakeModel([call("write_file", path="a.txt", content="hi")], [{"content": "Done."}])
        events = list(Agent(model, self.box).ask("make a.txt"))
        self.assertEqual([e["type"] for e in events], ["tool", "result", "text", "done"])
        self.assertEqual((self.box.folder / "a.txt").read_text(), "hi")
        self.assertEqual(model.seen[1][-1]["role"], "tool")

    def test_facts_reach_the_model(self):
        self.box.remember("Named Sam")
        model = FakeModel([{"content": "Hi"}])
        list(Agent(model, self.box).ask("hello"))
        self.assertIn("Named Sam", model.seen[0][0]["content"])

    def test_endless_loop_and_engine_failure_end(self):
        events = list(Agent(FakeModel([call("list_files")]), self.box).ask("go"))
        self.assertEqual(sum(e["type"] == "tool" for e in events), MAX_STEPS)
        self.assertEqual(events[-1]["type"], "error")
        events = list(Agent(FakeModel(ModelError("gone")), self.box).ask("go"))
        self.assertEqual(events, [{"type": "error", "text": "gone"}])

    def test_stop_ends_command_and_keeps_history_valid(self):
        two = call("run_command", command="sleep 30")
        two["tool_calls"] *= 2
        agent = Agent(FakeModel([two]), self.box)
        threading.Timer(0.5, agent.stop).start()
        start = time.monotonic()
        events = list(agent.ask("go"))
        self.assertLess(time.monotonic() - start, 10)
        self.assertEqual(events[-1]["type"], "stopped")
        self.assertEqual([m["role"] for m in agent.messages], ["user", "assistant", "tool", "tool"])

    def test_fit_keeps_request_and_whole_steps(self):
        messages = [{"role": "user", "content": "old"}, {"role": "assistant", "content": "x" * 500},
                    {"role": "user", "content": "THE TASK"}]
        for i in range(10):
            messages += [{"role": "assistant", "content": "", **call("list_files")},
                         {"role": "tool", "tool_name": "list_files", "content": str(i) * 300}]
        kept = fit(messages, 1500)
        self.assertEqual(kept[0]["content"], "THE TASK")
        self.assertEqual(kept[-1], messages[-1])
        self.assertLess(len(json.dumps(kept)), 1700)
        self.assertEqual([m["role"] for m in kept[1:]], ["assistant", "tool"] * ((len(kept) - 1) // 2))
        self.assertEqual(fit(messages, 10**6), messages)
        self.assertLess(len(json.dumps(kept)), 1100)  # One big cut, not many small ones.

    def test_auto_thinks_only_after_trouble(self):
        script = ([call("read_file", path="none")], [call("list_files")], [{"content": "ok"}])
        for think, expected in (("auto", [False, True, False]), (True, [True] * 3), (False, [False] * 3)):
            model = FakeModel(*script)
            list(Agent(model, self.box).ask("go", think))
            self.assertEqual(model.thought, expected)

    def test_a_false_claim_is_checked(self):
        lie = [{"content": "I've created a file called note.txt for you."}]
        model = FakeModel(lie, [call("write_file", path="note.txt", content="x")], [{"content": "Now it is there."}])
        events = [e["type"] for e in Agent(model, self.box).ask("make a note")]
        self.assertEqual(events, ["text", "check", "tool", "result", "text", "done"])
        self.assertTrue((self.box.folder / "note.txt").exists())
        model = FakeModel(lie)  # Insists. Asked only once, so that it cannot go on for ever.
        self.assertEqual([e["type"] for e in Agent(model, self.box).ask("go")], ["text", "check", "text", "done"])

    def test_a_claimed_file_must_exist(self):
        said = [{"content": "I've created the file note.txt in your folder."}]
        model = FakeModel([call("run_command", command="echo hello")], said, [{"content": "It was not made."}])
        self.assertIn("check", [e["type"] for e in Agent(model, self.box).ask("go")])
        self.assertIn("note.txt", model.seen[2][-1]["content"])
        place = self.box.folder / "deep" / "note.txt"  # Named in full by the action, so it is found.
        model = FakeModel([call("write_file", path=str(place), content="x")], said)
        self.assertNotIn("check", [e["type"] for e in Agent(model, self.box).ask("go")])
        model = FakeModel([call("run_command", command="echo hello")], [{"content": "I deleted the file old.txt."}])
        self.assertNotIn("check", [e["type"] for e in Agent(model, self.box).ask("go")])

    def test_true_and_harmless_statements_are_not_checked(self):
        model = FakeModel([call("write_file", path="a.txt", content="x")], [{"content": "I created a.txt."}])
        self.assertNotIn("check", [e["type"] for e in Agent(model, self.box).ask("go")])
        for text in ("I have not created a file.", "I made a mistake. Oaks live longer.", "I've written a poem about trees.",
                     "I could create a file for you.", "You created a file called a.txt.", "Shall I save it to a file?"):
            model = FakeModel([{"content": text}])
            self.assertNotIn("check", [e["type"] for e in Agent(model, self.box).ask("go")], text)

    def test_going_in_circles_is_noticed_and_stopped(self):
        model = FakeModel([call("run_command", command="echo same")], [call("list_files")],
                          [call("run_command", command="echo same")], [{"content": "Finished."}])
        events = list(Agent(model, self.box).ask("go"))
        self.assertEqual(model.thought, [False, False, False, True])
        self.assertIn("already did exactly this", model.seen[3][-1]["content"])
        self.assertEqual(events[-1]["type"], "done")
        model = FakeModel([call("run_command", command="echo same")])
        events = list(Agent(model, self.box).ask("go"))
        self.assertIn("going in circles", events[-1]["text"])
        self.assertEqual(len(model.seen), 4)

    def test_endless_thinking_is_cut_short(self):
        model = FakeModel([{"thinking": "hmm " * 500}] * 50, [{"content": "Fine."}])
        events = list(Agent(model, self.box).ask("go", True))
        self.assertEqual(model.thought, [True, False])
        self.assertEqual([e["type"] for e in events[-2:]], ["text", "done"])

    def test_silent_reply_gets_one_more_try(self):
        model = FakeModel([{"thinking": "All done."}], [{"content": "Done."}])
        events = list(Agent(model, self.box).ask("go", True))
        self.assertEqual((model.thought, events[-2]["text"]), ([True, False], "Done."))
        events = list(Agent(FakeModel([{"content": ""}]), self.box).ask("go"))
        self.assertEqual([e["type"] for e in events], ["error", "done"])

    def test_page_keeps_what_the_model_no_longer_sees(self):
        model = FakeModel([{"content": "y" * 400}])
        model.context = 1200
        agent = Agent(model, self.box)
        for i in range(12):
            list(agent.ask(f"question {i}"))
        self.assertEqual(len(agent.shown), 24)
        self.assertLess(len(agent.messages), 24)


class RenameTests(Base):
    def test_old_folder_moves_once_and_never_replaces(self):
        old, new = self.root / "old", self.root / "new"
        old.mkdir()
        (old / "memory.json").write_text("mine")
        keep_old_data(old, new)
        self.assertEqual((new / "memory.json").read_text(), "mine")
        old.mkdir()
        keep_old_data(old, new)
        self.assertTrue(old.exists())
        self.assertEqual((new / "memory.json").read_text(), "mine")


class SetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.program = Path(temp.name) / "Programs/Ollama/ollama.exe"
        self.found = {"winget": "winget"}
        for patch in (mock.patch.dict("os.environ", {"LOCALAPPDATA": temp.name}),
                      mock.patch.object(Spedicus.shutil, "which", lambda name: self.found.get(name))):
            patch.start()
            self.addCleanup(patch.stop)

    def install(self, answer):
        def run(command, check):
            self.assertIn("Ollama.Ollama", command)
            self.program.parent.mkdir(parents=True)
            self.program.touch()
        with mock.patch("builtins.input", side_effect=[answer]), \
                mock.patch.object(Spedicus.subprocess, "run", side_effect=run) as ran:
            return Spedicus.install_ollama(), ran.called

    def test_installs_only_after_a_yes(self):
        self.assertIsNone(Spedicus.find_ollama())
        self.assertEqual(self.install("n"), (None, False))
        self.assertEqual(self.install(EOFError()), (None, False))
        self.assertEqual(self.install(""), (str(self.program), True))

    def test_without_an_installer_it_does_not_ask(self):
        self.found.clear()
        self.assertEqual(self.install("y"), (None, False))


class ServerTests(Base):
    def setUp(self):
        super().setUp()
        self.agent = Agent(FakeModel([{"content": "Hello"}]), self.box)
        self.server = make_server(self.agent, 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, **headers):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        self.addCleanup(conn.close)
        headers = {k.replace("_", "-"): v for k, v in headers.items()}
        conn.request(method, path, body, {"Content-Type": "application/json", **headers})
        reply = conn.getresponse()
        return reply.status, reply.read().decode()

    def test_chat_and_state(self):
        self.assertIn("Spedicus", self.request("GET", "/")[1])
        status, body = self.request("POST", "/api/chat", '{"message": "hi"}')
        self.assertEqual((status, [json.loads(x)["type"] for x in body.splitlines()]),
                         (200, ["text", "done"]))
        state = json.loads(self.request("GET", "/api/state")[1])
        self.assertEqual([m["text"] for m in state["messages"]], ["hi", "Hello"])
        self.request("POST", "/api/new", "{}")
        self.assertEqual(self.agent.messages, [])

    def test_other_websites_are_refused(self):
        body = '{"message": "hi"}'
        self.assertEqual(self.request("POST", "/api/chat", body, Origin="http://evil.example")[0], 403)
        self.assertEqual(self.request("POST", "/api/chat", body, Host="evil.example")[0], 403)
        self.assertEqual(self.request("POST", "/api/chat", body, Content_Type="text/plain")[0], 415)
        self.assertEqual(self.agent.messages, [])

    def test_only_the_page_may_change_the_use_of_the_graphics_card(self):
        self.assertEqual(self.request("GET", "/api/graphics")[0], 404)  # Not known in this test.
        asked = []

        class Card:
            def status(self):
                return {"text": ["A card."]}

            def set(self, level, desk, download):
                asked.append(level)
                return 0
        server = make_server(self.agent, port=0, graphics=Card())
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.port = server.server_address[1]
        self.assertEqual(json.loads(self.request("GET", "/api/graphics")[1])["text"], ["A card."])
        self.assertEqual(self.request("POST", "/api/graphics", '{"level": "all"}')[0], 403)
        self.assertEqual(self.request("POST", "/api/graphics", '{"level": "all"}', Origin=f"http://127.0.0.1:{self.port}")[0], 200)
        self.assertEqual(asked, ["all"])

    def test_bad_requests(self):
        for body in ("nope", "[]", '{"message": 5}', '{"message": " "}'):
            self.assertEqual(self.request("POST", "/api/chat", body)[0], 400)


if __name__ == "__main__":
    unittest.main()
