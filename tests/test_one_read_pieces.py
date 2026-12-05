# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Cover the one-read CLI with split chats, a fake model and mocked API calls."""

import contextlib
import io
import json
import os
import re
from unittest.mock import patch

from test_one_read import DAY, fact, thread, turn
from test_owner_filter import ModelFixture, write_json

import found_in_chats
import import_captures as importer
import one_read
import read_owner
import roster
import user_info
import write_notes as wn


class PieceRead(ModelFixture):
    def setUp(self):
        super().setUp()
        self.cards = self.root / "cards"
        self.cards.mkdir()
        write_json(self.cards / "person-jules.json", {"title": "Jules", "kind": "person"})
        self.quotes = {f"u{i}": f"I told Jules about project {i}." for i in range(4)}
        # People rejects the owner's first-person sentences, so each turn also has one about Jules.
        self.people_quotes = {f"u{i}": f"Jules enjoys project {i}." for i in range(4)}
        self.turns = [turn(lid, f"{text} {self.people_quotes[lid]}") for lid, text in self.quotes.items()]
        self.chat(self.turns)
        overhead = one_read.run(self.root, self.out, cards=self.cards, model_cmd=self.model_cmd,
                                dry_run=True)["chats"][0]["estimated_input_tokens"] * 4
        self.limit = overhead + 16_500
        self.turns = [dict(msg, text=msg["text"] + " " + "x" * 14_000) for msg in self.turns]
        self.chat(self.turns)
        self.prompts = []
        self.fail_call = None
        self.cost = None
        self.invalid_context = False
        self.mocks = [
            patch.object(wn, "MAX_PIECE_CHARS", self.limit),
            patch.object(wn, "call_model", side_effect=self.model),
            patch.dict(os.environ, {"MEMORY_WRITER_CMD": ""}),
        ]
        for mock in self.mocks:
            mock.start()
            self.addCleanup(mock.stop)
        os.environ.pop("MEMORY_WRITER_CMD", None)

    def chat(self, turns):
        write_json(self.export, [{"uuid": "chat", "name": "A chat", "chat_messages": turns}])

    def read(self, *args, code=0, api=False):
        output = io.StringIO()
        transport = ["--api"] if api else ["--model-cmd", self.model_cmd]
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = one_read.main(["--root", str(self.root), "--out", str(self.out),
                                    "--cards", str(self.cards), *transport, *args])
        self.assertEqual(result, code, output.getvalue())
        return output.getvalue()

    def note(self):
        return json.loads((self.root / "notes" / importer.notes_name("claude", "chat")).read_text())

    def checkpoint(self):
        return self.root / importer.STATE_DIR / "claude-chat.one-read.json"

    def cite_ids(self, prompt):
        return json.loads(re.search(r"^Note line ids and local days: (.+)$", prompt, re.M)[1])

    def model(self, command, prompt, timeout):
        self.assertLessEqual(len(prompt), wn.MAX_PIECE_CHARS)
        self.prompts.append(prompt)
        if len(self.prompts) == self.fail_call:
            raise TimeoutError()
        lines = self.cite_ids(prompt)
        answer = {
            "note": [thread(lid, self.quotes[lid]) for lid in lines],
            "owner": {"facts": [fact(lid, f"Owner detail {lid}", self.quotes[lid]) for lid in lines]},
            "people": {"facts": [fact(lid, f"Enjoys project {lid}", self.people_quotes.get(lid, self.quotes[lid]),
                                      person_id="jules") for lid in lines]},
        }
        if self.invalid_context and "u1" in lines:
            quote = self.quotes["a0"]
            answer["note"].append(thread("a0", quote))
            answer["owner"]["facts"].append(fact("a0", "Context owner fact", quote))
            answer["people"]["facts"].append(fact("a0", "Context people fact", quote, person_id="jules"))
        result = json.dumps(answer)
        if self.cost is not None:
            return json.dumps({"type": "result", "result": result, "total_cost_usd": self.cost})
        return result

    def test_split_reads_whole_messages_once_and_merges_outputs(self):
        self.read()
        self.assertGreater(len(self.prompts), 1)
        self.assertEqual([lid for prompt in self.prompts for lid in self.cite_ids(prompt)], list(self.quotes))
        for msg in self.turns:
            self.assertEqual(sum(prompt.count(msg["text"]) for prompt in self.prompts), 1)
        note = self.note()
        self.assertEqual(sum(piece["lines"] for piece in note["pieces"]), len(self.turns))
        self.assertEqual([call["piece"] for call in note["calls"]], list(range(1, len(self.prompts) + 1)))
        self.assertEqual(len(note["memories"]), len(self.turns))
        self.assertEqual(len(user_info.read(self.out)["facts"]), len(self.turns))
        people = json.loads((self.out / "facts/jules.json").read_text())
        self.assertEqual({lid for row in people for lid in row["message_ids"]}, set(self.quotes))

    def test_boundary_context_is_visible_but_cannot_be_cited(self):
        self.quotes["a0"] = "Tell me about it."
        context = turn("a0", self.quotes["a0"] + " " + "y" * 2000, sender="assistant")
        self.chat([self.turns[0], context, *self.turns[1:]])
        self.invalid_context = True
        self.read()
        first = next(prompt for prompt in self.prompts if "a0" in self.cite_ids(prompt))
        reply = next(prompt for prompt in self.prompts if "u1" in self.cite_ids(prompt))
        self.assertNotEqual(first, reply)
        self.assertNotIn("a0", self.cite_ids(reply))
        self.assertLess(reply.index("[a0] agent:"), reply.index("[u1] user:"))
        self.assertIn('"u1": "a0"', reply)
        self.assertIn("not in this session", self.note()["rejected"][0]["reason"])
        self.assertNotIn("Context owner fact", {row["fact"] for row in user_info.read(self.out)["facts"]})
        people = json.loads((self.out / "facts/jules.json").read_text())
        self.assertNotIn("Context people fact", {row["fact"] for row in people})

    def test_resume_starts_at_failed_piece(self):
        self.fail_call = 2
        self.assertIn("TimeoutError", self.read(code=1))
        self.assertTrue(self.checkpoint().exists())
        before = self.snapshot()
        dry = self.read("--dry-run")
        self.assertIn("Total pieces 3", dry)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(self.prompts), 2)
        self.read()
        self.assertEqual(self.prompts[1], self.prompts[2])
        self.assertIn("Session: A chat (part 2 of 4)", self.prompts[2])
        self.assertEqual([lid for prompt in self.prompts[2:] for lid in self.cite_ids(prompt)], ["u1", "u2", "u3"])
        self.assertEqual(len(self.note()["memories"]), 4)
        self.assertFalse(self.checkpoint().exists())
        self.assertIn("Total calls 0", self.read())
        self.assertEqual(len(self.prompts), 5)

    def test_commit_retry_uses_checkpoint_without_calls(self):
        with patch.object(importer, "import_conversation", return_value=("error", "test failure")):
            self.assertIn("note: error", self.read(code=1))
        self.assertTrue(self.checkpoint().exists())
        self.assertIn("Total calls 0", self.read())
        self.assertEqual(len(self.prompts), 4)
        self.assertFalse(self.checkpoint().exists())
        self.assertEqual(len(self.note()["memories"]), 4)

    def test_oversize_is_not_sent_or_checkpointed(self):
        self.turns[1]["text"] += " oversized " + "z" * self.limit
        self.chat(self.turns)
        output = self.read(code=1)
        self.assertIn("too_long", output)
        self.assertIn("Total calls 3", output)
        self.assertEqual([lid for prompt in self.prompts for lid in self.cite_ids(prompt)], ["u0", "u2", "u3"])
        self.assertTrue(all("oversized" not in prompt for prompt in self.prompts))
        state = json.loads((self.root / importer.STATE_DIR / "claude-chat.state.json").read_text())
        self.assertEqual({msg["id"] for msg in state["processed"]}, {"u0", "u2", "u3"})
        found, _ = importer.find_sources(self.root)
        owner_msgs = read_owner.file_messages(found)
        skipped = next(msg for msg in owner_msgs if msg["id"] == "u1")
        self.assertTrue(set(skipped["message_keys"]).isdisjoint(user_info.read(self.out)["processed"]))
        ledger = roster.load_people_read(self.out)
        key = roster.people_read_key("jules", {"id": "u1", "text": self.turns[1]["text"][:found_in_chats.MAX_TEXT]})
        self.assertNotIn(key, ledger)

    def test_api_and_default_system_prompts(self):
        key = "dummy-test-credential"
        self.chat([turn("u0", self.quotes["u0"])])
        record = {
            "model": wn.DEFAULT_API_MODEL, "usage": {"input_tokens": 20, "output_tokens": 10},
            "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps({
                "note": [dict(thread("u0", self.quotes["u0"]), summary=key)],
                "owner": {"facts": []}, "people": {"facts": []},
            })}],
        }

        def response(request, *, timeout):
            return io.BytesIO(json.dumps(record).encode())

        with patch.object(wn.request, "urlopen", side_effect=response) as urlopen, \
             patch.dict(os.environ, {"ANTHROPIC_API_KEY": key}):
            self.read(api=True)
            wn.call_api(wn.DEFAULT_API_MODEL, key, "prompt", 10)
        systems = [json.loads(call.args[0].data)["system"] for call in urlopen.call_args_list]
        self.assertEqual(systems, [one_read.SYSTEM, wn.SYSTEM_PROMPT])
        writer = self.note()["writer"]
        self.assertEqual((writer["transport"], writer["model"]), ("anthropic_api", wn.DEFAULT_API_MODEL))
        self.assertEqual(self.note()["memories"][0]["summary"], "<redacted>")
        for path in self.root.rglob("*"):
            if path.is_file():
                self.assertNotIn(key.encode(), path.read_bytes(), path.name)

    def test_spend_limit_and_unknown_cost(self):
        self.assertIn("Total calls 0", self.read("--max-usd", "0.01"))
        self.assertEqual(self.prompts, [])
        self.cost = 0.25
        output = self.read("--max-usd", "0.6")
        self.assertIn("Total calls 1", output)
        self.assertIn("spent USD 0.250000", output)
        self.assertTrue(self.checkpoint().exists())
        self.cost = None
        output = self.read("--max-usd", "10")
        self.assertIn("last call cost is unknown", output)
        self.assertIn("Total calls 1", output)
        self.assertEqual([list(self.cite_ids(prompt)) for prompt in self.prompts], [["u0"], ["u1"]])
        self.read()
        self.assertEqual([list(self.cite_ids(prompt)) for prompt in self.prompts],
                         [["u0"], ["u1"], ["u2"], ["u3"]])

    def snapshot(self):
        return {path.relative_to(self.root): (path.stat().st_mtime_ns, path.read_bytes() if path.is_file() else None)
                for path in self.root.rglob("*")}

    def test_dry_run_counts_the_pieces_without_writing(self):
        before = self.snapshot()
        dry = self.read("--dry-run")
        self.assertEqual(self.prompts, [])
        self.assertEqual(self.snapshot(), before)
        self.read()
        self.assertIn(f"Total pieces {len(self.prompts)}", dry)
        self.assertEqual(dry.count(" · piece "), len(self.prompts))
