# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""The owner notebook. The CLI and dashboard use the same locked mutations."""

import argparse
import json
from pathlib import Path
import sys
import uuid

import roster as rr
from write_notes import write_atomic


PRIVATE = "private"
DEFAULT_SECTIONS = (
    ("about", "About me"), ("work", "Work and projects"),
    ("interests", "Interests"), ("preferences", "Preferences"),
    ("routines", "Routines"), (PRIVATE, "Private"),
)


def read(out):
    empty = {
        "sections": [{"id": key, "name": name, "private": key == PRIVATE, "starting_page": ""}
                     for key, name in DEFAULT_SECTIONS],
        "facts": [], "removed": [], "excluded_channels": [], "processed": [],
    }
    doc = rr.read_json(Path(out) / "you.json", empty)
    if not isinstance(doc, dict) or any(not isinstance(doc.get(k), list) for k in empty):
        raise rr.RosterError("invalid notebook")
    return doc


def view(doc):
    return {key: doc[key] for key in ("sections", "facts", "excluded_channels")}


def update(out, change):
    """Read the latest notebook under lock and replace it in one operation."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    with rr.Lock(str(out / ".you.lock")):
        doc = read(out)
        result = change(doc)
        write_atomic(out / "you.json", doc)
    return result


def find(entries, key, kind):
    entry = next((entry for entry in entries if entry["id"] == key), None)
    if entry is None:
        raise rr.RosterError("unknown " + kind)
    return entry


def nonempty(value, label):
    if not isinstance(value, str) or not value.strip():
        raise rr.RosterError(label + " is required")
    return value.strip()


def unique_name(sections, value, except_id=None):
    name = nonempty(value, "section name")
    if any(s["name"].casefold() == name.casefold() and s["id"] != except_id for s in sections):
        raise rr.RosterError("a section already has that name")
    return name


def apply(doc, patch):
    if not isinstance(patch, dict):
        raise rr.RosterError("expected a notebook change")
    op = patch.get("op")
    key = patch.get("id")
    if op == "add_section":
        name = unique_name(doc["sections"], patch.get("name"))
        doc["sections"].append({"id": uuid.uuid4().hex, "name": name, "private": True, "starting_page": ""})
    elif op == "update_section":
        section = find(doc["sections"], key, "section")
        if "name" in patch:
            section["name"] = unique_name(doc["sections"], patch["name"], key)
        if "private" in patch:
            if type(patch["private"]) is not bool or (key == PRIVATE and not patch["private"]):
                raise rr.RosterError("the fallback section must stay private")
            section["private"] = patch["private"]
    elif op == "save_starting_page":
        section = find(doc["sections"], key, "section")
        if not isinstance(patch.get("text"), str):
            raise rr.RosterError("starting page text must be a string")
        section["starting_page"] = patch["text"]
    elif op == "set_excluded_channels":
        channels = patch.get("channels")
        if not isinstance(channels, list):
            raise rr.RosterError("expected a list of channel names")
        doc["excluded_channels"] = list(dict.fromkeys(nonempty(c, "channel name") for c in channels))
    elif op in ("edit_fact", "move_fact", "remove_fact"):
        fact = find(doc["facts"], key, "fact")
        if op == "remove_fact":
            doc["facts"].remove(fact)
            doc["removed"].append({k: fact[k] for k in ("id", "section", "source", "quote", "message_keys")})
        elif op == "edit_fact":
            fact.update(fact=nonempty(patch.get("text"), "fact text"), status="edited")
        else:
            section = find(doc["sections"], patch.get("section"), "section")
            fact.update(section=section["id"], status="edited")
    else:
        raise rr.RosterError("unknown notebook change")
    return view(doc)


def save(out, patch):
    return update(out, lambda doc: apply(doc, patch))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, help="nightly output folder")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("show")
    commands.add_parser("change", help="apply a notebook change from JSON on stdin")
    starting = commands.add_parser("save-starting-page", help="replace one named section's starting page from stdin")
    starting.add_argument("section", help="section id (see show)")
    args = parser.parse_args(argv)
    try:
        if args.command == "show":
            doc = view(read(args.out))
        elif args.command == "change":
            doc = save(args.out, json.load(sys.stdin))
        else:
            save(args.out, {"op": "save_starting_page", "id": args.section, "text": sys.stdin.read()})
            return 0
    except rr.LockHeld:
        print("Notebook is busy. Try again.", file=sys.stderr)
        return 1
    except (OSError, ValueError, rr.RosterError) as e:
        print(str(e), file=sys.stderr)
        return 1
    print(json.dumps(doc, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
