# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""New people proposed from the chat notes, with a fake model and invented people.
Run: python3 -m unittest test_propose_people -v"""
import contextlib
import io
import json
import os
import shlex
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "engine"))
import nightly  # noqa: E402
import review  # noqa: E402
import write_people as wp  # noqa: E402

LINES = {"c1": ("u1", "Nate likes coconut ice cream.", "2026-04-03"),
         "c2": ("u2", "Nate baked a cake for Rosa.", "2026-05-12"),
         "c3": ("u3", "Bo runs every morning, Priya said.", "2026-05-20")}


def item(person, aspect, summary, mids):
    return {"person": person, "aspect": aspect, "summary": summary, "memories": mids}


# M1, M2, M3 are the notes of c1, c2, c3 (oldest first).
ITEMS = [item("Nate", "food", "Nate likes coconut ice cream (said 3 April 2026).", ["M1"]),
         item("Nate", "baking", "Nate baked a cake for Rosa (12 May 2026).", ["M2"]),
         item("Bo", "running", "Bo runs every morning (20 May 2026).", ["M3"])]


def write(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f)


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class Propose(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = tmp.name
        self.export, self.notes = os.path.join(d, "conversations.json"), os.path.join(d, "notes")
        self.cards, self.out = os.path.join(d, "people"), os.path.join(d, "found")
        for p in (self.notes, self.cards):
            os.makedirs(p)
        write(self.export, [{"uuid": c, "created_at": day + "T10:00:00Z", "chat_messages": [
            {"uuid": lid, "sender": "human", "text": text, "created_at": day + "T10:00:00Z"}]}
            for c, (lid, text, day) in LINES.items()])
        for c, (lid, text, day) in LINES.items():
            write(os.path.join(self.notes, c + ".json"), {"conversation_id": c, "session_date": day, "memories": [
                {"summary": text, "excerpt": text, "source_line_ids": [lid], "source_session_date": day}]})
        self.answer = os.path.join(d, "answer.json")
        write(self.answer, ITEMS)
        model = os.path.join(d, "model.py")
        with open(model, "w", encoding="utf-8") as f:
            f.write("import sys\nsys.stdin.read()\nprint(open(%r).read())\n" % self.answer)
        self.cmd = shlex.join([sys.executable, model])

    def run_propose(self, *extra):
        with contextlib.redirect_stdout(io.StringIO()):
            code = wp.main(["--propose", "--export", self.export, "--memories", self.notes, "--cards", self.cards,
                            "--out", self.out, "--model-cmd", self.cmd, *extra])
        self.assertEqual(code, 0)
        path = os.path.join(self.out, "suggestions.json")
        return read(path) if os.path.exists(path) else []

    def decide(self, action, n):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(review.main(["--out", self.out, "--cards", self.cards, action, str(n)]), 0)

    def test_two_notes_proposed_with_checked_facts_one_note_not(self):
        write(self.answer, ITEMS + [item("Nate", "pets", "Nate has a dog (3 April 2026).", ["M9"])])
        sugs = self.run_propose()
        self.assertEqual([s["name"] for s in sugs], ["Nate"])          # Bo is in one note only
        s = sugs[0]
        self.assertEqual((s["kind"], s["id"], s["status"], s["mentions"]), ("person", "person:nate", "pending", 2))
        facts = s["value"]["facts"]
        self.assertEqual(len(facts), 2)                                  # the unbacked item is not kept
        self.assertEqual({k: facts[0][k] for k in ("quote", "said_on", "conversation_id")},
                         {"quote": "Nate likes coconut ice cream.", "said_on": "2026-04-03", "conversation_id": "c1"})
        self.assertEqual(os.listdir(self.cards), [])                     # nothing becomes a card by itself

    def test_card_matched_by_aka_is_not_proposed(self):
        write(os.path.join(self.cards, "person-nathan.json"),
              {"title": "Nathan (person card)", "aka": ["Nate"], "memories": []})
        self.assertEqual(self.run_propose(), [])

    def test_owner_is_not_proposed(self):
        self.assertEqual(self.run_propose("--owner", "Nate"), [])

    def test_rerun_does_not_duplicate(self):
        self.run_propose()
        self.assertEqual(len(self.run_propose()), 1)

    def test_accept_creates_a_card_the_nightly_run_reads(self):
        n = self.run_propose()[0]["n"]
        self.decide("accept", n)
        cards = nightly.load_person_cards(self.cards, self.out)
        self.assertEqual([(c["id"], c["name"]) for c in cards], [("nate", "Nate")])
        card = read(os.path.join(self.cards, "person-nate.json"))
        self.assertEqual(card["memories"][0]["source_line_ids"], ["u1"])
        self.assertEqual([s["status"] for s in self.run_propose()], ["accepted"])

    def test_a_full_card_run_keeps_an_added_card(self):
        self.decide("accept", self.run_propose()[0]["n"])
        write(self.answer, [])
        with contextlib.redirect_stdout(io.StringIO()):
            wp.main(["--export", self.export, "--memories", self.notes, "--out", self.cards, "--model-cmd", self.cmd])
        self.assertEqual(os.listdir(self.cards), ["person-nate.json"])

    def test_dismiss_keeps_them_away(self):
        self.decide("dismiss", self.run_propose()[0]["n"])
        self.assertEqual([s["status"] for s in self.run_propose()], ["dismissed"])
        self.assertEqual(os.listdir(self.cards), [])


if __name__ == "__main__":
    unittest.main()
