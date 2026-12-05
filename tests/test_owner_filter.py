# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""The owner filter runs before batching and checkpoints skipped turns."""

import contextlib
import io
import json
import os
from pathlib import Path
import shlex
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import nightly
import read_owner
import user_info


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


class ModelFixture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "results"
        self.export = self.root / "conversations.json"
        self.log = self.root / "calls.jsonl"
        self.answer = self.root / "answer.txt"
        script = self.root / "model.py"
        script.write_text(
            "import json, pathlib, sys\n"
            "with pathlib.Path(sys.argv[1]).open('a', encoding='utf-8') as log:\n"
            "    print(json.dumps(sys.stdin.read()), file=log)\n"
            "print(pathlib.Path(sys.argv[2]).read_text(encoding='utf-8'))\n",
            encoding="utf-8",
        )
        self.model_cmd = shlex.join([sys.executable, str(script), str(self.log), str(self.answer)])
        env = patch.dict(os.environ, {"SCRIPTORIUM_FIRST_PERSON": "", "SCRIPTORIUM_NOTES_VIA": "login"})
        env.start()
        self.addCleanup(env.stop)

    def calls(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def nightly(self, *args):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            result = nightly.main(["--root", str(self.root), "--out", str(self.out),
                                   "--model-cmd", self.model_cmd, *args])
        self.assertEqual(result, 0, output.getvalue())
        return output.getvalue()


class OwnerFilter(ModelFixture):
    def setUp(self):
        super().setUp()
        self.answer.write_text('{"facts": []}', encoding="utf-8")
        self.messages = ["yes ok", "I have two kids", "aku suka kopi", "ski and army"]
        write_json(self.export, [{"uuid": "chat", "name": "A chat", "chat_messages": [
            {"uuid": f"m{i}", "sender": "human", "text": text,
             "created_at": "2026-01-01T10:05:00Z" if i else None}
            for i, text in enumerate(self.messages)
        ]}])

    def sent(self):
        data = json.loads(self.calls()[-1].split("\n\n", 1)[1])
        return [msg["owner_text"] for msg in data["messages"]]

    def test_default_words(self):
        words = read_owner.first_person_words()
        self.assertTrue(read_owner.has_first_person("I’m HERE.", words))
        self.assertTrue(read_owner.has_first_person("AKU", words))
        self.assertTrue(read_owner.has_first_person("(I'll go)", words))
        self.assertFalse(read_owner.has_first_person("ski and army", words))
        self.assertFalse(read_owner.has_first_person("yes ok", words))
        self.assertFalse(read_owner.has_first_person("main-main", words))

    def test_skip_and_checkpoint(self):
        line = self.nightly()
        self.assertIn("2 skipped (no first-person word)", line)
        self.assertEqual(self.sent(), self.messages[1:3])
        status = json.loads((self.out / "you-status.json").read_text())
        self.assertEqual((status["skipped_no_first_person"], status["undated"], status["waiting"]), (2, 0, 0))
        messages = list(read_owner.inputs(self.root, None, None, {}, []))
        self.assertTrue(set(messages[0]["message_keys"]) <= set(user_info.read(self.out)["processed"]))
        self.assertNotIn("skipped", self.nightly("--no-first-person-filter"))
        self.assertEqual(len(self.calls()), 1)

    def test_replacement_environment(self):
        with patch.dict(os.environ, {"SCRIPTORIUM_FIRST_PERSON": " SKY , ArMy "}):
            self.nightly()
        self.assertEqual(self.sent(), ["ski and army"])

    def test_replacement_flag_overrides_environment(self):
        with patch.dict(os.environ, {"SCRIPTORIUM_FIRST_PERSON": "army"}):
            self.nightly("--first-person-words", "YES")
        self.assertEqual(self.sent(), ["yes ok"])

    def test_disable_filter(self):
        with patch.dict(os.environ, {"SCRIPTORIUM_FIRST_PERSON": "army"}):
            self.nightly("--no-first-person-filter")
        self.assertEqual(self.sent(), self.messages)
