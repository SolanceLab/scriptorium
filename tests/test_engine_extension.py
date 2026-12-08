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
import threading
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "mcp"))
import engine_extension as ext  # noqa: E402

server = ext.server


class FakeCaller:
    """rooms.Caller's shape: `agent_id` is the identity, `agent` its display name (a label only)."""
    def __init__(self, room_id, private, agent_id=None, agent=None):
        self.room_id, self.private, self.agent_id, self.agent = room_id, private, agent_id, agent


class FakeRegistry:
    def __init__(self):
        self.rooms = {}        # key -> (room id, private)
        self.badges = {}       # badge -> (room id, agent id, display name), as rooms.py binds a badge to an agent id
        self.cancelled = set()

    def identify(self, key, badge=None):
        if key in self.cancelled or key not in self.rooms:
            return None
        room_id, private = self.rooms[key]
        agent_id = agent = None
        if badge:
            if badge not in self.badges or self.badges[badge][0] != room_id:
                return None
            _, agent_id, agent = self.badges[badge]     # the agent id the owner bound, and its display name
        return FakeCaller(room_id, private, agent_id, agent)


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
        if caller is None or not getattr(caller, "agent_id", None):
            raise PermissionError("a write needs a badge")
        return {"id": caller.agent_id, "name": caller.agent}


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


ALPHA, BETA, LUCA, IMPOSTOR = "agent_a1a1a1a1a1a1a1a1", "agent_b2b2b2b2b2b2b2b2", "agent_c3c3c3c3c3c3c3c3", \
    "agent_d4d4d4d4d4d4d4d4"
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
        reg.badges = {"badge-alpha": ("r-allowed", ALPHA, "alpha"), "badge-beta": ("r-barred", BETA, "beta"),
                      "badge-luca-cc": ("r-luca-cc", LUCA, "luca"),
                      "badge-luca-codex": ("r-luca-codex", LUCA, "luca"),
                      # the same display name, a different agent record (a room that named its own badge "luca")
                      "badge-other-luca": ("r-other", IMPOSTOR, "luca")}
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
        self.assertTrue(os.path.isdir(os.path.join(self.root, "pen", ALPHA)))      # keyed by the agent id
        self.assertFalse(os.path.exists(os.path.join(self.root, "pen", "alpha")))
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
            self.assertIn("--owner=" + ALPHA, cmd)      # the badge's agent id owns the notes, not its display name
            self.assertNotIn("--owner=alpha", cmd)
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

    def test_same_name_different_agent_id_is_not_shared(self):
        # Two rooms bound to one agent id share its journal; another agent id with the same display name sees an
        # empty journal and cannot read, edit or delete the first one's entries.
        text, err = self.call("journal_write", {"collection": "journal", "body": "luca's line"},
                              key=LUCA_CC_KEY, badge="badge-luca-cc")
        self.assertFalse(err, text)
        entry = json.loads(text)["id"]
        text, err = self.call("journal_read", {"id": entry}, key=LUCA_CODEX_KEY, badge="badge-luca-codex")
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["body"], "luca's line")
        other = dict(key=OTHER_KEY, badge="badge-other-luca")
        text, err = self.call("journals", {}, **other)
        self.assertFalse(err, text)
        self.assertNotIn("journal", [j.get("collection", j) if isinstance(j, dict) else j
                                     for j in (json.loads(text) or [])])
        self.assertNotIn("luca's line", text)
        for name, args in (("journal_read", {"id": entry}),
                           ("journal_edit", {"id": entry, "body": "taken over", "based_on": 1}),
                           ("journal_delete", {"id": entry})):
            text, err = self.call(name, args, **other)
            self.assertTrue(err, name)
            self.assertNotIn("luca's line", text)
        text, err = self.call("journal_read", {"id": entry}, key=LUCA_CC_KEY, badge="badge-luca-cc")
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["body"], "luca's line")      # untouched
        self.assertTrue(os.path.isdir(os.path.join(self.root, "pen", LUCA)))
        self.assertFalse(os.path.exists(os.path.join(self.root, "pen", "luca")))

    def _legacy_journal(self, name, body):
        """A journal written before agent ids existed: <root>/pen/<display name>."""
        store = server.Config.pen
        return store.write(name, "journal", body)

    def test_journal_from_before_ids_is_not_handed_out_by_name(self):
        # Any new agent id can carry the display name "luca": the name alone never opens the old journal.
        entry = self._legacy_journal("luca", "old line")
        for key, badge in ((LUCA_CC_KEY, "badge-luca-cc"), (OTHER_KEY, "badge-other-luca")):
            text, err = self.call("journals", {}, key=key, badge=badge)
            self.assertFalse(err, text)
            self.assertNotIn("journal", text)
            for name, args in (("journal_read", {"id": entry}),
                               ("journal_edit", {"id": entry, "body": "x", "based_on": 1}),
                               ("journal_delete", {"id": entry})):
                text, err = self.call(name, args, key=key, badge=badge)
                self.assertTrue(err, name)
                self.assertNotIn("old line", text)
        with open(os.path.join(self.root, "pen", ext.AGENT_JOURNALS), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["agents"], {LUCA: LUCA, IMPOSTOR: IMPOSTOR})
        self.assertEqual(server.Config.pen.read("luca", entry)["body"], "old line")     # untouched

    def test_journal_from_before_ids_goes_to_the_id_the_owner_binds(self):
        entry = self._legacy_journal("luca", "old line")
        ext.bind_legacy_journal("luca", LUCA)
        for key, badge in ((LUCA_CC_KEY, "badge-luca-cc"), (LUCA_CODEX_KEY, "badge-luca-codex")):
            text, err = self.call("journal_read", {"id": entry}, key=key, badge=badge)
            self.assertFalse(err, text)
            self.assertEqual(json.loads(text)["body"], "old line")
        # another id with the same name gets an empty journal and cannot touch the old one
        text, err = self.call("journals", {}, key=OTHER_KEY, badge="badge-other-luca")
        self.assertFalse(err, text)
        self.assertNotIn("journal", text)
        for name, args in (("journal_read", {"id": entry}), ("journal_edit", {"id": entry, "body": "x", "based_on": 1}),
                           ("journal_delete", {"id": entry})):
            text, err = self.call(name, args, key=OTHER_KEY, badge="badge-other-luca")
            self.assertTrue(err, name)
            self.assertNotIn("old line", text)
        with open(os.path.join(self.root, "pen", ext.AGENT_JOURNALS), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["agents"], {LUCA: "luca", IMPOSTOR: IMPOSTOR})
        # the binding never changes later
        with self.assertRaises(ValueError):
            ext.bind_legacy_journal("luca", IMPOSTOR)           # that journal already belongs to LUCA
        with self.assertRaises(ValueError):
            ext.bind_legacy_journal("luca", LUCA)               # LUCA already has its journal
        text, err = self.call("journal_read", {"id": entry}, key=OTHER_KEY, badge="badge-other-luca")
        self.assertTrue(err)
        text, err = self.call("journal_read", {"id": entry}, key=LUCA_CC_KEY, badge="badge-luca-cc")
        self.assertFalse(err, text)

    def test_binding_is_refused_after_first_use_or_without_an_old_journal(self):
        with self.assertRaises(ValueError):
            ext.bind_legacy_journal("luca", LUCA)               # no old journal named luca
        text, err = self.call("journal_write", {"collection": "journal", "body": "new"},
                              key=OTHER_KEY, badge="badge-other-luca")
        self.assertFalse(err, text)
        entry = self._legacy_journal("luca", "old line")
        with self.assertRaises(ValueError):
            ext.bind_legacy_journal("luca", IMPOSTOR)           # IMPOSTOR already has its own journal
        text, err = self.call("journal_read", {"id": entry}, key=OTHER_KEY, badge="badge-other-luca")
        self.assertTrue(err)
        for bad in (("../x", LUCA), ("luca", ".agents.json"), ("luca", "a/b")):
            with self.assertRaises(ValueError):
                ext.bind_legacy_journal(*bad)

    def test_owner_can_bind_after_a_read_only_first_use(self):
        entry = self._legacy_journal("luca", "old line")
        text, err = self.call("journals", {}, key=LUCA_CC_KEY, badge="badge-luca-cc")     # read-only first use
        self.assertFalse(err, text)
        ext.bind_legacy_journal("luca", LUCA)
        text, err = self.call("journal_read", {"id": entry}, key=LUCA_CC_KEY, badge="badge-luca-cc")
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["body"], "old line")
        with self.assertRaises(ValueError):
            ext.bind_legacy_journal("luca", LUCA)               # bound once, never again

    def test_binding_keeps_entries_the_agent_already_wrote(self):
        self._legacy_journal("luca", "old line")
        text, err = self.call("journal_write", {"collection": "journal", "body": "mine"},
                              key=LUCA_CC_KEY, badge="badge-luca-cc")
        self.assertFalse(err, text)
        with self.assertRaises(ValueError):
            ext.bind_legacy_journal("luca", LUCA)
        text, err = self.call("journals", {}, key=LUCA_CC_KEY, badge="badge-luca-cc")
        self.assertFalse(err, text)
        self.assertIn("journal", text)
        with open(os.path.join(self.root, "pen", ext.AGENT_JOURNALS), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["agents"], {LUCA: LUCA})

    def test_bind_command_waits_for_the_engine_lock(self):
        self._legacy_journal("luca", "old line")
        with ext._journals_locked():
            run = subprocess.Popen([sys.executable, os.path.join(HERE, "..", "mcp", "engine_extension.py"),
                                    "bind-legacy-journal", "--root", self.root, "luca", LUCA],
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            try:
                with self.assertRaises(subprocess.TimeoutExpired):
                    run.wait(timeout=3)                             # blocked while another process holds the record
                ext._write_journals_map(ext._journals_map_path(), {IMPOSTOR: "luca"})   # written under the lock
            except BaseException:
                run.kill()
                raise
        out, errout = run.communicate(timeout=60)
        self.assertNotEqual(run.returncode, 0, out)               # it read the record written under the lock
        with open(os.path.join(self.root, "pen", ext.AGENT_JOURNALS), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["agents"], {IMPOSTOR: "luca"})

    def test_bind_legacy_journal_command(self):
        self._legacy_journal("luca", "old line")
        run = subprocess.run([sys.executable, os.path.join(HERE, "..", "mcp", "engine_extension.py"),
                              "bind-legacy-journal", "--root", self.root, "luca", LUCA],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        with open(os.path.join(self.root, "pen", ext.AGENT_JOURNALS), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["agents"], {LUCA: "luca"})
        run = subprocess.run([sys.executable, os.path.join(HERE, "..", "mcp", "engine_extension.py"),
                              "bind-legacy-journal", "--root", self.root, "luca", IMPOSTOR],
                             capture_output=True, text=True, timeout=60)
        self.assertNotEqual(run.returncode, 0)

    def test_configured_agents_are_not_consulted_with_a_badge(self):
        with mock.patch.dict(os.environ, {server.AGENTS_ENV: json.dumps({"SOME_KEY": "alpha"})}):
            text, err = self.call("journal_write", {"collection": "journal", "body": "x"})
        self.assertFalse(err, text)
        text, err = self.call("journals", {"of": "alpha"})
        self.assertTrue(err)
        self.assertTrue(os.path.isdir(os.path.join(self.root, "pen", ALPHA)))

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
        self.assertTrue(os.path.isdir(os.path.join(self.root, "pen", BETA)))
        self.assertFalse(os.path.exists(os.path.join(self.root, "pen", ALPHA)))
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

    def test_register_missing_folder_raises_exception_not_system_exit(self):
        missing = os.path.join(self.root, "missing-scriptorium")
        svc = FakeService({"scriptorium": {"root": missing}})
        with self.assertRaises(Exception) as ctx:
            ext.register(svc, rooms_module=self.rooms)
        msg = str(ctx.exception)
        self.assertIn(missing, msg)
        self.assertIn("create it", msg.lower())
        self.assertIn("connect", msg.lower())
        self.assertNotIn(ext.PATH, svc.posts)
        # Unset root, home folder, and bad timezone also raise plain Exception (never SystemExit).
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("SCRIPTORIUM_ROOT", None)
            for bad_cfg in ({}, {"scriptorium": {"root": os.path.expanduser("~")}},
                            {"scriptorium": {"root": self.root, "pen_timezone": "Mars/Olympus"}}):
                bad_svc = FakeService(bad_cfg)
                with self.assertRaises(Exception):
                    ext.register(bad_svc, rooms_module=self.rooms)
                self.assertNotIn(ext.PATH, bad_svc.posts)

    def test_first_read_records_nothing_and_returns_empty(self):
        agents_file = os.path.join(self.root, "pen", ext.AGENT_JOURNALS)
        text, err = self.call("journals", {}, key=LUCA_CC_KEY, badge="badge-luca-cc")
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text), [])
        text, err = self.call("journal_list", {"collection": "journal"}, key=LUCA_CC_KEY, badge="badge-luca-cc")
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text), [])
        text, err = self.call("journal_read", {"id": "0" * 32}, key=LUCA_CC_KEY, badge="badge-luca-cc")
        self.assertTrue(err)
        self.assertIn("not found", text)
        self.assertFalse(os.path.exists(agents_file))
        self.assertFalse(os.path.exists(os.path.join(self.root, "pen", LUCA)))
        # Even after another agent writes, a first read by LUCA still records nothing for LUCA.
        text, err = self.call("journal_write", {"collection": "journal", "body": "beta's line"},
                              key=BARRED_KEY, badge="badge-beta")
        self.assertFalse(err, text)
        text, err = self.call("journals", {}, key=LUCA_CC_KEY, badge="badge-luca-cc")
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text), [])
        with open(agents_file, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["agents"], {BETA: BETA})

    def test_first_write_records_default_folder_under_lock(self):
        agents_file = os.path.join(self.root, "pen", ext.AGENT_JOURNALS)
        holder_code = (
            "import sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import engine_extension as ext\n"
            "ext.server.Config.root = sys.argv[2]\n"
            "with ext._journals_locked():\n"
            "    print('LOCKED', flush=True)\n"
            "    sys.stdin.read()\n"
        )
        result = {}

        def do_write():
            result["out"] = self.call("journal_write", {"collection": "journal", "body": "first entry"},
                                      key=LUCA_CC_KEY, badge="badge-luca-cc")

        with subprocess.Popen(
            [sys.executable, "-B", "-c", holder_code, os.path.join(HERE, "..", "mcp"), self.root],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ) as holder:
            try:
                self.assertEqual(holder.stdout.readline().strip(), "LOCKED")
                t = threading.Thread(target=do_write)
                t.start()
                t.join(timeout=0.3)
                self.assertTrue(t.is_alive())                        # blocked on pen/.agents.lock
                self.assertFalse(os.path.exists(agents_file))        # nothing recorded while lock is held
            finally:
                holder.stdin.close()
                holder.wait(timeout=10)
            t.join(timeout=10)
            self.assertFalse(t.is_alive())
            self.assertEqual(holder.returncode, 0, holder.stderr.read())
        text, err = result["out"]
        self.assertFalse(err, text)
        with open(agents_file, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["agents"], {LUCA: LUCA})
        self.assertTrue(os.path.isfile(os.path.join(self.root, "pen", ext.AGENT_JOURNALS_LOCK)))



ANTECHAMBER_ENGINE = os.environ.get("ANTECHAMBER_ENGINE") or os.path.join(
    HERE, "..", "..", "antechamber-public", "engine")


def _real_rooms():
    """Antechamber's own engine/rooms.py, loaded by its path with a settings file that does not exist (so no
    machine's settings are read). Its own imports (config, adapters) are found beside it and taken out of
    sys.modules again afterwards. None when that checkout is not here."""
    path = os.path.join(ANTECHAMBER_ENGINE, "rooms.py")
    if not os.path.isfile(path):
        return None
    import importlib.util
    before = set(sys.modules)
    sys.path.insert(0, os.path.dirname(path))
    try:
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"ANTECHAMBER_CONFIG": os.path.join(tmp, "none.toml")}):
            spec = importlib.util.spec_from_file_location("antechamber_rooms_under_test", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
    finally:
        sys.path.remove(os.path.dirname(path))
        for name in set(sys.modules) - before:
            sys.modules.pop(name, None)
    return mod


class RealRoomsInterface(unittest.TestCase):
    """The extension against Antechamber's real rooms module: Registry.identify, Caller and writer() as they are."""

    @classmethod
    def setUpClass(cls):
        cls.real = _real_rooms()
        if cls.real is None:
            raise unittest.SkipTest("Antechamber's engine/rooms.py is not beside this checkout "
                                    "(set ANTECHAMBER_ENGINE to its engine folder to run this)")

    def setUp(self):
        saved = {k: v for k, v in vars(server.Config).items() if not k.startswith("__")}
        self.addCleanup(lambda: [setattr(server.Config, k, v) for k, v in saved.items()])
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.realpath(tmp.name)
        reg = self.real.Registry(os.path.join(self.root, "registry", "rooms.json"))
        cred = reg.create_owner("computer-1", "Test computer")
        cc = reg.enrol(cred, "claude-code", "computer-1", agents=({"new": "luca"},))
        luca = cc["agents"][0]["id"]
        codex = reg.enrol(cred, "codex", "computer-1", agents=(luca,))
        other = reg.enrol(cred, "antigravity", "computer-1", agents=({"new": "luca"},))
        self.luca, self.impostor = luca, other["agents"][0]["id"]
        self.assertNotEqual(self.luca, self.impostor)
        self.cc = (cc["key"], cc["badges"][luca])
        self.codex = (codex["key"], codex["badges"][luca])
        self.other = (other["key"], other["badges"][self.impostor])
        patch = mock.patch.object(self.real, "default", lambda: reg)
        patch.start()
        self.addCleanup(patch.stop)
        os.makedirs(os.path.join(self.root, "scriptorium"))
        self.service = FakeService({"scriptorium": {"root": os.path.join(self.root, "scriptorium")}})
        ext.register(self.service, rooms_module=self.real)

    def call(self, name, args, room):
        key, badge = room
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        h = FakeHandler(body, {"Authorization": "Bearer " + key, ext.BADGE_HEADER: badge})
        self.service.posts[ext.PATH](h)
        self.assertEqual(h.code, 200, h.obj)
        return h.obj["result"]["content"][0]["text"], h.obj["result"]["isError"]

    def test_writer_shape(self):
        caller = self.real.default().identify(*self.cc)
        self.assertEqual(self.real.writer(caller, "mallory"), {"id": self.luca, "name": "luca"})
        self.assertEqual(ext.badge_agent(caller), {"id": self.luca, "name": "luca"})
        self.assertIsNone(ext.badge_agent(self.real.default().identify(self.cc[0])))

    def test_one_id_shares_a_journal_and_the_same_name_does_not(self):
        text, err = self.call("journal_write", {"collection": "journal", "body": "luca's line"}, self.cc)
        self.assertFalse(err, text)
        entry = json.loads(text)["id"]
        text, err = self.call("journal_read", {"id": entry}, self.codex)
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["body"], "luca's line")
        for name, args in (("journal_read", {"id": entry}), ("journal_edit", {"id": entry, "body": "x", "based_on": 1}),
                           ("journal_delete", {"id": entry})):
            text, err = self.call(name, args, self.other)
            self.assertTrue(err, name)
            self.assertNotIn("luca's line", text)
        pen = os.path.join(self.root, "scriptorium", "pen")
        self.assertTrue(os.path.isdir(os.path.join(pen, self.luca)))
        self.assertFalse(os.path.exists(os.path.join(pen, "luca")))


if __name__ == "__main__":
    unittest.main()
