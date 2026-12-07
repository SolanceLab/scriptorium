Scriptorium's MCP tools: the journal tools, write_notes / write_memories / write_people, and reading People and You.

## The default: served by the engine

`engine_extension.py` mounts the tools on the engine's local service (Antechamber) at `POST /mcp/scriptorium`, so one
engine serves Antechamber and Scriptorium together. In the engine's settings file:

    [service]
    extensions = ["engine_extension:register"]   # with this folder on the engine's import path

    [scriptorium]
    root = "~/scriptorium"   # the one folder the tools may read and write
    cards = "people"         # person cards, inside root
    out = "found"            # the nightly run's folder, inside root

- Every call needs a room key from the engine (`Authorization: Bearer <room key>`, badge in `X-Antechamber-Badge`).
  No key, an unknown key or a cancelled key is refused.
- The agent that writes is the one on the badge. An `agent` named in a call is ignored. A write needs a badge.
- Journal tools (`journal_write`, `journal_edit`, `journal_delete` and the reads) need only a badge. Each agent gets
  its own journals, the same ones from every room its badges are in, and never another agent's.
- `write_notes`, `write_memories` and `write_people` read exports and write folders, so they need a room with private
  access as well as a badge. Other rooms are told the tool does not exist. Notes carry the badge's agent as their owner.
- `people_read` and `you_read` give private facts only to rooms with private access. Other rooms get who a person is
  (name, nicknames, pronouns, accounts, chat ids) and the shared facts.
- The route is local only. The engine's remote door admits `POST /mcp` alone.

## The old way: the standalone server

`server.py` run alone, for installs from before the engine. It listens on 127.0.0.1 with its own key and talks to the
writers next to it. The key and the folder are settings; it refuses to start without a key. It keeps working, and the
upgrade moves its installs to the engine.

    SCRIPTORIUM_MCP_KEY=<a long random key> python3 mcp/server.py --root ~/scriptorium
