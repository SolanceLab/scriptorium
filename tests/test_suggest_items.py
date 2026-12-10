# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""suggest_fields reads a card's authored items as its notes."""
import contextlib
import io
import json
import os
import shlex
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engine"))
import notes_split  # noqa: E402
import suggest_fields as sf  # noqa: E402

CARD = {"id": "p1", "name": "Alma", "kind": "human", "notes": "", "facts": [
    {"fact": "Older: born on 14 March.", "origin": "authored", "said_on": "2026-01-02", "private": False},
    {"fact": "Found: keeps bees.", "origin": "chats", "said_on": "2026-06-01", "private": False},
    {"fact": "Newer note.", "origin": "authored", "said_on": "2026-05-01", "private": False},
]}


class AuthoredItems(unittest.TestCase):
    def test_the_prompt_lists_authored_items_newest_first_then_unsplit_notes(self):
        text = sf.build_prompt("{{NOTES}}", CARD)
        self.assertEqual(text, "1. Newer note.\n2. Older: born on 14 March.")
        self.assertEqual(sf.build_prompt("{{NOTES}}", dict(CARD, notes="Not split yet.")),
                         text + "\n3. Not split yet.")
        self.assertEqual(sf.build_prompt("{{NOTES}}", {"facts": [CARD["facts"][1]]}), "(none)")

    def test_a_split_card_is_read_and_a_quote_from_an_item_passes(self):
        answer = json.dumps({"suggestions": [
            {"field": "birthday", "value": "03-14", "quote": "born on 14 March"},
            {"field": "care", "value": "note Older", "quote": "Newer note. Older"},   # across two items
        ]})
        with mock.patch.object(sf.wm, "call_model", return_value=answer), \
                mock.patch.object(sf.wm, "unwrap", side_effect=lambda raw: (raw, None)):
            out = sf.suggest([CARD], "unused")
        self.assertEqual(out["cards"], 1)
        self.assertEqual([s["field"] for s in out["suggestions"]], ["birthday"])
        self.assertEqual([r["field"] for r in out["rejected"]], ["care"])

    def run_cli(self, facts, *flags):
        """The command on a card with no notes of its own: items only in found/facts/<id>.json."""
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "found", "facts"))
            with open(os.path.join(tmp, "found", "facts", "p1.json"), "w", encoding="utf-8") as f:
                json.dump(facts, f)
            cards, out = os.path.join(tmp, "cards.json"), os.path.join(tmp, "out.json")
            with open(cards, "w", encoding="utf-8") as f:
                json.dump([{"id": "p1", "name": "Alma", "notes": ""}], f)
            said = io.StringIO()
            with mock.patch.object(sf.wm, "call_model", return_value='{"suggestions": []}') as model, \
                    mock.patch.object(sf.wm, "unwrap", side_effect=lambda raw: (raw, None)), \
                    contextlib.redirect_stdout(said):
                self.assertEqual(sf.main(["--cards", cards, "--out", out] + list(flags)), 0)
            return [c.args[1] for c in model.call_args_list], said.getvalue()

    def test_the_command_reads_the_split_items_itself(self):
        prompts, _ = self.run_cli([CARD["facts"][0]])
        self.assertEqual(len(prompts), 1)
        self.assertIn("born on 14 March", prompts[0])

    def test_a_private_note_is_not_sent_unless_asked(self):
        secret = {"fact": "Synthetic secret.", "origin": "authored", "private": True}
        unflagged = {"fact": "Synthetic unflagged.", "origin": "authored"}
        prompts, said = self.run_cli([secret, unflagged])
        self.assertEqual(prompts, [])
        self.assertIn("--include-private", said)
        prompts, _ = self.run_cli([secret, unflagged, CARD["facts"][2]])
        self.assertNotIn("Synthetic", prompts[0])
        prompts, _ = self.run_cli([secret], "--include-private")
        self.assertIn("Synthetic secret.", prompts[0])

    def test_freshly_split_notes_are_read_only_by_the_opt_in_command(self):
        """Real splitter output, no standing: the default run calls no model; your own command gets the notes."""
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "people"))
            card = {"id": "p1", "name": "Alma", "notes": "2026-01-02 Synthetic: born on 14 March.\n"}
            path = os.path.join(tmp, "people", "person-p1.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(card, f)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(notes_split.main(["--cards-dir", os.path.join(tmp, "people")]), 0)
            with open(path, encoding="utf-8") as f:
                split = json.load(f)
            cards, out = os.path.join(tmp, "cards.json"), os.path.join(tmp, "out.json")
            with open(cards, "w", encoding="utf-8") as f:
                json.dump([split], f)
            args, said = ["--cards", cards, "--out", out], io.StringIO()
            with mock.patch.object(sf.wm, "call_model") as model, contextlib.redirect_stdout(said):
                self.assertEqual(sf.main(args), 0)
            model.assert_not_called()
            self.assertIn("--include-private", said.getvalue())
            self.assertIn("--model-cmd", said.getvalue())

            own = os.path.join(tmp, "own_model.py")           # answers only if the note reached it
            with open(own, "w", encoding="utf-8") as f:
                f.write("import json, sys\n"
                        "ok = 'born on 14 March' in sys.stdin.read()\n"
                        "s = {'field': 'birthday', 'value': '03-14', 'quote': 'born on 14 March'}\n"
                        "print(json.dumps({'suggestions': [s] if ok else []}))\n")
            command = "%s %s" % (shlex.quote(sys.executable), shlex.quote(own))
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(sf.main(args + ["--include-private", "--model-cmd", command]), 0)
            with open(out, encoding="utf-8") as f:
                doc = json.load(f)
            self.assertEqual([s["value"] for s in doc["suggestions"]], ["03-14"])


if __name__ == "__main__":
    unittest.main()
