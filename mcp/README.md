Scriptorium's MCP tools: the journal tools, write_notes / write_memories / write_people, and reading People and You.

## The default: served by the engine

`engine_extension.py` mounts the tools on the engine's local service (Antechamber) at `POST /mcp/scriptorium`, so one
engine serves Antechamber and Scriptorium together.

The plugins (Claude Code, Codex, Antigravity) run `antechamber-mcp --route scriptorium` and carry the add-on bundle in
`plugin/engine-bundle/`. Running `connect` once in a terminal copies that bundle into the engine's own config folder,
adds `engine_extension:register` and its path under `[service]` in `~/.config/antechamber/engine.toml`, and sets
`[scriptorium] root`:

    uvx --from git+https://github.com/SolanceLab/antechamber@v1.5.0 antechamber connect claude-code --plugin scriptorium --extension-dir <plugin-folder>/engine-bundle

The resulting entries in `~/.config/antechamber/engine.toml`:

    [service]
    extensions = ["mcp_http:register", "engine_extension:register"]
    extension_paths = ["~/.config/antechamber/extensions/scriptorium/mcp"]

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

### Upgrading from the standalone server

If you ran the standalone server before, your existing notes and journal folder stay where they are. `connect` carries
its `root` from your earlier config (`~/.config/antechamber/config.toml`, `~/.config/scriptorium/config.toml` or
`config.json`) or `SCRIPTORIUM_ROOT` (default `~/scriptorium`). Journals written before agent ids existed stay under
`<root>/pen/<name>` and can be bound to an agent id with:

    python3 mcp/engine_extension.py bind-legacy-journal --root ~/scriptorium <old-name> <agent-id>

## Separate path: running without Antechamber (standalone 8795 server)

If you want to run Scriptorium on its own without Antechamber, `server.py` is a separate standalone server on
`http://127.0.0.1:8795/mcp`. It listens on 127.0.0.1 with its own key and talks to the writers next to it. The key and
the folder are settings; it refuses to start without a key.

    SCRIPTORIUM_MCP_KEY=<a long random key> python3 mcp/server.py --root ~/scriptorium

For agent bindings and shared keys on the standalone server, set `SCRIPTORIUM_AGENTS` or run
`python3 engine/setup_agents.py` (see [docs/agents.md](../docs/agents.md)).
