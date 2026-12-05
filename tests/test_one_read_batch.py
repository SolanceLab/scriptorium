# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Batch mode of the one-read CLI against a fake Anthropic HTTP layer."""

import contextlib
import hashlib
import io
import json
import os
import re
import sys
from unittest.mock import patch

from test_one_read import fact, thread, turn
from test_owner_filter import ModelFixture, write_json

import batch_api
import import_captures as importer
import one_read
import roster
import user_info
import write_notes as wn


KEY = "dummy-test-credential"
SENT, RECEIVED = 1000, 200


class FakeApi:
    """Messages, batch create, batch status and batch results."""

    def __init__(self, answer):
        self.answer = answer
        self.batches = {}
        self.messages = []
        self.ended = True
        self.errors = {}          # first note id of a request -> result type to return instead
        self.requests = []

    def message(self, params):
        return {"model": params["model"], "usage": {"input_tokens": SENT, "output_tokens": RECEIVED},
                "stop_reason": "end_turn",
                "content": [{"type": "text", "text": json.dumps(self.answer(params["messages"][0]["content"]))}]}

    def __call__(self, request, *, timeout):
        self.requests.append(request)
        url = request.full_url
        if url.endswith("/v1/messages"):
            params = json.loads(request.data)
            self.messages.append(params)
            return io.BytesIO(json.dumps(self.message(params)).encode())
        if url == batch_api.URL:
            batch_id = f"msgbatch_{len(self.batches) + 1}"
            self.batches[batch_id] = json.loads(request.data)["requests"]
            return io.BytesIO(json.dumps({"id": batch_id}).encode())
        batch_id = url.removeprefix(batch_api.URL + "/").split("/")[0]
        if not url.endswith("/results"):
            return io.BytesIO(json.dumps({
                "processing_status": "ended" if self.ended else "in_progress",
                "request_counts": {"processing": 0 if self.ended else len(self.batches[batch_id])},
                "results_url": f"{batch_api.URL}/{batch_id}/results" if self.ended else None,
            }).encode())
        rows = []
        for item in reversed(self.batches[batch_id]):       # results come in any order
            ids = cited(item["params"]["messages"][0]["content"])
            kind = self.errors.get(ids[0] if ids else None)
            result = {"type": kind} if kind else {"type": "succeeded", "message": self.message(item["params"])}
            rows.append(json.dumps({"custom_id": item["custom_id"], "result": result}))
        return io.BytesIO("\n".join(rows).encode())


def cited(prompt):
    found = re.search(r"^Note line ids and local days: (.+)$", prompt, re.M)
    return list(json.loads(found[1])) if found else []


class Batch(ModelFixture):
    def setUp(self):
        super().setUp()
        self.cards = self.root / "cards"
        self.cards.mkdir()
        write_json(self.cards / "person-jules.json", {"title": "Jules", "kind": "person"})
        self.quotes = {f"u{i}": f"I told Jules about project {i}." for i in range(4)}
        self.people_quotes = {f"u{i}": f"Jules enjoys project {i}." for i in range(4)}
        self.turns = [turn(lid, f"{text} {self.people_quotes[lid]}") for lid, text in self.quotes.items()]
        self.chat(self.turns)
        for mock in (patch.dict(os.environ, {"ANTHROPIC_API_KEY": KEY, "MEMORY_WRITER_CMD": ""}),):
            mock.start()
            self.addCleanup(mock.stop)
        os.environ.pop("MEMORY_WRITER_CMD", None)
        overhead = one_read.run(self.root, self.out, cards=self.cards, model_cmd=self.model_cmd,
                                dry_run=True)["chats"][0]["estimated_input_tokens"] * 4
        self.turns = [dict(msg, text=msg["text"] + " " + "x" * 14_000) for msg in self.turns]
        self.chat(self.turns)
        self.api = FakeApi(self.answer_for)
        for mock in (patch.object(wn, "MAX_PIECE_CHARS", overhead + 16_500),
                     patch.object(wn.request, "urlopen", side_effect=self.api)):
            mock.start()
            self.addCleanup(mock.stop)

    def chat(self, turns):
        write_json(self.export, [{"uuid": "chat", "name": "A chat", "chat_messages": turns}])

    def answer_for(self, prompt):
        ids = cited(prompt)
        return {
            "note": [thread(lid, self.quotes[lid]) for lid in ids],
            "owner": {"facts": [fact(lid, f"Owner detail {lid}", self.quotes[lid]) for lid in ids]
                      + [fact(ids[0], "Invented", "never said")]},
            "people": {"facts": [fact(lid, f"Enjoys project {lid}", self.people_quotes[lid], person_id="jules")
                                 for lid in ids]},
        }

    def cli(self, *args, code=0, cards=True, stream=None):
        output = stream or io.StringIO()
        argv = ["--root", str(self.root), "--out", str(self.out), "--api", *args]
        if cards:
            argv += ["--cards", str(self.cards)]
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = one_read.main(argv)
        self.assertEqual(result, code, output.getvalue())
        return output.getvalue()

    def submit(self, *args, **options):
        return self.cli("--batch", "--submit", *args, **options)

    def collect(self, *args, **options):
        return self.cli("--batch", "--collect", *args, **options)

    def manifest(self, number=1):
        return json.loads((self.out / "batches" / f"msgbatch_{number}.json").read_text())

    def sent_ids(self, number):
        return [cited(item["params"]["messages"][0]["content"]) for item in self.api.batches[f"msgbatch_{number}"]]

    def note(self):
        return json.loads((self.root / "notes" / importer.notes_name("claude", "chat")).read_text())

    def checkpoint(self):
        return self.root / importer.STATE_DIR / "claude-chat.one-read.json"

    def saved(self):
        """Everything saved outside the batch manifests, lock files aside."""
        return {str(path.relative_to(self.root)): path.read_bytes() for path in self.root.rglob("*")
                if path.is_file() and "batches" not in path.parts and "lock" not in path.name}

    def test_submit_writes_manifest_before_the_id_and_sends_the_same_params(self):
        case, seen = self, []

        class Watch(io.StringIO):
            def write(self, text):
                if "msgbatch_1" in text:
                    seen.append((case.out / "batches/msgbatch_1.json").exists())
                return super().write(text)

        before = self.saved()
        output = self.submit(stream=Watch())
        self.assertEqual(seen[0], True)
        self.assertRegex(output, r"Submitted batch msgbatch_1 · requests 4 · estimated cost USD \d")
        self.assertEqual(self.saved(), before)
        batch = self.api.batches["msgbatch_1"]
        manifest = self.manifest()
        self.assertFalse(manifest["collected"])
        self.assertEqual({item["custom_id"] for item in batch}, set(manifest["requests"]))
        for number, item in enumerate(batch, 1):
            self.assertRegex(item["custom_id"], r"\A[a-zA-Z0-9_-]{1,64}\Z")
            entry = manifest["requests"][item["custom_id"]]
            self.assertEqual((entry["site"], entry["chat"], entry["piece"]), ("claude", "chat", number))
            prompt = item["params"]["messages"][0]["content"]
            self.assertEqual(entry["prompt_sha256"], hashlib.sha256(prompt.encode()).hexdigest())
            self.assertEqual([row[0] for row in entry["note"]], cited(prompt))
        request = self.api.requests[-1]
        self.assertEqual(request.get_header("X-api-key"), KEY)
        for path in self.out.rglob("*.json"):
            self.assertNotIn(KEY, path.read_text())
        # The synchronous run over the same, still unread chat sends exactly these bodies.
        self.cli()
        self.assertEqual(self.api.messages, [item["params"] for item in batch])

    def test_unfinished_batch_saves_nothing(self):
        self.submit()
        before, manifest = self.saved(), self.manifest()
        self.api.ended = False
        output = self.collect()
        self.assertIn("in_progress · processing 4 · nothing saved yet", output)
        self.assertEqual(self.saved(), before)
        self.assertEqual(self.manifest(), manifest)

    def test_collect_saves_all_outputs_in_piece_order_once(self):
        self.submit()
        output = self.collect()
        self.assertIn("requests 4 · succeeded 4 · failed 0 · input tokens 4000 · output tokens 800", output)
        note = self.note()
        self.assertEqual([row["source_line_ids"] for row in note["memories"]], [[lid] for lid in self.quotes])
        self.assertEqual([call["piece"] for call in note["calls"]], [1, 2, 3, 4])
        rates = wn.API_PRICES[wn.DEFAULT_API_MODEL]
        cost = (SENT * rates[0] + RECEIVED * rates[1]) / 2_000_000
        self.assertEqual([call["total_cost_usd"] for call in note["calls"]], [cost] * 4)
        self.assertEqual((note["writer"]["transport"], note["writer"]["model"]),
                         ("anthropic_api", wn.DEFAULT_API_MODEL))
        # The invented quotes were refused by the same checks as a synchronous run.
        self.assertEqual({row["fact"] for row in user_info.read(self.out)["facts"]},
                         {f"Owner detail {lid}" for lid in self.quotes})
        people = json.loads((self.out / "facts/jules.json").read_text())
        self.assertEqual([row["message_ids"] for row in people], [[lid] for lid in self.quotes])
        self.assertTrue(roster.load_people_read(self.out))
        self.assertFalse(self.checkpoint().exists())
        manifest = self.manifest()
        self.assertTrue(manifest["collected"])
        self.assertEqual(manifest["totals"]["succeeded"], 4)
        self.assertAlmostEqual(manifest["totals"]["cost_usd"], cost * 4)
        before, calls = self.saved(), len(self.api.requests)
        self.assertIn("No batch waiting", self.collect())
        self.assertIn("Nothing submitted", self.submit())
        self.assertEqual(self.saved(), before)
        self.assertEqual(len(self.api.requests), calls)

    def test_failed_requests_are_resent_and_succeeded_ones_are_not(self):
        self.submit()
        self.api.errors = {"u1": "errored", "u2": "expired"}
        output = self.collect(code=1)
        self.assertIn("claude:chat · piece 2 · errored", output)
        self.assertIn("claude:chat · piece 3 · expired", output)
        self.assertIn("succeeded 2 · failed 2", output)
        self.assertTrue(self.checkpoint().exists())
        self.assertFalse((self.root / "notes" / importer.notes_name("claude", "chat")).exists())
        self.api.errors = {}
        self.submit()
        self.assertEqual(self.sent_ids(2), [["u1"], ["u2"]])
        self.collect()
        self.assertEqual({row["source_line_ids"][0] for row in self.note()["memories"]}, set(self.quotes))
        self.assertEqual(len(self.note()["memories"]), 4)
        self.assertEqual(len(user_info.read(self.out)["facts"]), 4)
        self.assertEqual(len(json.loads((self.out / "facts/jules.json").read_text())), 4)
        self.assertFalse(self.checkpoint().exists())
        self.assertIn("Nothing submitted", self.submit())

    def test_waiting_pieces_are_not_resubmitted_and_new_messages_are(self):
        self.submit()
        output = self.submit()
        self.assertIn("Nothing submitted", output)
        self.assertIn("not sent again) · requests 4", output)
        self.assertEqual(len(self.api.batches), 1)
        self.quotes["u4"] = "I told Jules about project 4."
        self.people_quotes["u4"] = "Jules enjoys project 4."
        self.turns.append(turn("u4", f'{self.quotes["u4"]} {self.people_quotes["u4"]}'))
        self.chat(self.turns)
        self.submit()
        self.assertEqual(self.sent_ids(2), [["u4"]])
        self.collect()
        self.assertEqual([row["source_line_ids"][0] for row in self.note()["memories"]], list(self.quotes))
        self.assertTrue(self.manifest(1)["collected"] and self.manifest(2)["collected"])
        self.assertFalse(self.checkpoint().exists())

    def test_max_usd_limits_what_is_submitted_and_the_next_wave_follows(self):
        dry = self.cli("--batch", "--dry-run")
        total = float(re.search(r"estimated cost USD ([\d.]+)", dry)[1])
        self.assertIn("Batch estimate · requests 4", dry)
        self.assertIn("Total pieces 4", dry)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.api.requests, [])
        limit = str(total * 0.6)
        self.assertIn("requests 2", self.cli("--batch", "--dry-run", "--max-usd", limit))
        output = self.submit("--max-usd", limit)
        self.assertIn("Held back by --max-usd · requests 2", output)
        self.assertEqual(self.sent_ids(1), [["u0"], ["u1"]])
        self.assertLessEqual(self.manifest()["estimated_cost_usd"], float(limit))
        self.submit()
        self.assertEqual(self.sent_ids(2), [["u2"], ["u3"]])
        prompt = self.api.batches["msgbatch_2"][0]["params"]["messages"][0]["content"]
        self.assertIn("Session: A chat (part 3 of 4)", prompt)
        self.collect("--batch-id", "msgbatch_1")
        self.assertTrue(self.checkpoint().exists())
        self.assertFalse(self.manifest(2)["collected"])
        self.collect()
        self.assertEqual([row["source_line_ids"][0] for row in self.note()["memories"]], list(self.quotes))
        self.assertFalse(self.checkpoint().exists())

    def test_one_piece_chat_gets_the_same_note_shape(self):
        self.chat([turn("u0", f'{self.quotes["u0"]} {self.people_quotes["u0"]}')])
        self.submit()
        self.collect()
        note = self.note()
        self.assertNotIn("pieces", note)
        self.assertNotIn("piece", note["calls"][0])
        self.assertEqual(len(note["memories"]), 1)
        self.assertFalse(self.checkpoint().exists())

    def test_local_failure_keeps_the_batch_for_a_free_second_collect(self):
        self.submit()
        self.out.mkdir(exist_ok=True)
        broken = self.out / "you.json"
        broken.write_text("broken notebook", encoding="utf-8")
        output = self.collect(code=1)
        self.assertIn("owner: RosterError", output)
        self.assertIn("not marked collected", output)
        self.assertFalse(self.manifest()["collected"])
        broken.unlink()
        self.collect()
        self.assertTrue(self.manifest()["collected"])
        self.assertEqual(len(user_info.read(self.out)["facts"]), 4)
        self.assertEqual(len(self.note()["memories"]), 4)
        self.assertEqual(len(self.api.batches), 1)

    def test_collect_needs_the_cards_folder_for_people(self):
        self.submit()
        self.assertIn("--cards", self.collect(code=1, cards=False))
        self.assertFalse(self.manifest()["collected"])

    def test_requests_split_into_batches(self):
        with patch.object(batch_api, "MAX_REQUESTS", 3):
            output = self.submit()
        self.assertIn("msgbatch_1 · requests 3", output)
        self.assertIn("msgbatch_2 · requests 1", output)
        self.assertEqual(len(self.manifest(1)["requests"]), 3)
        self.assertEqual(len(self.manifest(2)["requests"]), 1)
        self.collect()
        self.assertEqual([row["source_line_ids"][0] for row in self.note()["memories"]], list(self.quotes))

    def test_split_limits(self):
        self.assertEqual(batch_api.MAX_REQUESTS, 100_000)
        self.assertEqual([len(group) for group in batch_api.split([{}] * 100_001)], [100_000, 1])
        item = {"text": "x" * 100}
        with patch.object(batch_api, "MAX_BYTES", 250):
            self.assertEqual([len(group) for group in batch_api.split([item] * 3)], [2, 1])

    def test_results_address_must_be_the_api_host(self):
        with self.assertRaises(wn.ApiCallError):
            batch_api.results("https://example.com/results", KEY, 1)
        self.assertEqual(self.api.requests, [])

    def test_batch_flags(self):
        for args in (["--batch"], ["--submit"], ["--batch", "--submit", "--batch-id", "x"],
                     ["--batch", "--collect", "--dry-run"]):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.cli(*args)
