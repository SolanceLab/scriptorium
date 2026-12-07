# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Scriptorium's tools on the engine: POST /mcp/scriptorium, room keys only, the writer from the badge, private
facts only for rooms allowed to see them. A fake engine service and a fake rooms module stand in for Antechamber's
(recall_service.add_post, rooms.bearer_token / default().identify / writer). Invented people and facts."""
import io
import json
import os
import sys
import subprocess
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mcp"))
import engine_extension as ext  # noqa: E402

server = ext.server


class FakeCaller:
    def __init__(self, room_id, private, agent):
        self.room_id, self.private, self.agent = room_id, private, agent


class FakeRegistry:
    def __init__(self):
        self.rooms = {}        # key -> (room id, private)
        self.badges = {}       # badge -> (room id, agent name[, agent record]); rooms.py keeps the name only
        self.cancelled = set()

    def identify(self, key, badge=None):
        if key in self.cancelled or key not in self.rooms:
            return None
        room_id, private = self.rooms[key]
        agent = None
        if badge:
            if badge not in self.badges or self.badges[badge][0] != room_id:
                return None
            agent = self.badges[badge][1]       # what rooms.Caller.agent carries: the name bound by the owner
        return FakeCaller(room_id, private, agent)


class FakeRooms:
    """The parts of the engine's rooms module the extension uses."""
    def __init__(self):
        self.registry = FakeRegistry()

    @staticmethod
    def bearer_token(header):
        parts = str(header or "").strip().split(None, 1)
        return parts[1].strip() if len(parts) == 2 and parts[0].lower() == "bearer" else ""

    def default(self):
        return self.registry

    @staticmethod
    def writer(caller, requested=None):
        if caller is None or not caller.agent:
            raise PermissionError("a write needs a badge")
        return caller.agent


class FakeConfig:
    def __init__(self, values):
        self.values = values

    def get(self, section, key, default=None):
        return self.values.get(section, {}).get(key, default)


class FakeService:
    def __init__(self, settings):
        self.C = FakeConfig(settings)
        self.posts = {}

    def add_post(self, path, fn):
        self.posts[path] = fn


class FakeHandler:
    def __init__(self, body, headers):
        raw = json.dumps(body).encode()
        self.headers = dict({"Content-Type": "application/json", "Content-Length": str(len(raw))}, **headers)
        self.rfile = io.BytesIO(raw)
        self.code = self.obj = None

    def _send(self, code, obj):
        self.code, self.obj = code, obj

    def send_response(self, code):
        self.code = code

    def send_header(self, *a):
        pass

    def end_headers(self):
        pass


ALLOWED_KEY, BARRED_KEY, CANCELLED_KEY = "ak_room_" + "a" * 20, "ak_room_" + "b" * 20, "ak_room_" + "c" * 20
LUCA_CC_KEY, LUCA_CODEX_KEY, OTHER_KEY = "ak_room_" + "d" * 20, "ak_room_" + "e" * 20, "ak_room_" + "f" * 20
YOU = {"sections": [{"id": "about", "name": "About me", "starting_page": "Shared page."},
                    {"id": "old", "name": "Old section", "starting_page": "Legacy hidden page.", "private": True,
                     "note": "extra"}],
       "facts": [{"id": "y1", "section": "about", "fact": "Owner hides a diary.", "quote": "q diary"},
                 {"id": "y2", "section": "about", "fact": "Owner runs at dawn.", "quote": "q run", "private": False}],
       "removed": [], "processed": [], "allowed_channels": ["old name"]}
CARD = {"conversation_id": "person:alma", "title": "Alma (person card)", "aka": ["Al"], "pronouns": "she/her",
        "discord_ids": ["418273650192837465"], "calls": 3,
        "accounts": [{"platform": "Instagram", "handle": "alma.cello", "note": "met at the bar", "private": True}],
        "memories": [{"summary": "Secret tea habit.", "excerpt": "q tea"},
                     {"summary": "Moved to Porto.", "excerpt": "q porto", "private": False}],
        "rejected": [{"item": {"summary": "Rejected secret."}}]}
FACTS = [{"fact": "Fears the dentist.", "quote": "q dentist"},
         {"fact": "Plays the cello.", "quote": "q cello", "private": False}]


class EngineExtension(unittest.TestCase):
    def setUp(self):
        saved = {k: v for k, v in vars(server.Config).items() if not k.startswith("__")}
        self.addCleanup(lambda: [setattr(server.Config, k, v) for k, v in saved.items()])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.realpath(tmp.name)
        os.makedirs(os.path.join(self.root, "people"))
        os.makedirs(os.path.join(self.root, "found", "facts"))
        for path, doc in ((("people", "person-alma.json"), CARD), (("found", "facts", "alma.json"), FACTS),
                          (("found", "you.json"), YOU)):
            with open(os.path.join(self.root, *path), "w", encoding="utf-8") as f:
                json.dump(doc, f)
        self.rooms = FakeRooms()
        reg = self.rooms.registry
        reg.rooms = {ALLOWED_KEY: ("r-allowed", True), BARRED_KEY: ("r-barred", False),
                     CANCELLED_KEY: ("r-gone", True)}
        reg.cancelled = {CANCELLED_KEY}
        reg.rooms.update({LUCA_CC_KEY: ("r-luca-cc", False), LUCA_CODEX_KEY: ("r-luca-codex", False),
                          OTHER_KEY: ("r-other", False)})
        reg.badges = {"badge-alpha": ("r-allowed", "alpha"), "badge-beta": ("r-barred", "beta"),
                      "badge-luca-cc": ("r-luca-cc", "luca", "agent-luca"),
                      "badge-luca-codex": ("r-luca-codex", "luca", "agent-luca"),
                      # the same display name, a different agent record (a room that named its own badge "luca")
                      "badge-other-luca": ("r-other", "luca", "agent-impostor")}
        self.service = FakeService({"scriptorium": {"root": self.root}})
        ext.register(self.service, rooms_module=self.rooms)

    def post(self, body, key=None, badge=None, scheme="Bearer"):
        headers = {}
        if key:
            headers["Authorization"] = f"{scheme} {key}"
        if badge:
            headers[ext.BADGE_HEADER] = badge
        h = FakeHandler(body, headers)
        self.service.posts[ext.PATH](h)
        return h

    def call(self, name, args, key=ALLOWED_KEY, badge="badge-alpha"):
        h = self.post({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}},
                      key, badge)
        self.assertEqual(h.code, 200, h.obj)
        result = h.obj["result"]
        return result["content"][0]["text"], result["isError"]

    def test_mount_path_exists(self):
        self.assertIn("/mcp/scriptorium", self.service.posts)
        h = self.post({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, ALLOWED_KEY, "badge-alpha")
        names = {t["name"] for t in h.obj["result"]["tools"]}
        self.assertTrue({"write_notes", "write_people", "journal_write", "people_read", "you_read"} <= names)

    def test_no_bad_or_cancelled_key_refused(self):
        ping = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
        self.assertEqual(self.post(ping).code, 401)
        self.assertEqual(self.post(ping, "ak_room_" + "z" * 20).code, 401)
        self.assertEqual(self.post(ping, CANCELLED_KEY).code, 401)
        self.assertEqual(self.post(ping, ALLOWED_KEY, scheme="Basic").code, 401)
        self.assertEqual(self.post(ping, ALLOWED_KEY, badge="badge-beta").code, 401)   # a badge from another room
        self.assertEqual(self.post(ping, ALLOWED_KEY, scheme="bEaReR").code, 200)       # the scheme is case-insensitive

    def test_writer_comes_from_the_badge(self):
        text, err = self.call("journal_write", {"collection": "journal", "body": "hello", "agent": "mallory",
                                                "writer": "mallory"})
        self.assertFalse(err, text)
        entry_id = json.loads(text)["id"]
        text, err = self.call("journal_read", {"id": entry_id})
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["body"], "hello")
        self.assertTrue(os.path.isdir(os.path.join(self.root, "pen", "alpha")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "pen", "mallory")))

    def test_a_write_needs_a_badge(self):
        text, err = self.call("journal_write", {"collection": "journal", "body": "x"}, badge=None)
        self.assertTrue(err)
        self.assertIn("badge", text)
        text, err = self.call("write_notes", {"export": "x.json", "out": "notes"}, badge=None)
        self.assertTrue(err)
        self.assertIn("badge", text)

    def test_a_tools_call_without_an_id_never_runs(self):
        h = self.post({"jsonrpc": "2.0", "method": "tools/call",
                       "params": {"name": "journal_write", "arguments": {"collection": "journal", "body": "x"}}},
                      ALLOWED_KEY, None)
        self.assertEqual(h.code, 202)
        self.assertFalse(os.path.exists(os.path.join(self.root, "pen")))
        h = self.post({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": ["journal_write"]}, ALLOWED_KEY)
        self.assertIn("error", h.obj)

    def test_barred_room_gets_no_private_people_or_you_text(self):
        card, err = self.call("people_read", {"person": "alma"}, key=BARRED_KEY, badge="badge-beta")
        self.assertFalse(err, card)
        for secret in ("Secret tea", "Fears the dentist", "Rejected secret", "q tea", "q dentist"):
            self.assertNotIn(secret, card)
        doc = json.loads(card)
        self.assertEqual((doc["pronouns"], doc["aka"], doc["title"]), ("she/her", ["Al"], "Alma (person card)"))
        self.assertNotIn("Moved to Porto", card)      # card memories never reach a barred room
        self.assertNotIn("met at the bar", card)
        self.assertIn("Plays the cello", card)
        you, err = self.call("you_read", {}, key=BARRED_KEY, badge=None)
        self.assertFalse(err, you)
        self.assertNotIn("diary", you)
        self.assertIn("runs at dawn", you)
        self.assertNotIn("old name", you)
        listed, err = self.call("people_read", {}, key=BARRED_KEY, badge=None)
        self.assertEqual(json.loads(listed)["people"], [{"person": "alma", "title": "Alma (person card)"}])

    def test_allowed_room_gets_private_facts(self):
        card, err = self.call("people_read", {"person": "alma"})
        self.assertFalse(err, card)
        for text in ("Secret tea", "Fears the dentist", "Moved to Porto", "Plays the cello"):
            self.assertIn(text, card)
        self.assertNotIn("Rejected secret", card)
        you, _ = self.call("you_read", {})
        self.assertIn("diary", you)
        self.assertIn("runs at dawn", you)

    def test_unknown_person_and_path_escape_are_not_found(self):
        for person in ("nobody", "../found/you"):
            text, err = self.call("people_read", {"person": person}, key=BARRED_KEY, badge="badge-beta")
            self.assertTrue(err)
            self.assertNotIn("diary", text)

    def raw_call(self, name, args, key, badge):
        h = self.post({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}},
                      key, badge)
        self.assertEqual(h.code, 200, h.obj)
        return h.obj

    def test_barred_room_is_refused_each_writer_tool(self):
        args = {"export": "x.json", "out": "notes", "memories": "notes"}
        unknown = self.raw_call("no_such_tool", args, BARRED_KEY, "badge-beta")
        self.assertIn("error", unknown)
        for name in ("write_notes", "write_memories", "write_people"):
            for badge in ("badge-beta", None):
                answer = self.raw_call(name, args, BARRED_KEY, badge)
                self.assertEqual(answer, unknown, (name, badge))
        self.assertEqual(self.raw_call("no_such_tool", args, BARRED_KEY, None), unknown)
        self.assertEqual(self.raw_call("no_such_tool", args, ALLOWED_KEY, None), unknown)
        self.assertEqual(self.raw_call("no_such_tool", args, ALLOWED_KEY, "badge-alpha"), unknown)
        self.assertEqual(ext.WRITER_TOOLS, {t["name"] for t in server.TOOLS})
        listed = self.post({"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, BARRED_KEY, "badge-beta")
        names = {t["name"] for t in listed.obj["result"]["tools"]}
        self.assertFalse(names & ext.WRITER_TOOLS)
        self.assertIn("journal_write", names)

    def test_allowed_room_can_run_each_writer_tool(self):
        with open(os.path.join(self.root, "export.json"), "w", encoding="utf-8") as f:
            json.dump([], f)
        os.makedirs(os.path.join(self.root, "notes"))
        args = {"export": "export.json", "out": "notes", "memories": "notes", "agent": "mallory"}
        ran = []

        def fake_run(cmd, **kw):
            ran.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="wrote it\n", stderr="")

        with mock.patch.object(server.subprocess, "run", side_effect=fake_run), \
                mock.patch.object(server, "ENGINE", os.path.join(HERE, "..", "engine")):
            for name in ("write_notes", "write_memories", "write_people"):
                answer = self.raw_call(name, args, ALLOWED_KEY, "badge-alpha")
                self.assertEqual(answer["result"], {"content": [{"type": "text", "text": "wrote it"}],
                                                    "isError": False}, name)
        self.assertEqual([os.path.basename(c[1]) for c in ran], ["write_notes.py", "write_notes.py", "write_people.py"])
        for cmd in ran[:2]:
            self.assertIn("--owner=alpha", cmd)         # the badge's agent owns the notes
            self.assertNotIn("mallory", " ".join(cmd))
        self.assertIn(os.path.join(self.root, "export.json"), ran[0])

    def test_one_agent_shares_its_journal_across_rooms(self):
        text, err = self.call("journal_write", {"collection": "journal", "body": "luca's line"},
                              key=LUCA_CC_KEY, badge="badge-luca-cc")
        self.assertFalse(err, text)
        entry = json.loads(text)["id"]
        text, err = self.call("journal_read", {"id": entry}, key=LUCA_CODEX_KEY, badge="badge-luca-codex")
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["body"], "luca's line")
        text, err = self.call("journal_read", {"id": entry}, key=BARRED_KEY, badge="badge-beta")
        self.assertTrue(err)                            # another agent never reads it
        self.assertNotIn("luca's line", text)

    @unittest.expectedFailure
    def test_same_name_different_agent_record_is_not_shared(self):
        # TODO(antechamber join fix): rooms.py binds a badge to an agent *name* only, and redeem_join_code takes the
        # agent names from the joining computer's request. Two different agents with the same display name therefore
        # look the same here. Once rooms.py keeps an agent record (an agent id the owner binds each badge to) and
        # Caller exposes it, key the journal on that id in engine_extension.badge_agent and this test passes.
        text, err = self.call("journal_write", {"collection": "journal", "body": "luca's line"},
                              key=LUCA_CC_KEY, badge="badge-luca-cc")
        self.assertFalse(err, text)
        text, err = self.call("journal_read", {"id": json.loads(text)["id"]}, key=OTHER_KEY, badge="badge-other-luca")
        self.assertTrue(err)
        self.assertNotIn("luca's line", text)

    def test_malformed_messages_get_a_jsonrpc_error_before_any_dispatch(self):
        cases = [
            {"id": 1, "method": "tools/call", "params": {"name": "you_read", "arguments": {}}},            # no jsonrpc
            {"jsonrpc": "1.0", "id": 1, "method": "tools/call", "params": {"name": "people_read"}},
            {"jsonrpc": "2.0", "id": 1, "method": 7},
            {"jsonrpc": "2.0", "id": 1},
            {"method": "tools/call", "params": {"name": "you_read"}},                                      # no id either
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": ["you_read"]}},
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "you_read", "arguments": []}},
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": None},
            {"jsonrpc": "2.0", "method": "tools/call", "params": {"name": 7}},                             # id absent
            {"jsonrpc": "2.0", "id": None, "method": "tools/call", "params": {"name": 7}},                 # id null
            {"jsonrpc": "2.0", "method": "tools/call", "params": None},                                    # id absent
            {"jsonrpc": "2.0", "id": None, "method": "tools/call", "params": {"name": "you_read", "arguments": []}},
            ["not", "a", "message"],
        ]
        for body in cases:
            for key in (ALLOWED_KEY, BARRED_KEY):
                h = self.post([body], key, None)
                self.assertEqual(h.code, 200, body)
                self.assertEqual(len(h.obj), 1, body)
                self.assertIn("error", h.obj[0], body)
                self.assertNotIn("result", h.obj[0], body)
            if isinstance(body, dict):                  # a bare list is a batch: each item answered above
                h = self.post(body, ALLOWED_KEY, "badge-alpha")
                self.assertEqual(h.code, 200, body)
                self.assertIn("error", h.obj, body)

    def test_barred_room_journal_write_is_the_badges_agent(self):
        text, err = self.call("journal_write", {"collection": "journal", "body": "from beta", "agent": "alpha"},
                              key=BARRED_KEY, badge="badge-beta")
        self.assertFalse(err, text)
        self.assertTrue(os.path.isdir(os.path.join(self.root, "pen", "beta")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "pen", "alpha")))
        text, err = self.call("journal_read", {"id": json.loads(text)["id"]}, key=BARRED_KEY, badge="badge-beta")
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["body"], "from beta")

    def test_barred_output_has_exactly_the_allowlisted_fields(self):
        you = json.loads(self.call("you_read", {}, key=BARRED_KEY, badge=None)[0])
        self.assertEqual(set(you), {"sections", "facts"})
        self.assertEqual(you["sections"], [{"id": "about", "name": "About me", "starting_page": "Shared page."},
                                           {"id": "old", "name": "Old section"}])
        self.assertNotIn("Legacy hidden page", json.dumps(you))
        self.assertEqual([set(f) for f in you["facts"]], [{"id", "section", "fact", "quote", "private"}])
        card = json.loads(self.call("people_read", {"person": "alma"}, key=BARRED_KEY, badge="badge-beta")[0])
        self.assertEqual(set(card), {"conversation_id", "title", "aka", "pronouns", "discord_ids", "accounts",
                                     "facts", "person"})
        self.assertEqual(card["accounts"], [{"platform": "Instagram", "handle": "alma.cello"}])
        self.assertEqual([set(f) for f in card["facts"]], [{"fact", "quote", "private"}])
        allowed = json.loads(self.call("you_read", {})[0])
        self.assertIn("Legacy hidden page", json.dumps(allowed))


if __name__ == "__main__":
    unittest.main()
