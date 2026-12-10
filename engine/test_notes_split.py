# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""The notes split: dates, grouping, byte-exact rebuild, and check-then-clear. Run by `make test` through tests/."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import notes_split as ns  # noqa: E402
import review  # noqa: E402

TODAY = "2026-02-01"


def split(text, key="alma"):
    return ns.split_notes(text, key)


def dates(items):
    return [i["said_on"] for i in items]


class Split(unittest.TestCase):
    def assertRebuilds(self, text):
        items = split(text)
        self.assertEqual(ns.rebuild(items).encode("utf-8"), text.encode("utf-8"))
        self.assertTrue(ns.check(text, items))
        return items

    def test_every_leading_date_format_with_and_without_bullets(self):
        for stamp in ("2025-03-04", "4 Mar 2025", "4 March 2025", "Mar 4 2025", "March 4, 2025", "[2025-03-04]",
                      "[2025-03-04 09:30]"):
            for bullet in ("", "- ", "* ", "• "):
                items = self.assertRebuilds(bullet + stamp + " moved house")
                self.assertEqual(dates(items), ["2025-03-04"], bullet + stamp)
                self.assertEqual(items[0]["fact"], bullet + stamp + " moved house")

    def test_every_item_is_a_private_authored_item_of_the_owner(self):
        for item in split("2025-03-04 a\nsomething else"):
            self.assertEqual((item["origin"], item["author"], item["private"], item["quote"]),
                             ("authored", "owner", True, ""))

    def test_indented_and_bulleted_lines_stay_with_the_item_above(self):
        text = "2025-03-04 trip\n  to the coast\n- by train\n\n  and back\n2025-03-01 packed\n"
        items = self.assertRebuilds(text)
        self.assertEqual([i["fact"] for i in items],
                         ["2025-03-04 trip\n  to the coast\n- by train\n\n  and back", "2025-03-01 packed"])

    def test_merged_header_keeps_its_lines_and_dated_lines_inside_are_their_own_items(self):
        text = ("2025-05-01 newest\nmerged from duplicate row 17:\nlikes jazz\nplays chess\n"
                "  2025-02-02 got a cat\n2025-01-01 older\n")
        items = self.assertRebuilds(text)
        self.assertEqual([i["fact"] for i in items], [
            "2025-05-01 newest", "merged from duplicate row 17:\nlikes jazz\nplays chess",
            "  2025-02-02 got a cat", "2025-01-01 older"])
        self.assertEqual(dates(items)[1], "")

    def test_one_inner_date_is_used_and_two_are_not(self):
        items = split("2025-05-01 a\nstarted work on 3 Apr 2025\nbetween 2025-01-01 and 2025-02-01\n"
                      "met 2025-03-03, again 3 Mar 2025")
        self.assertEqual(dates(items), ["2025-05-01", "2025-04-03", "", "2025-03-03"])

    def test_a_line_with_no_date_stays_undated_in_its_place(self):
        items = split("likes tea\n2025-05-01 a\nhas a dog")
        self.assertEqual([(i["fact"], i["said_on"]) for i in items],
                         [("likes tea", ""), ("2025-05-01 a", "2025-05-01"), ("has a dog", "")])

    def test_an_impossible_date_is_not_a_date(self):
        self.assertEqual(dates(split("2025-13-40 odd")), [""])

    def test_repeats_punctuation_and_odd_whitespace_rebuild_exactly(self):
        for text in ("same\nsame\nsame", "\n\n  lead\r\n\r\nwindows lines\r\ntrailing  \n\n", "“quotes” — dashes…\t!\n",
                     "- a\n- b\n", "tail without newline"):
            self.assertRebuilds(text)
        self.assertEqual(len({i["id"] for i in split("same\nsame\nsame")}), 3)

    def test_ids_depend_on_card_line_and_text_only(self):
        a = split("likes tea\nhas a dog")
        b = split("likes tea\nhas a dog")
        self.assertEqual([i["id"] for i in a], [i["id"] for i in b])
        self.assertNotEqual(a[0]["id"], split("likes tea\nhas a dog", key="rex")[0]["id"])

    def test_check_fails_on_any_lost_character(self):
        text = "2025-03-04 a, b.\n  c!\nd\n"
        items = split(text)
        for n, item in enumerate(items):
            for field in ("fact", "sep"):
                for at in range(len(item[field])):
                    bad = [dict(i) for i in items]
                    bad[n][field] = item[field][:at] + item[field][at + 1:]
                    self.assertFalse(ns.check(text, bad))
        self.assertFalse(ns.check(text, items[:-1]))
        self.assertFalse(ns.check(text, [None]))


class Command(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cards, self.out = os.path.join(tmp.name, "cards"), os.path.join(tmp.name, "found")
        os.makedirs(self.cards)
        self.notes = "2025-03-04 moved\nlikes tea\n"
        self.card = os.path.join(self.cards, "person-alma.json")
        self.write(self.card, {"title": "Alma (person card)", "all_private": False, "notes": self.notes})

    def write(self, path, doc):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(doc, f)

    def read(self, path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def facts(self):
        return self.read(os.path.join(self.out, "facts", "alma.json"))

    def run_cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            code = ns.main(["--cards-dir", self.cards, *args])
        return code, err.getvalue()

    def test_dry_run_writes_nothing(self):
        self.assertEqual(self.run_cli("--dry-run")[0], 0)
        self.assertEqual(self.read(self.card)["notes"], self.notes)
        self.assertFalse(os.path.exists(self.out))

    def test_split_saves_private_items_then_clears_and_never_adds_twice(self):
        self.write(os.path.join(self.out, "facts", "alma.json"), [{"fact": "Keeps bees.", "quote": "bees"}])
        self.assertEqual(self.run_cli("--out", self.out)[0], 0)
        self.assertEqual(self.read(self.card)["notes"], "")
        self.assertEqual([f["fact"] for f in self.facts()], ["Keeps bees.", "2025-03-04 moved", "likes tea"])
        self.assertTrue(all(f["private"] for f in self.facts()[1:]))
        card = self.read(self.card)
        card["notes"] = self.notes                       # as if the run stopped before clearing
        self.write(self.card, card)
        self.assertEqual(self.run_cli("--out", self.out)[0], 0)
        self.assertEqual(len(self.facts()), 3)

    def test_a_failed_check_keeps_the_notes_and_says_so(self):
        with mock.patch.object(ns, "check", side_effect=[True, False]):
            code, err = self.run_cli("--out", self.out)
        self.assertEqual(code, 1)
        self.assertIn("alma keeps its notes", err)
        self.assertEqual(self.read(self.card)["notes"], self.notes)

    def test_a_failed_check_takes_out_this_runs_items_so_a_rerun_passes(self):
        path = os.path.join(self.out, "facts", "alma.json")
        earlier = [{"fact": "Keeps bees.", "quote": "bees"}]
        self.write(path, earlier)
        with mock.patch.object(ns, "check", side_effect=[True, False]):
            self.assertEqual(self.run_cli("--out", self.out)[0], 1)
        self.assertEqual(self.facts(), earlier)
        self.assertEqual(self.read(self.card)["notes"], self.notes)
        self.assertEqual(self.run_cli("--out", self.out)[0], 0)
        self.assertEqual(len(self.facts()), 3)
        self.assertEqual(self.read(self.card)["notes"], "")

    def test_editing_an_authored_note_keeps_it_word_for_word(self):
        self.run_cli("--out", self.out)
        review.edit_fact(self.out, "alma", 1, "  one\ntwo\n")
        self.assertEqual(self.facts()[0]["fact"], "  one\ntwo\n")

    def test_a_stale_remove_of_a_repeated_note_is_refused(self):
        self.write(self.card, {"title": "Alma (person card)", "notes": "same\nsame\nsame\n"})
        self.run_cli("--out", self.out)
        second = review.fact_fp(self.facts()[1])
        review.remove_fact(self.out, "alma", 1)          # another tab
        with self.assertRaises(ValueError):
            review.remove_fact(self.out, "alma", 2, second)
        self.assertEqual(len(self.facts()), 2)

    def test_the_same_words_found_in_a_chat_do_not_block_a_note(self):
        self.write(os.path.join(self.out, "facts", "alma.json"), [{"fact": "Keeps bees.", "quote": "bees"}])
        review.add_fact(self.cards, self.out, "alma", "Keeps bees.")
        self.assertEqual(len(self.facts()), 2)
        with self.assertRaises(ValueError):
            review.add_fact(self.cards, self.out, "alma", "keeps  bees.")

    def test_without_out_the_items_go_to_found_next_to_the_cards(self):
        self.assertEqual(self.run_cli()[0], 0)
        self.assertEqual(len(self.facts()), 2)
        self.assertEqual(self.read(self.card)["notes"], "")

    def test_an_indented_dated_bullet_is_its_own_item(self):
        items = split("2025-05-01 current\n  - 2025-04-01 earlier\n")
        self.assertEqual([i["said_on"] for i in items], ["2025-05-01", "2025-04-01"])

    def test_a_note_added_by_hand_is_authored_by_the_owner_word_for_word(self):
        review.add_fact(self.cards, self.out, "alma", "  Long  note.\nSecond line. " + "x" * 500, today=TODAY)
        item = self.facts()[0]
        self.assertEqual(item["fact"], "  Long  note.\nSecond line. " + "x" * 500)
        self.assertEqual((item["origin"], item["author"], item["said_on"], item["private"]),
                         ("authored", "owner", TODAY, False))


if __name__ == "__main__":
    unittest.main()
