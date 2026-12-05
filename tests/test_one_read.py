# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Exercise the combined CLI and both existing runners with a fake model."""

import contextlib
import io
import json
from unittest.mock import patch

from test_owner_filter import ModelFixture, write_json

import import_captures as importer
import nightly
import one_read
import roster
import user_info
import write_notes


DAY = "2026-01-01T10:05:00Z"
LATER = "2026-01-03T10:05:00Z"


def turn(lid, text, *, sender="human", stamp=DAY):
    return {"uuid": lid, "sender": sender, "text": text, "created_at": stamp}


def thread(lid, quote, date=DAY[:10]):
    return {"topic": "Family", "excerpt": quote, "summary": "The user shares a detail.",
            "source_line_ids": [lid], "source_session_date": date}


def fact(lid, text, quote, **fields):
    return {"message_id": lid, "fact": text, "quote": quote, **fields}


class CombinedRead(ModelFixture):
    def setUp(self):
        super().setUp()
        self.notes = self.root / "notes"
        self.cards = self.root / "cards"
        self.cards.mkdir()
        write_json(self.cards / "person-jules.json", {
            "title": "Jules", "kind": "person", "ids": ["private-account-id"],
            "links": [{"name": "Sam", "relation": "friend", "id": "private-link-id"}],
            "fields": {"accounts": [{"platform": "forum", "handle": "jules", "id": "private-handle-id"}]},
        })
        self.turns = [
            turn("u1", "I have two kids."),
            turn("a1", "Tell me more about the coffee.", sender="assistant"),
            turn("u2", "aku suka kopi"),
            turn("u3", "yes ok"),
            turn("u4", "Jules takes pottery lessons.", stamp=LATER),
        ]
        self.chat()
        self.combined = {
            "note": [thread("u1", "I have two kids."), thread("u4", "Jules takes pottery lessons.")],
            "owner": {"facts": [fact("u1", "Has two kids.", "I have two kids.", section="about")]},
            "people": {"facts": [fact("u4", "Takes pottery lessons.", "Jules takes pottery lessons.",
                                      person_id="jules")]},
        }
        self.respond(self.combined)

    def chat(self, turns=None):
        write_json(self.export, [{"uuid": "chat", "name": "A chat",
                                  "chat_messages": self.turns if turns is None else turns}])

    def respond(self, answer):
        write_json(self.answer, answer)

    def read(self, *args, code=0):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = one_read.main(["--root", str(self.root), "--out", str(self.out), "--cards", str(self.cards),
                                    "--model-cmd", self.model_cmd, *args])
        self.assertEqual(result, code, output.getvalue())
        return output.getvalue()

    def note_path(self):
        return self.notes / importer.notes_name("claude", "chat")

    def note(self):
        return json.loads(self.note_path().read_text())

    def save_empty_note(self, name):
        self.notes.mkdir(exist_ok=True)
        path = self.notes / name
        raw = b'{ "memories": [] }\n'
        path.write_bytes(raw)
        return path, raw

    def outputs(self):
        return {p.relative_to(self.root): p.read_bytes()
                for folder in (self.out, self.notes, self.root / importer.STATE_DIR)
                for p in folder.rglob("*") if p.is_file()}

    def test_one_call_writes_all_shapes_and_rerun_does_nothing(self):
        line = self.read()
        self.assertIn("parts note, owner, people", line)
        prompt, = self.calls()
        self.assertEqual(prompt.count("I have two kids."), 1)
        self.assertEqual(prompt.count("Jules takes pottery lessons."), 1)
        self.assertNotIn("private-account-id", prompt)
        self.assertNotIn("private-link-id", prompt)
        self.assertNotIn("private-handle-id", prompt)
        note = self.note()
        self.assertEqual((note["conversation_id"], len(note["calls"]), len(note["batches"])), ("chat", 1, 1))
        self.assertIn("writer", note)
        self.assertEqual([t["source_session_date"] for t in note["memories"]], [DAY[:10], LATER[:10]])
        owner, = user_info.read(self.out)["facts"]
        self.assertEqual((owner["source"]["message_id"], owner["quote"]), ("u1", "I have two kids."))
        person, = json.loads((self.out / "facts/jules.json").read_text())
        self.assertEqual((person["message_ids"], person["said_on"]), (["u4"], LATER[:10]))
        before = self.outputs()
        self.assertIn("parts none", self.read())
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.outputs(), before)

    def test_two_chats_two_calls(self):
        write_json(self.export, [{"uuid": cid, "chat_messages": [turn(cid + "-line", "Some words.")]}
                                 for cid in ("first", "second")])
        self.respond({"note": []})
        self.assertIn("Total calls 2", self.read())
        self.assertEqual(len(self.calls()), 2)

    def test_owner_needs_an_exact_quote_from_an_eligible_owner_turn(self):
        self.combined["owner"]["facts"] += [
            fact("u2", "Invented quote.", "aku suka teh"),
            fact("u3", "Filtered.", "yes ok"),
            fact("a1", "From assistant.", "Tell me more"),
        ]
        self.respond(self.combined)
        self.read()
        self.assertEqual([f["fact"] for f in user_info.read(self.out)["facts"]], ["Has two kids."])

    def test_people_rejects_wrong_line_and_unknown_card(self):
        self.combined["people"]["facts"] = [
            fact("u1", "Has two kids.", "I have two kids.", person_id="jules"),
            fact("u4", "Takes pottery lessons.", "Jules takes pottery lessons.", person_id="unknown"),
        ]
        self.respond(self.combined)
        self.read()
        self.assertFalse((self.out / "facts/jules.json").exists())
        rejects = [json.loads(row) for row in (self.out / "rejected.jsonl").read_text().splitlines()]
        self.assertEqual([row["source"] for row in rejects], ["engine", "engine"])
        self.assertEqual({row["item"]["person_id"] for row in rejects}, {"jules", "unknown"})
        self.assertTrue(all(row["reason"] == row["item"]["why"] for row in rejects))
        before = self.outputs()
        self.read()
        self.assertEqual(self.outputs(), before)

    def test_already_noted_either_name_with_no_filtered_text_in_prompt(self):
        for name in ("claude-chat.json", "chat.json"):
            with self.subTest(name=name):
                path, raw = self.save_empty_note(name)
                out = self.root / ("out-" + name)
                self.read("--out", str(out))
                prompt = self.calls()[-1]
                self.assertNotIn("Memory writer", prompt)
                self.assertNotIn("yes ok", prompt)
                self.assertIn("Tell me more about the coffee.", prompt)
                self.assertEqual(path.read_bytes(), raw)
                path.unlink()
        self.assertEqual(len(self.calls()), 2)

    def test_no_part_means_no_call(self):
        self.save_empty_note("chat.json")
        self.chat([turn("u", "yes ok")])
        self.assertIn("parts none", self.read())
        self.assertEqual(self.calls(), [])
        self.assertTrue(user_info.read(self.out)["processed"])

    def test_dry_run_prints_counts_and_creates_nothing(self):
        before = {p.relative_to(self.root): p.stat().st_mtime_ns for p in self.root.rglob("*")}
        result = self.read("--dry-run", "--chat", "claude:chat", "--limit", "1")
        self.assertIn("claude:chat · parts note, owner, people · sent 5 · owner-eligible 2", result)
        self.assertIn("people-matched 1 · skipped_no_first_person 2", result)
        self.assertRegex(result, r"Total calls \(estimated\) 1 · estimated input tokens [1-9]\d* \(input only\)")
        self.assertEqual(self.calls(), [])
        self.assertEqual({p.relative_to(self.root): p.stat().st_mtime_ns for p in self.root.rglob("*")}, before)

    def test_unreadable_answer_leaves_every_part_pending(self):
        self.answer.write_text("private error text", encoding="utf-8")
        output = self.read(code=1)
        self.assertIn("JSONDecodeError", output)
        self.assertNotIn("private error text", output)
        self.assertFalse(self.note_path().exists())
        self.assertEqual(user_info.read(self.out)["processed"], [])
        self.assertEqual(roster.load_people_read(self.out), set())
        self.respond(self.combined)
        self.assertIn("parts note, owner, people", self.read())

    def test_part_failure_leaves_only_that_part_pending(self):
        self.respond(dict(self.combined, owner={"facts": None}))
        self.assertIn("owner: ValueError", self.read(code=1))
        self.assertTrue(self.note_path().exists())
        self.assertTrue(roster.load_people_read(self.out))
        self.respond(self.combined)
        self.assertIn("parts owner ·", self.read())
        self.assertEqual(len(user_info.read(self.out)["facts"]), 1)

    def test_importer_and_nightly_share_the_checkpoints(self):
        self.read()
        report = importer.import_root(self.root, self.notes, lambda _: self.fail("unexpected note write"))
        self.assertEqual(report, {"written": 0, "nothing new": 1, "conflict": [], "error": []})
        self.nightly("--export", str(self.export), "--cards", str(self.cards))
        self.assertEqual(len(self.calls()), 1)
        cursor = json.loads((self.out / "cursor.json").read_text())
        self.assertEqual((cursor["last_said_at"], cursor["last_ids"]), (LATER, ["u4"]))

    def test_nightly_cursor_applies_to_export_but_not_capture_only(self):
        self.save_empty_note("chat.json")
        self.out.mkdir()
        write_json(self.out / "cursor.json", {"last_said_at": LATER, "last_ids": ["u4"]})
        self.assertIn("parts owner ·", self.read())
        write_json(self.root / "capture-claude-extra.json", {
            "schema_version": 1, "site": "claude", "conversation_id": "extra", "title": "Extra",
            "exported_at": DAY, "complete": True, "branch": ["other"],
            "messages": [{"id": "other", "text": "Jules likes gardening.", "role": "user", "created_at": DAY}],
        })
        self.respond({"note": [], "people": {"facts": []}})
        self.assertIn("claude:extra · parts note, people", self.read())

    def test_export_alias_of_capture_keeps_nightly_from_reading_again(self):
        write_json(self.root / "capture-claude-chat.json", {
            "schema_version": 1, "site": "claude", "conversation_id": "chat", "title": "A chat",
            "exported_at": DAY, "complete": True, "branch": ["browser-" + m["uuid"] for m in self.turns],
            "messages": [{"id": "browser-" + m["uuid"], "text": m["text"],
                          "role": "user" if m["sender"] == "human" else "assistant", "created_at": m["created_at"]}
                         for m in self.turns],
        })
        self.respond({"note": [], "owner": {"facts": []}, "people": {"facts": [
            fact("browser-u4", "Takes pottery lessons.", "Jules takes pottery lessons.", person_id="jules")
        ]}})
        self.read()
        self.assertEqual(self.calls()[0].count("Jules takes pottery lessons."), 1)
        self.nightly("--export", str(self.export), "--cards", str(self.cards))
        self.assertEqual(len(self.calls()), 1)

    def test_later_export_alias_is_checkpointed_without_a_call(self):
        capture_messages = [{"id": "browser-" + m["uuid"], "text": m["text"],
                             "role": "user" if m["sender"] == "human" else "assistant", "created_at": m["created_at"]}
                            for m in self.turns]
        write_json(self.root / "capture-claude-chat.json", {
            "schema_version": 1, "site": "claude", "conversation_id": "chat", "title": "A chat",
            "exported_at": DAY, "complete": True, "branch": [m["id"] for m in capture_messages],
            "messages": capture_messages,
        })
        self.export.unlink()
        self.respond({"note": [], "owner": {"facts": []}, "people": {"facts": []}})
        self.read()
        self.chat()
        self.assertIn("parts none", self.read())
        self.nightly("--export", str(self.export), "--cards", str(self.cards))
        self.assertEqual(len(self.calls()), 1)

    def test_unreadable_notebook_does_not_hold_other_parts(self):
        self.out.mkdir()
        broken = self.out / "you.json"
        broken.write_text("broken notebook", encoding="utf-8")
        output = self.read(code=1)
        self.assertIn("parts note, people", output)
        self.assertIn("owner: RosterError", output)
        self.assertTrue(self.note_path().exists())
        self.assertTrue(roster.load_people_read(self.out))
        self.assertEqual(broken.read_text(), "broken notebook")

    def test_unreadable_ledger_does_not_hold_other_parts(self):
        self.out.mkdir()
        broken = self.out / roster.PEOPLE_READ_FILE
        broken.write_text("broken ledger", encoding="utf-8")
        output = self.read(code=1)
        self.assertIn("parts note, owner", output)
        self.assertIn("people: RosterError", output)
        self.assertTrue(self.note_path().exists())
        self.assertTrue(user_info.read(self.out)["facts"])
        self.assertEqual(broken.read_text(), "broken ledger")

    def test_bad_note_is_reported_and_another_chat_still_runs(self):
        self.notes.mkdir()
        bad = self.notes / "claude-bad.json"
        write_json(bad, {"memories": [], "error": "private detail"})
        raw = bad.read_bytes()
        write_json(self.export, [
            {"uuid": "bad", "name": "Bad chat", "chat_messages": [turn("other", "yes ok")]},
            {"uuid": "chat", "name": "Good chat", "chat_messages": self.turns},
        ])
        output = self.read(code=1)
        self.assertIn("claude:bad · note: ValueError", output)
        self.assertNotIn("private detail", output)
        self.assertEqual(bad.read_bytes(), raw)
        self.assertTrue(self.note_path().exists())
        self.assertEqual(len(self.calls()), 1)

    def test_extra_owner_message_is_never_a_note_line(self):
        write_json(self.root / "capture-claude-chat.json", {
            "schema_version": 1, "site": "claude", "conversation_id": "chat", "title": "A chat",
            "exported_at": DAY, "complete": True, "branch": ["browser-owner"],
            "messages": [{"id": "browser-owner", "text": "I grow roses.", "role": "user", "created_at": DAY}],
        })
        self.respond(dict(self.combined, note=[thread("browser-owner", "I grow roses.")], owner={"facts": [
            fact("browser-owner", "Grows roses.", "I grow roses.")
        ]}))
        self.read()
        self.assertEqual(self.note()["memories"], [])
        self.assertIn("not in this session", self.note()["rejected"][0]["reason"])
        self.assertEqual(user_info.read(self.out)["facts"][0]["quote"], "I grow roses.")

    def test_oversized_is_not_sent(self):
        with patch.object(write_notes, "MAX_PIECE_CHARS", 150):
            dry = self.read("--dry-run", code=1)
            result = self.read(code=1)
        self.assertIn("too_long", dry)
        self.assertIn("Total calls (estimated) 0", dry)
        self.assertIn("too_long", result)
        self.assertEqual(self.calls(), [])
        self.assertFalse(self.note_path().exists())

    def test_quoted_fence_inside_json_is_preserved(self):
        quote = "I write ``` code."
        self.chat([turn("u1", quote)])
        self.answer.write_text("```json\n" + json.dumps({"note": [thread("u1", quote)], "owner": {
            "facts": [fact("u1", "Writes code.", quote)]
        }}) + "\n```", encoding="utf-8")
        self.read()
        self.assertEqual(self.note()["memories"][0]["excerpt"], quote)
        self.assertEqual(user_info.read(self.out)["facts"][0]["quote"], quote)
