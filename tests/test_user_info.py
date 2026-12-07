# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""The You notebook uses invented chats and a fake model."""

import contextlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "engine"))

import nightly
import read_owner
import user_info


DAY = "2026-10-01T09:00:00Z"


class Notebook(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "found"
        self.export = self.root / "conversations.json"
        self.calls = []
        model = patch.object(read_owner.wm, "call_model", side_effect=self.model)
        model.start()
        self.addCleanup(model.stop)

    def write(self, path, value):
        path.write_text(json.dumps(value), encoding="utf-8")

    def chats(self, *texts):
        turns = [{"uuid": f"u{i}", "sender": "human", "text": text, "created_at": DAY}
                 for i, text in enumerate(texts)]
        self.write(self.export, [{"uuid": "chat", "name": "A chat", "chat_messages": turns}])

    def model(self, cmd, prompt, timeout):
        data = json.loads(prompt.split("\n\n", 1)[1])
        self.calls.append(data["messages"])
        return json.dumps({"facts": [
            {"message_id": msg["id"], "quote": msg["owner_text"],
             "fact": msg["owner_text"], "section": "unrecognized" if i == 0 else "interests"}
            for i, msg in enumerate(data["messages"]) if msg["owner_text"].startswith(("I ", "Yes"))
        ]})

    def run_nightly(self, *args, ok=0):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            rc = nightly.main(["--root", str(self.root), "--out", str(self.out), *args])
        self.assertEqual(rc, ok, output.getvalue())
        return output.getvalue()

    def facts(self):
        return user_info.read(self.out)["facts"]

    def test_dated_sourced_fact_zero_cards_and_duplicate_import(self):
        self.chats("I keep bees.")
        cards = self.root / "empty-cards"
        cards.mkdir()
        self.write(self.root / "capture-claude-chat.json", {
            "schema_version": 1, "site": "claude", "conversation_id": "chat",
            "title": "A chat", "exported_at": DAY, "complete": True,
            "branch": ["browser-id"], "messages": [
                {"id": "browser-id", "role": "user", "text": "I keep bees.", "created_at": DAY}
            ],
        })
        self.assertIn("no person cards", self.run_nightly("--export", str(self.export), "--cards", str(cards)))
        self.assertEqual(len(self.calls[0]), 1)
        fact, = self.facts()
        self.assertEqual((fact["fact"], fact["said_on"], fact["status"], fact["section"], fact["private"]),
                         ("I keep bees.", "2026-10-01", "automatic", "about", True))
        self.assertEqual((fact["source"]["site"], fact["source"]["conversation_id"],
                          set(fact["source"]["message_ids"])), ("claude", "chat", {"browser-id", "u0"}))
        self.run_nightly()
        self.assertEqual(len(self.calls), 1)

    def test_missing_and_unreadable_input_with_last_read(self):
        self.chats("I keep bees.")
        self.assertIn("export grok: missing", self.run_nightly())
        self.export.write_text("bad JSON", encoding="utf-8")
        self.assertIn("conversations.json: unreadable", self.run_nightly(ok=1))
        status = json.loads((self.out / "you-status.json").read_text())
        row = next(row for row in status["inputs"] if row["input"] == "conversations.json")
        self.assertEqual(row["state"], "unreadable")
        self.assertTrue(row["last_read"])

    def test_later_capture_adds_message_id_without_another_model_call(self):
        self.chats("I keep bees.")
        self.run_nightly()
        old, = self.facts()
        self.write(self.root / "capture-claude-chat.json", {
            "schema_version": 1, "site": "claude", "conversation_id": "chat",
            "title": "A chat", "exported_at": DAY, "complete": True,
            "branch": ["capture-id"], "messages": [
                {"id": "capture-id", "role": "user", "text": "I keep bees.", "created_at": None}
            ],
        })
        self.run_nightly()
        fact, = self.facts()
        self.assertEqual(fact["id"], old["id"])
        self.assertEqual(set(fact["source"]["message_ids"]), {"u0", "capture-id"})
        self.assertEqual(len(self.calls), 1)

    def test_capture_and_export_keep_distinct_repeated_messages(self):
        self.chats("I keep bees.")
        second_day = "2026-10-02T09:00:00Z"
        self.write(self.root / "capture-claude-chat.json", {
            "schema_version": 1, "site": "claude", "conversation_id": "chat",
            "title": "A chat", "exported_at": second_day, "complete": True,
            "branch": ["later"], "messages": [
                {"id": "later", "role": "user", "text": "I keep bees.", "created_at": second_day}
            ],
        })
        self.run_nightly()
        self.assertEqual({(f["source"]["message_id"], f["said_on"]) for f in self.facts()},
                         {("u0", "2026-10-01"), ("later", "2026-10-02")})

    def test_timed_out_model_leaves_batch_unread_and_reports_only_error_type(self):
        self.chats("I keep bees.")
        with patch.object(read_owner.wm, "call_model", side_effect=subprocess.TimeoutExpired("fixture", 1)):
            output = self.run_nightly(ok=1)
        self.assertIn("Owner step failed (TimeoutExpired)", output)
        self.assertNotIn("fixture", output)
        self.assertEqual(user_info.read(self.out)["processed"], [])
        self.run_nightly()
        self.assertEqual(len(self.facts()), 1)

    def test_replay_after_partial_write_keeps_edit_removal_and_unique_facts(self):
        self.chats("I keep bees.", "I keep goats.", "I grow tomatoes.")
        real_save = read_owner.save_batch

        def interrupted(doc, batch, facts):
            if batch[0]["id"] == "u2":
                raise OSError("simulated write failure")
            return real_save(doc, batch, facts)

        with patch.object(read_owner, "BATCH_SIZE", 2):
            with patch.object(read_owner, "save_batch", side_effect=interrupted):
                self.run_nightly(ok=1)
            first, second = self.facts()
            user_info.save(self.out, {"op": "edit_fact", "id": first["id"], "text": "Keeps native bees."})
            user_info.save(self.out, {"op": "remove_fact", "id": second["id"]})
            self.calls.clear()
            self.run_nightly()
            self.assertEqual([m["owner_text"] for batch in self.calls for m in batch], ["I grow tomatoes."])
            self.assertEqual([f["fact"] for f in self.facts()], ["Keeps native bees.", "I grow tomatoes."])
            # Deliberately rewind the owner checkpoint to exercise the merge path too.
            user_info.update(self.out, lambda doc: doc["processed"].clear())
            self.run_nightly()
        edited, new = self.facts()
        self.assertEqual((edited["id"], edited["status"], new["fact"]),
                         (first["id"], "edited", "I grow tomatoes."))
        self.assertEqual(user_info.read(self.out)["removed"][0]["quote"], "I keep goats.")

    def test_untrusted_speaker_excluded_and_reply_keeps_assistant_question(self):
        class Source:
            def cards(self):
                return []

            def read(self, cursor):
                return [
                    dict(id=mid, site="discord", room="room", conversation_id="thread",
                         said_at=DAY, sender=role, sender_id=author, text=text)
                    for mid, role, author, text in [
                        ("other", "user", "wrong", "I collect stamps."),
                        ("question", "assistant", "bot", "Do you keep bees?"),
                        ("owner", "user", "correct", "Yes, I do."),
                    ]
                ]

        with patch.object(nightly.rr, "load_ref", return_value=Source()):
            self.run_nightly("--source", "fixture:source", "--owner-author", "discord=correct")
        self.assertEqual(len(self.calls[0]), 1)
        self.assertEqual(self.calls[0][0]["assistant_context"], "Do you keep bees?")
        self.assertEqual(self.facts()[0]["source"]["message_id"], "owner")

    def test_starting_page_command_and_section_settings(self):
        cmd = [sys.executable, str(REPO / "engine/user_info.py"), "--out", str(self.out),
               "save-starting-page", "about"]
        subprocess.run(cmd, input="Opening notes.\n", text=True, check=True, capture_output=True)
        doc = user_info.read(self.out)
        self.assertEqual(doc["allowed_channels"], [])
        about = next(s for s in doc["sections"] if s["id"] == "about")
        self.assertEqual(about["starting_page"], "Opening notes.\n")
        self.assertNotIn("private", about)
        user_info.save(self.out, {"op": "set_allowed_channels", "channels": ["desktop", "desktop"]})
        self.assertEqual(user_info.read(self.out)["allowed_channels"], ["desktop"])

    @unittest.skipUnless(shutil.which("node"), "Node is needed for the dashboard host")
    def test_starting_page_dashboard_adapter_and_api(self):
        # Use the real request handler without binding a socket.
        script = """
import { Readable } from 'node:stream'
import { createLocalHost } from './dashboard/example-host/serve.mjs'
import { createLocalFilesAdapter } from './dashboard/adapters/local-files.js'
const out = process.argv[1]
const handler = createLocalHost({ cards: out, out }).listeners('request')[0]
const adapter = createLocalFilesAdapter({ fetchImpl: async (url, init = {}) => {
  const req = Readable.from(init.body ? [Buffer.from(init.body)] : [])
  Object.assign(req, { url, method: init.method || 'GET', headers: { host: 'localhost', ...init.headers } })
  let response
  await handler(req, {
    writeHead(status) {
      return { end(data) { response = { ok: status === 200, status, json: async () => JSON.parse(data) } } }
    },
  })
  return response
} })
await adapter.changeNotebook({ op: 'save_starting_page', id: 'about', text: 'Saved by the page.' })
const got = await adapter.readNotebook()
if (got.sections.find(s => s.id === 'about').starting_page !== 'Saved by the page.') process.exitCode = 1
"""
        result = subprocess.run(["node", "--input-type=module", "-e", script, str(self.out)],
                                cwd=REPO, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(user_info.read(self.out)["sections"][0]["starting_page"], "Saved by the page.")


class CoveredPhraseTest(unittest.TestCase):
    def test_short_reply_inside_another_word_is_not_dropped(self):
        import read_owner
        page = "i keep my eyes on the notes every morning"
        self.assertFalse(read_owner._covered("yes", page))
        self.assertFalse(read_owner._covered("no", page))

    def test_whole_phrase_on_the_page_is_covered(self):
        import read_owner
        page = "i drink ice water and skip breakfast."
        self.assertTrue(read_owner._covered("ice water and skip breakfast", page))
        self.assertFalse(read_owner._covered("ice water and skip breakfasts", page))

