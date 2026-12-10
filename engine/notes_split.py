# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Split a card's free-text notes into authored items. Code only, no model.

    python3 -m engine.notes_split --cards-dir people
    python3 -m engine.notes_split --cards-dir people --dry-run

For each person-<key>.json with non-empty `notes`, the items are appended to OUT/facts/<key>.json, read back, and put
together again. If that check fails, the items this run added are taken out again. OUT is --out, or else the "found" folder next to the cards folder. The card's `notes` is cleared only when that gives the original text exactly; otherwise the card keeps
its notes and the reason is printed. Running it again never adds an item twice. --dry-run writes nothing.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import write_memories as wm  # noqa: E402
import review  # noqa: E402

_MON = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|"
        r"Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\b\.?")
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10,
          "nov": 11, "dec": 12}
_ISO = r"(\d{4})-(\d{2})-(\d{2})(?!\d)"
_DMY = r"(\d{1,2}) (%s) (\d{4})(?!\d)" % _MON
_BULLET = r"(?:[-*•][ \t]+)"
_MDY = r"(%s) (\d{1,2}),? (\d{4})(?!\d)" % _MON

STAMP_DMY = re.compile(_BULLET + r"?" + _DMY, re.I)
INNER_ISO = re.compile(r"(?<!\d)" + _ISO)
MERGED = re.compile(r"merged from duplicate row\b.*:\s*$", re.I)
STAMP_MDY = re.compile(_BULLET + r"?" + _MDY, re.I)
STAMP_ISO = re.compile(_BULLET + r"?\[?" + _ISO)
BULLETED = re.compile(_BULLET)
INNER_DMY = re.compile(r"(?<!\d)" + _DMY, re.I)


def _day(year, month, day):
    try:
        return datetime.date(int(year), int(month), int(day)).isoformat()
    except ValueError:
        return None


def _month(word):
    return MONTHS[word[:3].lower()]


def _stamp(text):
    """The date a line (without its indent) starts with, or None."""
    m = STAMP_ISO.match(text)
    if m:
        return _day(m.group(1), m.group(2), m.group(3))
    m = STAMP_DMY.match(text)
    if m:
        return _day(m.group(3), _month(m.group(2)), m.group(1))
    m = STAMP_MDY.match(text)
    if m:
        return _day(m.group(3), _month(m.group(1)), m.group(2))
    return None


def _inner(line):
    found = {_day(*m.groups()) for m in INNER_ISO.finditer(line)}
    found |= {_day(m.group(3), _month(m.group(2)), m.group(1)) for m in INNER_DMY.finditer(line)}
    found.discard(None)
    return found.pop() if len(found) == 1 else None


def _chunks(lines):
    """[(index of the first line, [lines], leading stamp or None)] in source order, plus any blank lines before them."""
    lead, chunks = [], []
    header_open = False          # under a "merged from ..." header, every undated line stays with it
    for i, line in enumerate(lines):
        body = line.strip()
        if not body:
            (chunks[-1][1] if chunks else lead).append(line)
            continue
        indented = line[0] in " \t"
        stamp = _stamp(line.lstrip())
        is_header = bool(MERGED.search(body))
        if stamp:                    # a dated line is its own item, indented or bulleted too
            chunks.append((i, [line], stamp))
            header_open = is_header
        elif is_header:
            chunks.append((i, [line], None))
            header_open = True
        elif chunks and (header_open or indented or BULLETED.match(line)):
            chunks[-1][1].append(line)
        else:
            chunks.append((i, [line], None))
            header_open = False
    return "".join(lead), chunks


def split_notes(notes_text, card_key=""):
    """The notes as authored items in source order. `lead`, `fact` and `sep` hold the original text between them.
    A line with no leading date and no single date inside it stays undated: `said_on` is empty."""
    lead, chunks = _chunks((notes_text or "").splitlines(keepends=True))
    items = []
    for n, (index, lines, stamp) in enumerate(chunks):
        raw = "".join(lines)
        fact = raw.rstrip()
        said_on = stamp or _inner(lines[0]) or ""
        before = lead if n == 0 else ""
        digest = hashlib.sha1("\0".join([str(card_key), str(index), before + raw]).encode("utf-8", "surrogatepass"))
        item = {"id": "note-" + digest.hexdigest()[:16], "fact": fact, "quote": "", "said_on": said_on,
                "origin": "authored", "author": "owner", "private": True, "sep": raw[len(fact):]}
        if before:
            item["lead"] = before
        items.append(item)
    return items


def rebuild(items):
    """The original text, from the items in order."""
    return "".join((it.get("lead") or "") + it["fact"] + (it.get("sep") or "") for it in items)


def check(notes_text, items):
    """True only when the items give back the notes exactly."""
    try:
        return rebuild(items) == notes_text
    except (AttributeError, KeyError, TypeError):
        return False


def _read_card(path):
    with open(path, encoding="utf-8") as f:
        card = json.load(f)
    if not isinstance(card, dict):
        raise ValueError("%s is not a card" % path)
    return card


def _pending(cards_dir):
    """(key, path) of every real card file."""
    for name in sorted(os.listdir(cards_dir)):
        path = os.path.join(cards_dir, name)
        if name.startswith("person-") and name.endswith(".json") and not os.path.islink(path):
            yield name[len("person-"):-len(".json")], path


def split_card(path, key, out, dry_run=False):
    """How many items the card's notes became (0: it has none). Raises ValueError and keeps the notes on any doubt."""
    card = _read_card(path)
    notes = card.get("notes")
    if not isinstance(notes, str) or not notes.strip():
        return 0
    key = review.safe_key(key)
    items = split_notes(notes, key)
    if not check(notes, items):
        raise ValueError("the split does not give the notes back exactly")
    if dry_run:
        return len(items)
    fpath, facts = review._read_facts(out, key, missing_ok=True)
    have = {f.get("id") for f in facts if isinstance(f, dict)}
    new = [it for it in items if it["id"] not in have]
    if new:
        os.makedirs(os.path.dirname(fpath), exist_ok=True)
        wm.write_atomic(fpath, facts + new)
    try:
        _, back = review._read_facts(out, key)
        saved = {f.get("id"): f for f in back if isinstance(f, dict)}
        if not check(notes, [saved.get(it["id"]) for it in items]):
            raise ValueError("the saved items do not give the notes back exactly")
    except (OSError, ValueError):
        if new:                      # take this attempt's rows out again, so the next run starts clean
            wm.write_atomic(fpath, facts)
        raise
    card = _read_card(path)
    if card.get("notes") != notes:
        raise ValueError("the notes changed while they were being split")
    card["notes"] = ""
    wm.write_atomic(path, card)
    return len(items)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="notes_split", description=__doc__.splitlines()[0])
    ap.add_argument("--cards-dir", required=True, help="the folder of person cards")
    ap.add_argument("--out", help="the nightly run's folder, where facts/<key>.json lives (default: found, next to the cards folder)")
    ap.add_argument("--dry-run", action="store_true", help="say what would be split; write nothing")
    a = ap.parse_args(argv)
    if not a.out:
        a.out = os.path.join(os.path.dirname(os.path.abspath(a.cards_dir)), "found")
    if not os.path.isdir(a.cards_dir):
        print("notes_split: no folder %s" % a.cards_dir, file=sys.stderr)
        return 1
    failed = saved = 0
    for key, path in _pending(a.cards_dir):
        try:
            if a.dry_run:
                n = split_card(path, key, a.out, dry_run=True)
            else:
                with review.RunLock(a.out, review.LOCK_WAIT):
                    n = split_card(path, key, a.out)
        except (OSError, ValueError, review.Busy) as e:
            failed += 1
            print("notes_split: %s keeps its notes: %s" % (key, e), file=sys.stderr)
            continue
        if n:
            saved += n
            print("%s: %d %s%s" % (key, n, "item" if n == 1 else "items", " (dry run)" if a.dry_run else ""))
    if saved and not a.dry_run:
        print("saved in %s" % os.path.join(a.out, "facts"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
