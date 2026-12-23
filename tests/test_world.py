import json
import struct
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from spedicus.agent import world
from spedicus.agent.guests import Desk
from spedicus.agent.loop import Agent
from tests.test_agent import Base, FakeModel, ServerTests


def says(**fields):
    return [{"content": json.dumps(fields)}]


def glb(**told):
    """A 3D model file: a box from (-1, 0, -2) to (1, 4, 2), made twice as large and lifted by its nodes."""
    told = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
            "nodes": [{"scale": [2, 2, 2], "children": [1]}, {"mesh": 0, "translation": [0, 5, 0]}],
            "meshes": [{"primitives": [{"attributes": {"POSITION": 0}}]}],
            "accessors": [{"min": [-1, 0, -2], "max": [1, 4, 2]}], **told}
    text = json.dumps(told).encode()
    text += b" " * (-len(text) % 4)
    return struct.pack("<4sIII4s", b"glTF", 2, 20 + len(text), len(text), b"JSON") + text


BEGIN = [says(about="A garden of glass", name="Glimmer", sky="navy", ground="mint", goal="Build a glass tree."),
         says(told="I am a small robot.", kind="robot", skin="gray", shirt="teal", trousers="navy", hat="antenna", hat_color="gold")]
PARTS = [dict(is_a="trunk", shape="post", paint="brown", size=[2, 6, 2], spot=[0, 0, 0]),
         dict(is_a="crown", shape="ball", paint="green", size=[6, 6, 6], spot=[0, 9, 0])]


def move(act, what="", where="", say="Hello."):
    return says(thought="I want this.", act=act, what=what, where=where, say=say, mood="happy")


class WorldTests(Base):
    def live(self, *script):
        """A world that has begun, and the model that will say these things next."""
        self.model = FakeModel(*BEGIN, *script)
        self.model.can_see = lambda: False
        self.agent = Agent(self.model, self.box)
        self.world = world.World(self.agent, Desk(), self.root / "world")
        self.world.school.data["on"] = False  # See test_teacher.py.
        self.world.step()
        return self.world

    def names(self):
        return [t["name"] for t in self.world.state["things"]]

    def told(self):
        return self.world.state["diary"][-1]["text"]

    def test_it_begins_with_three_buildings_and_a_body_of_its_choice(self):
        state = self.live().state
        self.assertEqual(self.names(), ["home", "workshop", "lookout tower"])
        self.assertEqual((state["name"], state["body"]["kind"], state["body"]["shirt"]), ("Glimmer", "robot", world.COLORS["teal"]))
        again = world.World(self.agent, Desk(), self.root / "world")  # As after a restart.
        self.assertEqual(again.view()["world"]["name"], "Glimmer")

    def test_it_builds_next_to_what_it_names_and_walks_there(self):
        self.live(move("build", "glass tree", "home"), says(looks="Green.", parts=PARTS)).step()
        tree, home = self.world.state["things"][-1], self.world.state["things"][0]
        self.assertEqual((tree["name"], self.told()), ("glass tree", "Built glass tree."))
        self.assertLess(abs(tree["x"] - home["x"]) + abs(tree["z"] - home["z"]), 12)
        self.assertEqual([p[1] for p in tree["parts"]], [0, 3])  # The crown hung in the air and came down onto the trunk.
        end = self.world.state["path"][-1]
        self.assertEqual(end, [self.world.state["x"], self.world.state["z"]])
        self.assertTrue(all(self.world._free(*spot, gap=0) for spot in self.world.state["path"]))

    def test_nothing_is_there_twice(self):
        self.live(move("build", "the Homes")).step()
        self.assertEqual(len(self.names()), 3)
        self.assertIn("there already", self.told())

    def test_the_first_buildings_stay(self):
        self.live(move("take away", "home"), move("take away", "dragon")).step()
        self.assertIn("belongs to this place", self.told())
        self.world.step()
        self.assertIn("not there", self.told())
        self.assertEqual(len(self.names()), 3)

    def test_it_brings_in_a_3d_model(self):
        self.live(move("find", "octopus", "south"), says(number=1, height=6))
        with mock.patch.object(world, "fetch", return_value=glb()) as fetch:
            self.world.step()
        thing = self.world.state["things"][-1]
        self.assertIn("octopus", thing["title"].lower())
        self.assertEqual(thing["size"], [1.5, 3, 3])  # 4 by 8 by 8, made as high as it wanted.
        self.assertIn(thing["model"], fetch.call_args[0][0])
        self.assertEqual(self.world.model(thing["model"]).read_bytes(), glb())
        self.assertIsNone(self.world.model("../world"))

    def test_a_model_that_is_gone_or_broken_is_passed_over(self):
        self.live(move("find", "octopus"), says(number=1, height=6))
        gone = urllib.error.HTTPError("", 404, "", {}, None)
        with mock.patch.object(world, "fetch", side_effect=[gone, b"nonsense", glb()]):
            self.world.step()
        self.assertEqual((self.names()[-1], len(self.world.state["refused"])), ("octopus", 2))

    def test_no_internet_is_not_the_models_fault(self):
        self.live(move("find", "octopus"), says(number=1, height=6), move("rest"))
        with mock.patch.object(world, "fetch", side_effect=urllib.error.URLError("no network")):
            self.world.step()
        self.assertIn("could not download", self.told())
        self.assertEqual(self.world.state["refused"], [])
        self.box.online = False
        self.world.step()
        self.assertNotIn("octopus", self.names())

    def look(self, *script):
        self.live(*script)
        self.model.can_see = lambda: True
        with mock.patch.object(world, "fetch", return_value=glb()):
            self.world.step()
        self.world.view()  # Somebody is watching, so there will be a picture.
        self.world.picture(self.world.state["things"][-1]["id"], "cGljdHVyZQ==")
        self.world.step()

    def test_it_looks_at_what_it_made_without_being_told_what_it_is(self):
        self.look(move("build", "glass tree"), says(looks="Green.", parts=PARTS), says(seen="A green tree."), says(fits=True, better=""))
        asked = self.model.seen[-2][-1]
        self.assertEqual(asked["images"], ["cGljdHVyZQ=="])
        self.assertNotIn("glass tree", json.dumps(self.model.seen[-2]))
        self.assertIn("It worked", self.told())

    def test_what_cannot_be_recognized_is_built_again_once(self):
        self.look(move("build", "glass tree"), says(looks="Green.", parts=PARTS), says(seen="A lollipop."),
                  says(fits=False, better="Add branches."), says(looks="Green.", parts=PARTS * 2), says(seen="A lollipop."), says(fits=False, better="More."))
        self.assertIn("Add branches.", self.model.seen[-1][-1]["content"])
        thing = self.world.state["things"][-1]
        self.assertEqual((thing["name"], len(thing["parts"]), thing["look"]), ("glass tree", 4, "wanted"))
        self.world.picture(thing["id"], "cGljdHVyZQ==")
        self.world.step()
        self.assertEqual((self.names().count("glass tree"), self.world.state["things"][-1]["look"]), (1, "done"))

    def test_what_is_built_again_larger_covers_nobody(self):
        wide = [dict(is_a="wall", shape="box", paint="red", size=[14, 4, 14], spot=[0, 0, 0])]
        self.look(move("build", "glass tree", "home"), says(looks="Green.", parts=PARTS), says(seen="A lollipop."),
                  says(fits=False, better="Wider."), says(looks="Red.", parts=wide))
        thing, state = self.world.state["things"][-1], self.world.state
        self.assertEqual((thing["name"], thing["wide"], self.names().count("glass tree")), ("glass tree", 3.5, 1))
        for other in state["things"][:-1]:
            self.assertFalse(abs(thing["x"] - other["x"]) < thing["wide"] + other["wide"] and abs(thing["z"] - other["z"]) < thing["deep"] + other["deep"])
        self.assertTrue(self.world._free(state["x"], state["z"], gap=0))

    def test_a_full_world_is_not_a_failed_search(self):
        self.live(move("find", "octopus"))
        with mock.patch.object(world, "MOST", 3):
            self.world.step()
        self.assertIn("the world is full", self.told())

    def test_a_wrong_3d_model_is_taken_away_and_not_chosen_again(self):
        self.look(move("find", "octopus"), says(number=1, height=6), says(seen="A chair.", sure_it_fits=False))
        self.assertNotIn("octopus", self.names())
        refused = self.world.state["refused"]
        self.assertEqual(len(refused), 1)
        self.assertNotIn(refused[0], [row[0] for row in world.search("octopus", refused)])

    def test_it_learns_from_what_happened(self):
        self.live(*[move("rest", say=f"Day {n}.") for n in range(world.THINK_EVERY)],
                  says(goal="Plant a forest.", trait="I love quiet mornings."), says(lesson="Trees need a thick trunk."), move("rest"))
        for _ in range(world.THINK_EVERY + 2):
            self.world.step()
        self.assertEqual((self.world.mind, self.world.state["goal"]),
                         ({"lessons": ["Trees need a thick trunk."], "traits": ["I love quiet mornings."]}, "Plant a forest."))
        for line in ("Trees need a thick trunk.", "I love quiet mornings."):
            self.assertIn(line, self.model.seen[-1][-1]["content"])
        self.world.start_over()  # What it learned goes along, also with another model.
        self.assertEqual(world.World(self.agent, Desk(), self.root / "world").mind, self.world.mind)

    def test_it_does_not_dance_forever(self):
        self.live(move("build", "glass tree"), says(looks="Green.", parts=PARTS), move("dance"), move("rest"))
        for _ in range(3):  # Builds, looks at it, dances.
            self.world.step()
        self.assertEqual(self.told(), "Danced.")
        self.world.step()  # Resting now is not one of its choices.
        self.assertTrue(self.model.seen[-1][-1]["content"].endswith("is one of: build, find, take away."))
        self.world.hear("Have a rest!")  # Unless the owner wants it.
        self.world.step()
        self.assertTrue(self.model.seen[-1][-1]["content"].endswith("take away, walk, dance, wave, rest."))

    def test_the_chat_knows_its_other_life(self):
        self.live(move("build", "glass tree"), says(looks="Green.", parts=PARTS)).step()
        self.world.mind["traits"] = ["I love quiet mornings."]
        told = self.agent._system()["content"]
        for line in ("Glimmer", "what you put there: glass tree", "Built glass tree.", "I love quiet mornings."):
            self.assertIn(line, told)
        self.world.forget("I love quiet mornings.")
        self.assertNotIn("quiet mornings", self.agent._system()["content"])
        self.agent.reset(private=True)
        self.assertNotIn("Glimmer", self.agent._system()["content"])

    def test_the_owner_is_heard_and_their_taste_counts(self):
        self.live(move("dance"), move("rest"))
        self.world.hear("Please dance!")
        self.world.rate(1, False)
        self.world.step()
        asked = self.model.seen[-1][-1]["content"]
        self.assertIn('"Please dance!"', asked)
        self.assertIn("your owner does not like it", asked)
        self.world.step()
        self.assertNotIn("Please dance!", self.model.seen[-1][-1]["content"])
        self.world.remove(2)
        self.assertEqual(self.names(), ["home", "lookout tower"])
        with self.assertRaises(ValueError):
            self.world.rate(99, True)

    def test_it_comes_when_called(self):
        self.live(move("walk", "owner"))
        self.world.hear("Come here!", [20, 13.4])
        self.world.step()
        self.assertIn("24 steps south-east, and speaks to you", self.model.seen[-1][-1]["content"])
        self.assertEqual(self.told(), "Walked to your owner.")
        self.assertLessEqual(abs(self.world.state["x"] - 20) + abs(self.world.state["z"] - 13), 3)
        self.world.hear("And now?", ["far", None])  # Nonsense from the page changes nothing.
        self.assertEqual(self.world.state["owner"], [20, 13])
        self.world.hear("I left.")  # From outside, so there is nowhere to walk to.
        self.world.step()
        self.assertNotIn("south-east, and speaks", self.model.seen[-1][-1]["content"])
        self.assertIn("is not there", self.told())

    def test_it_drops_what_it_is_doing_to_answer(self):
        self.live(move("rest"))
        waiting = threading.Event()

        def slow(messages, *_, **__):  # A model that thinks until somebody cancels it.
            waiting.set()
            stopped.wait(5)
            yield {"content": ""}
        stopped = threading.Event()
        with mock.patch.object(self.model, "chat", slow), mock.patch.object(self.model, "cancel", stopped.set), \
                mock.patch.multiple(world, ALONE=0.01):
            self.world.live(True)
            self.assertTrue(waiting.wait(5))
            self.model.chat = lambda *_, **__: iter(move("wave", say="Hi!"))
            self.world.hear("Hello!")
            self.wait_for(lambda: self.world.state["said"] == "Hi!")
            self.world.live(False)
            self.world.running.join(5)
        self.assertEqual((self.world.state["said"], self.world.problem), ("Hi!", ""))

    def test_it_also_drops_what_it_does_between_two_questions(self):
        self.live(move("build", "glass tree"), says(looks="Green.", parts=PARTS))
        draw = self.world._draw

        def called(*args):
            self.world.hear("Hello!")
            return draw(*args)
        with mock.patch.object(self.world, "_draw", called), self.assertRaises(RuntimeError):
            self.world.step()
        self.assertEqual((len(self.names()), self.world.state["heard"]), (3, ["Hello!"]))
        self.model.script = [move("wave", say="Hi!")]
        self.world.step()
        self.assertEqual((self.world.state["said"], self.world.state["heard"]), ("Hi!", []))

    def test_half_a_character_does_no_harm(self):
        self.live(move("rest", say="Hi \ud83d there"))
        self.world.step()
        self.world.hear("You \ud83d too")
        self.assertEqual((self.world.state["said"], self.world.state["heard"]), ("Hi there", ["You too"]))

    def test_a_damaged_file_does_not_keep_it_from_starting(self):
        self.live()
        self.world.mind["traits"] = ["I love quiet mornings."]
        self.world._save()
        whole = (self.world.path.read_text(encoding="utf-8"), (self.root / "world" / "self.json").read_text(encoding="utf-8"))
        cut = json.loads(whole[0])
        del cut["awake"]
        for state, mind, alive, traits in ((whole[0], whole[1], True, 1), ("[1]", whole[1], False, 1), ("\0" * 9, whole[1], False, 1), (json.dumps(cut), whole[1], False, 1),
                                           ('{"things": [5]}', whole[1], False, 1), (whole[0], "[1]", True, 0), (whole[0], '{"traits": 5, "lessons": [5]}', True, 0)):
            self.world.path.write_text(state, encoding="utf-8")
            (self.root / "world" / "self.json").write_text(mind, encoding="utf-8")
            again = world.World(self.agent, Desk(), self.root / "world")
            self.assertEqual((bool(again.view()["world"]), len(again.mind["traits"]), bool(again.character())), (alive, traits, alive), (state[:20], mind[:20]))
            self.assertFalse(again.running)
            if not alive:  # A new world must not be written over it.
                self.assertEqual((self.root / "world" / "world-damaged.json").read_text(encoding="utf-8"), state)

    def test_starting_over_keeps_the_old_world_in_a_file(self):
        self.live().start_over()
        self.assertIsNone(self.world.view()["world"])
        self.assertIn("Glimmer", (self.root / "world" / "world-before.json").read_text(encoding="utf-8"))
        self.world.mind["traits"] = ["I love quiet mornings."]
        self.world.forget("I love quiet mornings.")  # On a page that still shows the old world.
        self.assertEqual(world.World(self.agent, Desk(), self.root / "world").mind["traits"], [])

    def wait_for(self, what):
        until = time.monotonic() + 5
        while not what() and time.monotonic() < until:
            time.sleep(0.01)
        self.assertTrue(what())

    def test_it_lives_on_by_itself(self):
        self.live(move("rest"))
        with mock.patch.multiple(world, ALONE=0.01):
            self.world.live(True)
            self.wait_for(lambda: self.world.state["turn"] > 2)
            self.world.close()  # The program ends, and starts again.
            self.world.running.join(5)
            again = world.World(self.agent, Desk(), self.root / "world")
            days = again.state["turn"]
            again.resume()
            self.wait_for(lambda: again.state["turn"] > days)
            again.live(False)
            again.running.join(5)
        asleep = world.World(self.agent, Desk(), self.root / "world")
        asleep.resume()
        self.assertIsNone(asleep.running)

    def test_it_sleeps_when_the_model_makes_no_sense(self):
        self.live([{"content": "nonsense"}])
        with mock.patch.multiple(world, ALONE=0.01):
            self.world.live(True)
            self.world.running.join(5)
        self.assertIn("fell asleep", self.world.view()["problem"])

    def test_it_falls_asleep_again_when_it_is_woken_too_early(self):
        self.live([{"content": "nonsense"}])
        with mock.patch.multiple(world, ALONE=0.01, REST=0.01):
            self.world.live(True)
            self.wait_for(lambda: self.world.problem)
            self.world.live(True)  # Its thread has not ended yet.
            self.assertEqual(self.world.problem, "")
            self.wait_for(lambda: self.world.problem)

    def test_it_does_not_hurry_when_the_model_is_off(self):
        self.live(RuntimeError("Ollama is off."))
        self.world.desk.take(), self.world.desk.leave()
        self.world.hear("Hello!")
        with mock.patch.multiple(world, REST=0.1):
            self.world.live(True)
            time.sleep(0.35)
            self.world.live(False)
            self.world.running.join(5)
        self.assertLess(len(self.model.seen), 10)

    def test_it_goes_on_when_somebody_comes_to_look(self):
        self.live(move("rest"))
        self.world.live(True)
        time.sleep(0.2)
        turn = self.world.state["turn"]  # Now it waits for a minute, because nobody is there.
        self.world.view()
        self.wait_for(lambda: self.world.state["turn"] > turn)
        self.world.live(False)
        self.world.running.join(5)

    def test_it_rests_while_the_owner_chats(self):
        self.live(move("rest"))
        self.world.desk.take(), self.world.desk.leave()
        with mock.patch.multiple(world, ALONE=0.01, CHATTING=0.4):
            self.world.live(True)
            time.sleep(0.2)
            self.assertEqual((self.world.state["turn"], self.world.doing), (0, "resting while you chat"))
            self.world.live(False)
            self.world.running.join(5)

    def test_the_chat_goes_first(self):
        self.live(move("rest"))
        self.world.desk.take()
        with mock.patch.object(self.world.desk, "take_as_guest", return_value=False), self.assertRaises(RuntimeError):
            self.world.step()
        self.assertEqual(self.world.state["turn"], 0)


class ModelTests(unittest.TestCase):
    def test_measure(self):
        self.assertEqual(world.measure(glb()), [4, 8, 8])
        half = 2 ** -0.5
        turned = [{"mesh": 0, "rotation": [half, 0, 0, half]}]  # A quarter turn swaps height and depth.
        self.assertEqual([round(s, 6) for s in world.measure(glb(nodes=turned))], [2, 4, 4])
        self.assertEqual([round(s, 6) for s in world.measure(glb(nodes=[{"mesh": 0, "rotation": [0, half, 0, half]}]))], [4, 4, 2])

    def test_broken_and_nosy_models_are_refused(self):
        circle = [{"children": [0]}]
        bush = [{"children": [n + 1, n + 1]} for n in range(50)] + [{"mesh": 0}]  # Small, but it would never end.
        for raw in (b"", b"glTF", glb()[:60], glb(images=[{"uri": "https://example.com/spy.png"}]), glb(extensionsRequired=["KHR_draco_mesh_compression"]),
                    glb(nodes=circle), glb(accessors=[{}]), glb(nodes=bush),
                    glb(nodes=[{"mesh": 0, "scale": [10 ** 400, 1.5, 1]}])):
            with self.assertRaises(ValueError):
                world.measure(raw)

    def test_search(self):
        found = world.search("glowing octopuses")
        self.assertTrue(all("octopus" in f"{row[2]} {row[3]}".lower() for row in found))
        self.assertEqual(world.search("qwxzzy"), [])

    def test_settle_puts_things_on_the_ground_and_in_the_middle(self):
        low = [5, 0, 0, 2, 2, 2, "box", "#fff"]
        self.assertEqual(world.settle([low, [5, 7, 0, 1, 1, 1, "box", "#fff"], [9, 7, 0, 2, 1, 1, "box", "#fff"]]),
                         [[-2, 0, 0, 2, 2, 2, "box", "#fff"], [-2, 2, 0, 1, 1, 1, "box", "#fff"], [2, 0, 0, 2, 1, 1, "box", "#fff"]])


class WorldServerTests(ServerTests):
    def test_the_page_and_what_it_needs(self):
        status, page = self.request("GET", "/world")
        self.assertEqual((status, "importmap" in page), (200, True))
        for name in ("three.module.min.js", "three.core.min.js", "loaders/GLTFLoader.js"):
            self.assertEqual(self.request("GET", "/three/" + name)[0], 200)
        for path in ("/three/../world.py", "/three/LICENSE", "/api/world/model?id=../world"):
            self.assertEqual(self.request("GET", path)[0], 404)
        self.assertEqual(self.request("POST", "/api/world", "{}", Origin="http://evil.example")[0], 403)
        self.assertIn('id="world"', self.request("GET", "/")[1])

    def test_a_life(self):
        self.agent.llm.script = [*BEGIN, move("dance")]
        self.assertIsNone(json.loads(self.request("GET", "/api/world")[1])["world"])
        self.assertEqual(self.request("POST", "/api/world", '{"message": "hi"}')[0], 400)
        self.request("POST", "/api/world", '{"awake": true}')
        until = time.monotonic() + 10
        while not (state := json.loads(self.request("GET", "/api/world")[1]))["world"] and time.monotonic() < until:
            time.sleep(0.05)
        self.assertEqual(state["world"]["name"], "Glimmer")
        self.assertFalse(json.loads(self.request("POST", "/api/world", '{"awake": false}')[1])["awake"])
        self.assertEqual(self.request("POST", "/api/world", '{"thing": 1, "like": true}')[0], 200)
        self.assertEqual(self.request("POST", "/api/world", '{"thing": "x", "like": true}')[0], 400)


if __name__ == "__main__":
    unittest.main()
