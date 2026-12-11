# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""The meaning check uses invented facts and a fake model."""

import contextlib
import datetime as dt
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

import check_meaning
import user_info


def fact(key, **extra):
    return dict({"id": key, "fact": f"Fact {key}.", "quote": f"Quote {key}.", "said_on": "2026-10-01",
                 "section": "about", "status": "automatic", "source": {}, "message_keys": [key]}, **extra)


def row(key, state="ok", why="Same meaning."):
    return {"id": key, "state": state, "why": why}


class CheckMeaning(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.sent = []
        self.replies = []
        self.during = None
        for patcher in (patch.dict(os.environ, {}, clear=True),
                        patch.object(check_meaning.wm, "call_model", side_effect=self.model)):
            self.call = patcher.start()
            self.addCleanup(patcher.stop)

    def model(self, cmd, prompt, timeout):
        items = json.loads(prompt.split("\n\n", 1)[1])
        self.sent.append(items)
        if self.during:
            self.during()
        if self.replies:
            return self.replies.pop(0)
        return json.dumps([row(item["id"]) for item in items])

    def notebook(self, *facts):
        user_info.update(self.out, lambda doc: doc["facts"].extend(facts))

    def checks(self):
        return {f["id"]: f.get("check") for f in user_info.read(self.out)["facts"]}

    def change(self, **patch_):
        user_info.save(self.out, patch_)

    def run_check(self, *args, code=0):
        output, errors = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            rc = check_meaning.main(["--out", str(self.out), *args])
        self.assertEqual(rc, code, output.getvalue() + errors.getvalue())
        return output.getvalue()

    def test_doubt_and_ok_are_stored_with_why_and_date(self):
        self.notebook(fact("a"), fact("b"))
        self.replies = [json.dumps([row("a"), row("b", "doubt", "The quote says the opposite.")])]
        self.assertEqual(self.run_check(), "check-meaning · checked 2 · ok 1 · doubt 1 · left 0\n")
        today = dt.date.today().isoformat()
        self.assertEqual(self.checks(), {
            "a": {"state": "ok", "why": "Same meaning.", "checked_on": today},
            "b": {"state": "doubt", "why": "The quote says the opposite.", "checked_on": today},
        })
        self.assertEqual(self.sent, [[{"id": k, "fact": f"Fact {k}.", "quote": f"Quote {k}."} for k in "ab"]])
        self.assertEqual(user_info.view(user_info.read(self.out))["facts"][1]["check"]["state"], "doubt")
        self.run_check()
        self.assertEqual(len(self.sent), 1)

    def test_edited_kept_and_removed_facts_are_not_picked(self):
        self.notebook(fact("a"), fact("b"), fact("c"), fact("d", status="edited"), fact("e"))
        self.change(op="edit_fact", id="a", text="My own words.")
        self.change(op="keep_fact", id="b")
        self.change(op="remove_fact", id="c")
        before = self.checks()
        self.run_check()
        self.assertEqual([item["id"] for item in self.sent[0]], ["e"])
        after = self.checks()
        self.assertEqual({k: after[k] for k in "abd"}, {k: before[k] for k in "abd"})
        self.assertNotIn("c", after)

    def test_facts_changed_during_the_call_are_not_overwritten(self):
        self.notebook(fact("a"), fact("b"), fact("c"))

        def decide():
            self.change(op="edit_fact", id="a", text="My own words.")
            self.change(op="keep_fact", id="b")
            self.change(op="remove_fact", id="c")

        self.during = decide
        self.replies = [json.dumps([row(k, "doubt") for k in "abc"])]
        self.assertEqual(self.run_check(), "check-meaning · checked 0 · ok 0 · doubt 0 · left 3\n")
        self.assertEqual({k: v["why"] for k, v in self.checks().items()},
                         {"a": "edited by you", "b": "kept by you"})

    def test_edit_and_keep_set_ok(self):
        self.notebook(fact("a", check={"state": "doubt", "why": "No.", "checked_on": "2026-10-02"}), fact("b"))
        self.change(op="keep_fact", id="a")
        self.change(op="edit_fact", id="b", text="My own words.")
        a, b = user_info.read(self.out)["facts"]
        today = dt.date.today().isoformat()
        self.assertEqual((a["status"], a["check"]),
                         ("automatic", {"state": "ok", "why": "kept by you", "checked_on": today}))
        self.assertEqual(b["check"], {"state": "ok", "why": "edited by you", "checked_on": today})

    def test_only_approve_and_keep_mark_a_fact_reviewed(self):
        self.notebook(fact("a"), fact("b"))
        reviewed = lambda: [f.get("reviewed_on") for f in user_info.read(self.out)["facts"]]
        self.change(op="edit_fact", id="a", text="My own words.")
        self.change(op="move_fact", id="a", section="work")
        self.change(op="set_private", id="a", private=False)
        self.change(op="set_all_private", private=True)
        self.assertEqual(reviewed(), [None, None])
        today = dt.date.today().isoformat()
        self.change(op="approve_fact", id="a")
        self.assertEqual(reviewed(), [today, None])
        self.change(op="keep_fact", id="b")
        self.assertEqual(reviewed(), [today, today])
        self.assertEqual(user_info.view(user_info.read(self.out))["facts"][0]["reviewed_on"], today)
        with self.assertRaisesRegex(user_info.rr.RosterError, "unknown fact"):
            self.change(op="approve_fact", id="zz")

    def test_bad_reply_is_retried_once_then_left(self):
        self.notebook(fact("a"), fact("b"))
        self.replies = ["not JSON", "{}"]
        self.assertEqual(self.run_check("--batch-size", "1"),
                         "check-meaning · checked 1 · ok 1 · doubt 0 · left 1\n")
        self.assertEqual([items[0]["id"] for items in self.sent], ["a", "a", "b"])
        self.assertIsNone(self.checks()["a"])

    def test_unknown_ids_and_malformed_rows_are_ignored(self):
        self.notebook(fact("a"), fact("b"))
        self.replies = ["```json\n" + json.dumps([
            row("zz"), "text", row(["a"]), row("b", "maybe"), row("b", why=""), row("a")]) + "\n```"]
        self.assertEqual(self.run_check(), "check-meaning · checked 1 · ok 1 · doubt 0 · left 1\n")
        self.assertIsNone(self.checks()["b"])

    def test_failed_call_leaves_the_batch_and_reports_it(self):
        self.notebook(fact("a"))
        self.call.side_effect = RuntimeError("Quote a.")
        self.assertIn("left 1", self.run_check(code=1))
        self.assertIsNone(self.checks()["a"])

    def test_dry_run_calls_no_model(self):
        self.notebook(fact("a"), fact("b"), fact("c"))
        with patch.object(check_meaning.wm, "call_api") as api:
            for args in ((), ("--api",)):
                output = self.run_check("--dry-run", "--batch-size", "2", *args)
                self.assertIn("facts 3 · batches 2 · estimated cost USD ", output)
        self.call.assert_not_called()
        api.assert_not_called()

    def test_max_usd_stops_before_going_over(self):
        self.notebook(fact("a"), fact("b"))
        one = check_meaning.estimated_cost("claude-sonnet-5-5", check_meaning.build_prompt([fact("a")]), 1)
        record = {"models": ["claude-sonnet-5-5"], "total_cost_usd": one}
        reply = (json.dumps([row("a")]), record)
        with patch.dict(os.environ, {"ANTHROPIC_API_KEY": "test-value"}), \
                patch.object(check_meaning.wm, "call_api", return_value=reply) as api:
            self.assertIn("checked 0", self.run_check("--api", "--batch-size", "1", "--max-usd", str(one / 2)))
            api.assert_not_called()
            self.assertIn("checked 1 · ok 1 · doubt 0 · left 1",
                          self.run_check("--api", "--batch-size", "1", "--max-usd", str(one * 1.5)))
            api.assert_called_once()
        self.call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
