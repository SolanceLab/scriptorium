# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Private is a flag on each fact. Invented facts and a fake model."""

import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "engine"))

import read_owner
import resort
import roster as rr
import user_info


def fact(key, section="private", **extra):
    return dict({"id": key, "fact": f"Fact {key}.", "quote": f"Quote {key}.", "said_on": "2026-10-01",
                 "section": section, "status": "automatic", "source": {}, "message_keys": [key]}, **extra)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def old_notebook(self, *facts, starting_page=""):
        def change(doc):
            for section in doc["sections"]:
                section["private"] = False
            doc["sections"].append({"id": "private", "name": "Private", "private": True,
                                    "starting_page": starting_page})
            doc["facts"].extend(facts)
        user_info.update(self.out, change)

    def facts(self):
        return {f["id"]: f for f in user_info.read(self.out)["facts"]}

    def section_ids(self):
        return [s["id"] for s in user_info.read(self.out)["sections"]]


class Flag(Base):
    def test_new_notebook_has_no_private_section_or_section_flag(self):
        shown = user_info.view(user_info.read(self.out))
        self.assertNotIn("private", [s["id"] for s in shown["sections"]])
        user_info.save(self.out, {"op": "add_section", "name": "Garden"})
        self.assertFalse(any("private" in s for s in user_info.read(self.out)["sections"]))

    def test_old_notebook_view_drops_section_flags_and_keeps_facts(self):
        self.old_notebook(fact("a"))
        shown = user_info.view(user_info.read(self.out))
        self.assertFalse(any("private" in s for s in shown["sections"]))
        self.assertEqual([(f["id"], f["section"], f["private"]) for f in shown["facts"]], [("a", "private", True)])

    def test_missing_field_reads_private_and_set_private_flips_it(self):
        self.old_notebook(fact("a"))
        self.assertIs(self.facts()["a"]["private"], True)
        for value in (False, True):
            user_info.save(self.out, {"op": "set_private", "id": "a", "private": value})
            self.assertEqual((self.facts()["a"]["private"], self.facts()["a"]["status"]), (value, "automatic"))
        for bad in (None, 0, "false"):
            with self.assertRaises(rr.RosterError):
                user_info.save(self.out, {"op": "set_private", "id": "a", "private": bad})
        self.assertIs(self.facts()["a"]["private"], True)

    def test_update_section_refuses_private(self):
        with self.assertRaisesRegex(rr.RosterError, "privacy is set on each fact"):
            user_info.save(self.out, {"op": "update_section", "id": "about", "name": "Me", "private": False})
        self.assertEqual(user_info.read(self.out)["sections"][0]["name"], "About me")

    def test_legacy_excluded_channels_fails_closed_and_set_allowed_clears_it(self):
        def legacy(doc):
            doc.pop("allowed_channels", None)
            doc["excluded_channels"] = ["public"]
        user_info.update(self.out, legacy)
        self.assertEqual(user_info.read(self.out)["allowed_channels"], [])
        shown = user_info.save(self.out, {"op": "set_allowed_channels", "channels": ["desktop", "desktop"]})
        self.assertEqual(shown["allowed_channels"], ["desktop"])
        self.assertNotIn("excluded_channels", user_info.read(self.out))

    def test_remove_fact_records_per_fact_private_flag(self):
        user_info.update(self.out, lambda doc: doc["facts"].extend([
            fact("priv", section="about"),
            fact("pub", section="about", private=False),
        ]))
        user_info.save(self.out, {"op": "remove_fact", "id": "priv"})
        user_info.save(self.out, {"op": "remove_fact", "id": "pub"})
        removed = {r["id"]: r["private"] for r in user_info.read(self.out)["removed"]}
        self.assertEqual(removed, {"priv": True, "pub": False})

    def test_reader_writes_private_facts_never_to_the_private_section(self):
        self.old_notebook()
        batch = [{"id": f"m{i}", "text": f"I keep thing number {i}.", "message_keys": [f"k{i}"],
                  "message_ids": [f"m{i}"], "site": "claude", "conversation_id": "c", "title": "A chat",
                  "said_on": "2026-10-01", "recorded_on": "2026-10-02", "assistant_context": ""}
                 for i in range(3)]
        prompts = []

        def model(cmd, prompt, timeout):
            prompts.append(prompt)
            return json.dumps({"facts": [
                {"message_id": str(i), "fact": f"Keeps {i}.", "quote": batch[i]["text"], "section": section}
                for i, section in enumerate(("private", "unrecognized", "work"))]})

        with patch.object(read_owner.wm, "call_model", side_effect=model):
            facts = read_owner.extract(user_info.read(self.out), batch, "fake", 1)
        sent = json.loads(prompts[0].split("\n\n", 1)[1])
        self.assertNotIn("private", [s["id"] for s in sent["sections"]])
        self.assertNotIn("fallback", sent)
        self.assertIn("choose the\nclosest section", prompts[0])
        user_info.update(self.out, lambda doc: read_owner.save_batch(doc, batch, facts))
        self.assertEqual([(f["section"], f["private"]) for f in self.facts().values()],
                         [("about", True), ("about", True), ("work", True)])


class Resort(Base):
    def setUp(self):
        super().setUp()
        self.sent = []
        self.reply = None
        for patcher in (patch.dict(os.environ, {}, clear=True),
                        patch.object(resort.wm, "call_model", side_effect=self.model)):
            self.call = patcher.start()
            self.addCleanup(patcher.stop)

    def model(self, cmd, prompt, timeout):
        data = json.loads(prompt.split("\n\n", 1)[1])
        self.sent.append(data)
        if self.reply is not None:
            return self.reply
        return json.dumps([{"id": f["id"], "section": "work"} for f in data["facts"]])

    def run_resort(self, *args, code=0):
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            rc = user_info.main(["--out", str(self.out), "resort", *args])
        self.assertEqual(rc, code, output.getvalue() + errors.getvalue())
        return output.getvalue()

    def test_moves_every_fact_keeps_it_private_and_removes_the_section(self):
        self.old_notebook(fact("a"), fact("b"), fact("c"), fact("d", "interests"))
        self.reply = json.dumps([{"id": "a", "section": "work"}, {"id": "b", "section": "private"}])
        self.assertEqual(self.run_resort(), "resort · moved 3 · left 0 · section removed yes\n")
        self.assertEqual({k: (f["section"], f["private"], f["status"]) for k, f in self.facts().items()},
                         {"a": ("work", True, "automatic"), "b": ("about", True, "automatic"),
                          "c": ("about", True, "automatic"), "d": ("interests", True, "automatic")})
        self.assertNotIn("private", self.section_ids())
        data, = self.sent
        self.assertNotIn("private", [s["id"] for s in data["sections"]])
        self.assertEqual(data["facts"], [{"id": k, "fact": f"Fact {k}.", "quote": f"Quote {k}."} for k in "abc"])
        self.assertEqual(self.run_resort(), "resort · moved 0 · left 0 · section removed no\n")
        self.assertEqual(len(self.sent), 1)

    def test_skips_edited_facts_and_keeps_the_section(self):
        self.old_notebook(fact("a"), fact("b", status="edited"))
        self.assertEqual(self.run_resort(), "resort · moved 1 · left 1 · section removed no\n")
        self.assertEqual([f["id"] for f in self.sent[0]["facts"]], ["a"])
        self.assertEqual(self.facts()["b"]["section"], "private")
        self.assertIn("private", self.section_ids())

    def test_a_fact_edited_during_the_call_stays(self):
        self.old_notebook(fact("a"))

        def during(cmd, prompt, timeout):
            user_info.save(self.out, {"op": "edit_fact", "id": "a", "text": "My own words."})
            return json.dumps([{"id": "a", "section": "work"}])

        self.call.side_effect = during
        self.assertEqual(self.run_resort(), "resort · moved 0 · left 1 · section removed no\n")

    def test_a_starting_page_keeps_the_section(self):
        self.old_notebook(fact("a"), starting_page="My opening notes.")
        self.assertEqual(self.run_resort(), "resort · moved 1 · left 0 · section removed no\n")
        self.assertIn("private", self.section_ids())

    def test_unreadable_reply_or_failed_call_moves_nothing(self):
        self.old_notebook(fact("a"))
        self.reply = "not JSON"
        self.assertEqual(self.run_resort(), "resort · moved 0 · left 1 · section removed no\n")
        self.assertEqual(len(self.sent), 2)
        self.call.side_effect = RuntimeError("Quote a.")
        self.assertIn("left 1", self.run_resort(code=1))
        self.assertEqual(self.facts()["a"]["section"], "private")

    def test_dry_run_calls_no_model_and_writes_nothing(self):
        self.old_notebook(fact("a"), fact("b", status="edited"))
        before = (self.out / "you.json").read_bytes()
        with patch.object(resort.wm, "call_api") as api:
            for args in ((), ("--api",)):
                self.assertIn("facts 1 · left as edited 1 · batches 1 · estimated cost USD ",
                              self.run_resort("--dry-run", *args))
        self.call.assert_not_called()
        api.assert_not_called()
        self.assertEqual((self.out / "you.json").read_bytes(), before)

    def test_max_usd_stops_before_going_over(self):
        self.old_notebook(fact("a"), fact("b"))
        sections = resort.targets(user_info.read(self.out))
        one = resort.estimated_cost("claude-sonnet-5-5", resort.build_prompt(sections, [fact("a")]), 1)
        reply = (json.dumps([{"id": "a", "section": "work"}]),
                 {"models": ["claude-sonnet-5-5"], "total_cost_usd": one})
        with patch.object(resort, "BATCH_SIZE", 1), \
                patch.dict(os.environ, {"ANTHROPIC_API_KEY": "invented"}), \
                patch.object(resort.wm, "call_api", return_value=reply) as api:
            self.assertIn("moved 0 · left 2", self.run_resort("--api", "--max-usd", str(one / 2)))
            api.assert_not_called()
            self.assertIn("moved 1 · left 1 · section removed no",
                          self.run_resort("--api", "--max-usd", str(one * 1.5)))
            api.assert_called_once()
        self.call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
