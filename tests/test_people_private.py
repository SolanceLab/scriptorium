# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Private is a flag on each People fact; each card and the You notebook keep a saved default for new facts.
Invented people and facts."""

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

import found_in_chats as fc  # noqa: E402
import nightly  # noqa: E402
import propose_people  # noqa: E402
import read_owner  # noqa: E402
import review  # noqa: E402
import user_info  # noqa: E402
import write_people  # noqa: E402

IDENTITY = {"aka": ["Al"], "pronouns": "she/her", "accounts": [{"platform": "telegram", "handle": "@alma"}],
            "discord_ids": ["418273650192837465"]}


def memory(summary, **extra):
    return dict({"topic": "Alma", "person": "Alma", "aspect": "x", "summary": summary, "excerpt": "q " + summary,
                 "source_line_ids": [], "source_session_date": "2026-10-01"}, **extra)


class People(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cards = os.path.join(tmp.name, "people")
        self.out = os.path.join(tmp.name, "found")
        os.makedirs(self.cards)
        os.makedirs(os.path.join(self.out, "facts"))

    def write(self, path, doc):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(doc, f)

    def read(self, path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def card(self, **extra):
        doc = dict({"conversation_id": "person:alma", "title": "Alma (person card)",
                    "memories": [memory("Likes tea."), memory("Moved to Porto.", private=False)]}, **IDENTITY, **extra)
        self.write(self.card_path, doc)
        return doc

    @property
    def card_path(self):
        return os.path.join(self.cards, "person-alma.json")

    @property
    def facts_path(self):
        return os.path.join(self.out, "facts", "alma.json")

    def facts(self, *flags):
        doc = [dict({"fact": "Fact %d." % i, "quote": "q%d" % i, "source": "chat"}, **({} if p is None else {"private": p}))
               for i, p in enumerate(flags)]
        self.write(self.facts_path, doc)

    def run_review(self, *args):
        buf = io.StringIO()
        try:
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                rc = review.main(["--out", self.out, "--cards", self.cards, *args])
        except SystemExit as e:      # a usage error
            rc = e.code
        return rc, buf.getvalue()

    # flags and the saved default

    def test_a_card_with_no_saved_default_reads_private(self):
        self.card()
        self.assertIs(nightly.load_person_cards(self.cards, self.out)[0]["all_private"], True)
        self.assertIs(review.card_default(self.cards, "alma"), True)
        self.assertIs(review.card_default(self.cards, "nobody"), True)
        self.card(all_private=False)
        self.assertIs(nightly.load_person_cards(self.cards, self.out)[0]["all_private"], False)
        self.assertIs(review.card_default(self.cards, "alma"), False)

    def test_set_fact_private_flips_one_fact(self):
        self.card()
        self.facts(None, False)
        rc, text = self.run_review("set-fact-private", "alma", "2", "on")
        self.assertEqual(rc, 0, text)
        self.assertEqual([f.get("private") for f in self.read(self.facts_path)], [None, True])
        rc, text = self.run_review("set-fact-private", "alma", "1", "off")
        self.assertEqual(rc, 0, text)
        self.assertEqual([f.get("private") for f in self.read(self.facts_path)], [False, True])
        self.assertNotEqual(self.run_review("set-fact-private", "alma", "3", "on")[0], 0)
        self.assertNotEqual(self.run_review("set-fact-private", "alma", "1", "maybe")[0], 0)

    def test_set_fact_private_refuses_a_different_fact(self):
        self.card()
        self.facts(None, None)
        self.assertNotEqual(self.run_review("--expect", "000000000000", "set-fact-private", "alma", "1", "off")[0], 0)
        self.assertEqual([f.get("private") for f in self.read(self.facts_path)], [None, None])

    def test_card_switch_sets_every_fact_and_the_default_and_leaves_identity(self):
        before = self.card()
        self.facts(None, False, True)
        rc, text = self.run_review("set-card-private", "alma", "off")
        self.assertEqual(rc, 0, text)
        card = self.read(self.card_path)
        self.assertIs(card["all_private"], False)
        self.assertEqual([m["private"] for m in card["memories"]], [False, False])
        self.assertEqual([f["private"] for f in self.read(self.facts_path)], [False, False, False])
        for k, v in IDENTITY.items():
            self.assertEqual(card[k], v)
        self.assertEqual(card["title"], before["title"])
        self.assertNotIn("private", json.dumps(card["accounts"]))
        # single facts can still be flipped after the switch; the saved default stays
        self.assertEqual(self.run_review("set-fact-private", "alma", "1", "on")[0], 0)
        self.assertEqual([f["private"] for f in self.read(self.facts_path)], [True, False, False])
        self.assertIs(self.read(self.card_path)["all_private"], False)
        rc, text = self.run_review("set-card-private", "alma", "on")
        self.assertEqual(rc, 0, text)
        self.assertIs(self.read(self.card_path)["all_private"], True)
        self.assertEqual([f["private"] for f in self.read(self.facts_path)], [True, True, True])

    def test_card_switch_works_with_no_facts_file_and_needs_a_card(self):
        self.card()
        self.assertEqual(self.run_review("set-card-private", "alma", "off")[0], 0)
        self.assertFalse(os.path.exists(self.facts_path))
        self.assertIs(self.read(self.card_path)["all_private"], False)
        self.assertNotEqual(self.run_review("set-card-private", "nobody", "off")[0], 0)
        self.assertNotEqual(self.run_review("set-card-private", "../x", "off")[0], 0)

    def test_card_switch_puts_the_facts_back_when_the_card_write_fails(self):
        self.card()
        self.facts(None, False)
        real = review.wm.write_atomic

        def fail_on_card(path, doc):
            if path == self.card_path:
                raise OSError("disk full")
            return real(path, doc)
        with patch.object(review.wm, "write_atomic", side_effect=fail_on_card):
            with self.assertRaises(OSError):
                review.set_card_private(self.cards, self.out, "alma", False)
        self.assertEqual([f.get("private") for f in self.read(self.facts_path)], [None, False])
        self.assertNotIn("all_private", self.read(self.card_path))

    def test_card_switch_names_both_errors_when_the_rollback_fails_too(self):
        self.card()
        self.facts(None, False)

        real, writes = review.wm.write_atomic, []

        def fail_after_the_first(path, doc):     # the facts write lands; the card write and the rollback fail
            writes.append(path)
            if len(writes) > 1:
                raise OSError("disk full at " + os.path.basename(path))
            return real(path, doc)
        with patch.object(review.wm, "write_atomic", side_effect=fail_after_the_first):
            with self.assertRaises(OSError) as caught:
                review.set_card_private(self.cards, self.out, "alma", False)
        self.assertIn("could not save the card", str(caught.exception))
        self.assertIn("could not put the facts back", str(caught.exception))
        self.assertIn("person-alma.json", str(caught.exception))
        self.assertIn("alma.json", str(caught.exception))

    def test_cards_help_names_add_fact(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            review.main(["--help"])
        self.assertIn("card-private and add-fact)", " ".join(out.getvalue().split()))

    def test_card_privacy_ignores_a_linked_card(self):
        target = os.path.join(self.cards, "elsewhere.json")
        self.write(target, {"all_private": False, "memories": [memory("Likes tea.", private=False)]})
        os.symlink(target, self.card_path)
        self.assertEqual(write_people.card_privacy(self.card_path), (True, {}))

    def test_help_names_the_privacy_actions(self):
        for word in ("set-card-private", "set-fact-private", "add-fact", "--cards", "--expect"):
            self.assertIn(word, review.__doc__)

    def test_manual_add_takes_the_card_default(self):
        self.card()
        rc, text = self.run_review("add-fact", "alma", "Plays the cello.")
        self.assertEqual(rc, 0, text)
        self.assertIs(self.read(self.facts_path)[-1]["private"], True)
        self.assertEqual(self.read(self.facts_path)[-1]["source"], "added by hand")
        self.assertEqual(self.run_review("set-card-private", "alma", "off")[0], 0)
        rc, text = self.run_review("add-fact", "alma", "Bakes bread.")
        self.assertEqual(rc, 0, text)
        self.assertEqual([f["private"] for f in self.read(self.facts_path)], [False, False])
        self.assertNotEqual(self.run_review("add-fact", "alma", "bakes  bread.")[0], 0)   # already there
        self.assertNotEqual(self.run_review("add-fact", "alma", "  ")[0], 0)
        self.assertNotEqual(self.run_review("add-fact", "nobody", "Hi.")[0], 0)
        self.assertNotIn("private", json.dumps(self.read(self.card_path)["accounts"]))

    # every writer gives a new fact the card's saved default

    def taken(self, card):
        res = {"facts": [], "field_suggestions": [], "rejected": []}
        entry = {"fact": "Plays the cello.", "quote": "Alma plays the cello", "message_id": "m1"}
        with patch.object(fc, "check_fact", return_value=("fact", dict(entry), None)):
            fc.take(res, set(), [card], 0, {}, [entry], ())
        return res["facts"]

    def test_nightly_reader_gives_new_facts_the_card_default(self):
        self.card()
        cards = nightly.load_person_cards(self.cards, self.out)
        self.assertIs(self.taken(cards[0])[0]["private"], True)
        self.card(all_private=False)
        cards = nightly.load_person_cards(self.cards, self.out)
        found = self.taken(cards[0])
        self.assertIs(found[0]["private"], False)
        nightly.FileSink(self.out).write(found, [])
        self.assertIs(self.read(self.facts_path)[0]["private"], False)

    def test_write_people_keeps_flags_and_gives_new_items_the_default(self):
        self.card(all_private=False)
        default, flags = write_people.card_privacy(self.card_path)
        self.assertIs(default, False)
        items = [memory("Likes tea."), memory("Moved to Porto."), memory("New thing.")]
        got = write_people.with_privacy(items, default, flags)
        self.assertEqual([i["private"] for i in got], [True, False, False])   # Likes tea had no flag: private
        self.assertEqual(write_people.card_privacy(os.path.join(self.cards, "person-none.json")), (True, {}))
        self.card()
        default, flags = write_people.card_privacy(self.card_path)
        self.assertIs(write_people.with_privacy([memory("New thing.")], default, flags)[0]["private"], True)

    def test_accepted_proposal_starts_a_private_card(self):
        sug = {"value": {"name": "Bea", "facts": [{"fact": "Runs.", "quote": "Bea runs"}]}}
        propose_people.add_card(self.cards, self.out, sug)
        card = self.read(os.path.join(self.cards, "person-bea.json"))
        self.assertIs(card["all_private"], True)
        self.assertEqual([m["private"] for m in card["memories"]], [True])

    def test_kept_held_fact_takes_the_card_default(self):
        self.card(all_private=False)
        item = {"person_id": "alma", "name": "Alma", "fact": "Plays the cello.", "quote": "Alma plays the cello",
                "message_id": "m1", "why": "x; check by hand"}
        with open(os.path.join(self.out, "rejected.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"at": "2026-11-01T02:00:00Z", "source": "engine", "reason": "x; check by hand",
                                "item": item}) + "\n")
        hid = review.held_list(self.out)[0]["id"]
        rc, text = self.run_review("keep-held", hid)
        self.assertEqual(rc, 0, text)
        self.assertIs(self.read(self.facts_path)[0]["private"], False)


class You(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def add(self, *facts):
        user_info.update(self.out, lambda doc: doc["facts"].extend(facts))

    def fact(self, key, **extra):
        return dict({"id": key, "fact": f"Fact {key}.", "quote": f"Quote {key}.", "said_on": "2026-10-01",
                     "section": "about", "status": "automatic", "source": {}, "message_keys": [key]}, **extra)

    def test_notebook_default_is_private_and_shown(self):
        doc = user_info.read(self.out)
        self.assertIs(doc["all_private"], True)
        self.assertIs(user_info.view(doc)["all_private"], True)

    def test_bulk_switch_sets_every_fact_and_the_default_then_single_override(self):
        self.add(self.fact("a"), self.fact("b", private=False))
        user_info.save(self.out, {"op": "set_all_private", "private": False})
        doc = user_info.read(self.out)
        self.assertIs(doc["all_private"], False)
        self.assertEqual([f["private"] for f in doc["facts"]], [False, False])
        user_info.save(self.out, {"op": "set_private", "id": "a", "private": True})
        doc = user_info.read(self.out)
        self.assertEqual([f["private"] for f in doc["facts"]], [True, False])
        self.assertIs(doc["all_private"], False)
        with self.assertRaises(Exception):
            user_info.save(self.out, {"op": "set_all_private", "private": "no"})

    def test_reader_gives_new_facts_the_notebook_default(self):
        user_info.save(self.out, {"op": "set_all_private", "private": False})
        batch = [{"id": "m0", "text": "I keep bees.", "message_keys": ["k0"], "message_ids": ["m0"], "site": "claude",
                  "conversation_id": "c", "title": "A chat", "said_on": "2026-10-01", "recorded_on": "2026-10-02",
                  "assistant_context": ""}]
        reply = json.dumps({"facts": [{"message_id": "0", "fact": "Keeps bees.", "quote": "I keep bees.",
                                       "section": "about"}]})
        with patch.object(read_owner.wm, "call_model", return_value=reply):
            facts = read_owner.extract(user_info.read(self.out), batch, "fake", 1)
        user_info.update(self.out, lambda doc: read_owner.save_batch(doc, batch, facts))
        self.assertEqual([f["private"] for f in user_info.read(self.out)["facts"]], [False])
        user_info.save(self.out, {"op": "set_all_private", "private": True})
        self.assertEqual([f["private"] for f in user_info.read(self.out)["facts"]], [True])


if __name__ == "__main__":
    unittest.main()
