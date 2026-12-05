# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""The nightly run proposing new people from new notes only, with a fake model and invented people.
Run: python3 -m unittest test_propose_nightly -v"""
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

# Answers a people call with one item per name it knows in the memory lines it was sent; any other call with [].
MODEL = r'''
import json, os, re, sys
prompt = sys.stdin.read()
if "Memories, oldest first:" not in prompt:
    print("[]"); sys.exit()
sent = prompt.split("Memories, oldest first:\n", 1)[1]
with open(%(log)r, "a") as f:
    f.write(json.dumps(sent) + "\n")
if os.path.exists(%(fail)r):
    sys.exit(1)
items = []
for mid, day, text in re.findall(r"^(M\d+) \[([^\]]*)\] (.*)$", sent, re.M):
    for name in ("Zed", "Nathan"):
        if re.search(r"\b%%s\b" %% name, text):
            items.append({"person": name, "aspect": "news", "summary": "%%s was mentioned (%%s)." %% (name, day),
                          "memories": [mid], "aka": ["Nate"] if name == "Nathan" else []})
print(json.dumps(items))
'''


def write(path, obj):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f)


def read(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class NightlyPropose(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d = tmp.name
        self.export, self.notes = os.path.join(d, "conversations.json"), os.path.join(d, "notes")
        self.cards, self.out = os.path.join(d, "people"), os.path.join(d, "found")
        self.log, self.fail = os.path.join(d, "calls.log"), os.path.join(d, "fail")
        for p in (self.notes, self.cards):
            os.makedirs(p)
        # one card, so the roster step has someone to run for
        write(os.path.join(self.cards, "person-rosa.json"), {"title": "Rosa (person card)", "memories": []})
        model = os.path.join(d, "model.py")
        with open(model, "w", encoding="utf-8") as f:
            f.write(MODEL % {"log": self.log, "fail": self.fail})
        self.cmd = shlex.join([sys.executable, model])
        self.convs = []
        self.note("c0", "2026-03-01", "Rain all week.")     # an older chat that names nobody

    def note(self, cid, day, text):
        lid = "u-" + cid
        self.convs.append({"uuid": cid, "created_at": day + "T10:00:00Z", "chat_messages": [
            {"uuid": lid, "sender": "human", "text": text, "created_at": day + "T10:00:00Z"}]})
        write(self.export, self.convs)
        write(os.path.join(self.notes, cid + ".json"), {"conversation_id": cid, "session_date": day, "memories": [
            {"summary": text, "excerpt": text, "source_line_ids": [lid], "source_session_date": day}]})

    def night(self, code=0):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            rc = nightly.main(["--export", self.export, "--cards", self.cards, "--out", self.out,
                               "--notes", self.notes, "--model-cmd", self.cmd])
        self.assertEqual(rc, code, said.getvalue())
        return said.getvalue()

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as f:
            return [json.loads(line) for line in f]

    def suggestions(self):
        path = os.path.join(self.out, "suggestions.json")
        return [s for s in read(path) if s.get("kind") == "person"] if os.path.exists(path) else []

    def status(self):
        return read(os.path.join(self.out, "status.json"))

    def test_a_single_chat_is_not_sent(self):
        os.remove(os.path.join(self.notes, "c0.json"))
        self.note("c1", "2026-04-03", "Zed likes tea.")
        self.assertIn("new people proposed: 0", self.night())
        self.assertEqual(self.calls(), [])

    def test_no_new_notes_no_model_call(self):
        self.note("c1", "2026-04-03", "Zed likes tea.")
        self.night()
        self.assertEqual(len(self.calls()), 1)
        said = self.night()
        self.assertEqual(len(self.calls()), 1)
        self.assertIn("new people proposed: 0", said)

    def test_later_second_note_proposes_and_model_sees_only_it(self):
        self.note("c1", "2026-04-03", "Zed likes tea.")
        self.assertIn("new people proposed: 0", self.night())       # one conversation is not enough
        self.assertEqual(self.suggestions(), [])
        self.note("c2", "2026-05-12", "Zed moved house.")
        said = self.night()
        self.assertIn("new people proposed: 1", said)
        self.assertEqual(self.status()["new_people_proposed"], 1)
        self.assertIn("Zed moved house.", self.calls()[-1])
        self.assertNotIn("Zed likes tea.", self.calls()[-1])
        self.assertEqual([(s["name"], s["status"], s["mentions"]) for s in self.suggestions()],
                         [("Zed", "pending", 2)])

    def test_an_older_note_using_the_nickname_counts(self):
        self.note("c1", "2026-04-03", "Nate baked a cake.")
        self.night()
        self.note("c2", "2026-05-12", "Nathan, also called Nate, got a dog.")
        self.night()
        self.assertEqual([s["name"] for s in self.suggestions()], ["Nathan"])

    def test_dismissed_person_is_not_proposed_again(self):
        self.note("c1", "2026-04-03", "Zed likes tea.")
        self.note("c2", "2026-05-12", "Zed moved house.")
        self.night()
        with contextlib.redirect_stdout(io.StringIO()):
            review.main(["--out", self.out, "--cards", self.cards, "dismiss", str(self.suggestions()[0]["n"])])
        self.note("c3", "2026-06-01", "Zed got a job.")
        self.assertIn("new people proposed: 0", self.night())
        self.assertEqual([s["status"] for s in self.suggestions()], ["dismissed"])

    def test_failing_step_keeps_earlier_results_and_retries(self):
        self.note("c1", "2026-04-03", "Zed likes tea.")
        self.note("c2", "2026-05-12", "Zed moved house.")
        open(self.fail, "w").close()
        said = self.night()
        self.assertIn("new people step failed (model call)", said)
        st = self.status()
        self.assertEqual((st["ok"], st["cursor_moved"], st["new_people_error"]), (True, True, "model call"))
        self.assertTrue(os.path.exists(os.path.join(self.out, "cursor.json")))
        self.assertFalse(os.path.exists(os.path.join(self.out, "propose-cursor.json")))
        os.remove(self.fail)
        self.assertIn("new people proposed: 1", self.night())

    def test_root_notes_folder_is_found_and_checked_against_saved_chats(self):
        self.note("c1", "2026-04-03", "Zed likes tea.")
        self.note("c2", "2026-05-12", "Zed moved house.")
        with contextlib.redirect_stdout(io.StringIO()):
            line, _ = nightly.run(self.export, self.cards, self.out, model_cmd=self.cmd,
                                  root=os.path.dirname(self.export))
        self.assertIn("new people proposed: 1", line)


if __name__ == "__main__":
    unittest.main()
