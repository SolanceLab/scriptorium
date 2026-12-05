# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""The API spend stop, with cost worked out from the token usage each mocked response reports."""

import contextlib
import io
import json
import os
import re
from unittest.mock import patch

from test_one_read import thread, turn
from test_owner_filter import ModelFixture, write_json

import import_captures as importer
import one_read
import write_notes as wn


SENT, RECEIVED = 100_000, 5_000


class ApiSpend(ModelFixture):
    def setUp(self):
        super().setUp()
        self.quotes = {f"u{i}": f"I finished project {i}." for i in range(4)}
        self.chat(self.quotes)
        overhead = one_read.run(self.root, self.out, model_cmd=self.model_cmd,
                                dry_run=True)["chats"][0]["estimated_input_tokens"] * 4
        self.chat({lid: text + " " + "x" * 14_000 for lid, text in self.quotes.items()})
        self.sent_ids = []
        self.key = "dummy-test-credential"
        for mock in (patch.object(wn, "MAX_PIECE_CHARS", overhead + 16_500),
                     patch.object(wn.request, "urlopen", side_effect=self.response),
                     patch.dict(os.environ, {"ANTHROPIC_API_KEY": self.key, "MEMORY_WRITER_CMD": ""})):
            mock.start()
            self.addCleanup(mock.stop)
        os.environ.pop("MEMORY_WRITER_CMD", None)

    def chat(self, texts):
        write_json(self.export, [{"uuid": "chat", "name": "A chat",
                                  "chat_messages": [turn(lid, text) for lid, text in texts.items()]}])

    def response(self, request, *, timeout):
        prompt = json.loads(request.data)["messages"][0]["content"]
        ids = list(json.loads(re.search(r"^Note line ids and local days: (.+)$", prompt, re.M)[1]))
        self.sent_ids.append(ids)
        answer = {"note": [thread(lid, self.quotes[lid]) for lid in ids], "owner": {"facts": []}}
        return io.BytesIO(json.dumps({
            "model": wn.DEFAULT_API_MODEL, "usage": {"input_tokens": SENT, "output_tokens": RECEIVED},
            "stop_reason": "end_turn", "content": [{"type": "text", "text": json.dumps(answer)}],
        }).encode())

    def read(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = one_read.main(["--root", str(self.root), "--out", str(self.out), "--api", *args])
        self.assertEqual(result, 0, output.getvalue())
        return output.getvalue()

    def test_cap_uses_reported_usage_and_the_next_run_continues(self):
        input_rate, output_rate = wn.API_PRICES[wn.DEFAULT_API_MODEL]
        cost = (SENT * input_rate + RECEIVED * output_rate) / 1_000_000
        checkpoint = self.root / importer.STATE_DIR / "claude-chat.one-read.json"

        # Room for one call at the reported cost, but not for a second.
        output = self.read("--max-usd", str(cost * 1.5))
        self.assertEqual(self.sent_ids, [["u0"]])
        self.assertIn(f"spent USD {cost:.6f}", output)
        self.assertIn("next call would exceed the limit", output)
        self.assertTrue(checkpoint.exists())

        self.read()
        self.assertEqual(self.sent_ids, [["u0"], ["u1"], ["u2"], ["u3"]])
        note = json.loads((self.root / "notes" / importer.notes_name("claude", "chat")).read_text())
        self.assertEqual([lid for row in note["memories"] for lid in row["source_line_ids"]], list(self.quotes))
        self.assertFalse(checkpoint.exists())
