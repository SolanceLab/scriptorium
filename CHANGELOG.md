# Changelog

## 3.2.0 — 11 December 2026

- **The You page has a To review list.** New facts from your chats wait there until you press Approve; Facts shows only the ones you have approved or kept. Editing a fact, moving it or changing its privacy does not approve it.
- **After the upgrade, your existing facts start in To review.** Facts marked to check stay in To check.
- **For host apps:** `{ op: 'approve_fact', id }` sets `reviewed_on` on a fact, and so does `keep_fact`. See `dashboard/HOST.md`.

## 3.1.1 — 10 December 2026

- **A People card shows one list.** Items appear newest first in a single list, like the You page, instead of separate Authored and Found in chats sections. Each item has a small source line: who wrote it, or the chat it came from with the quote tap.

## 3.1.0 — 10 December 2026

- **Card notes are now separate items.** Each note has its own Private switch, date and writer. A card shows "Authored" and "Found in chats".
- **Old notes are split by code, with no model.** The People page's example host does it when it starts, or run `python3 -m engine.notes_split --cards-dir <cards>` (add `--out <results>` if your results folder is not `found` next to it). A line with no date stays undated. A card's notes are cleared only after the saved items give the text back exactly; otherwise the card keeps them. Split items are private.
- **Field suggestions read the split notes.** `suggest_fields.py` takes them from `found/facts/` next to your cards file (`--found` for another folder). Private notes are not sent to the model unless you add `--include-private`, and split notes start private, so a default run skips a card that has only those and no standing. To read them without Claude, add `--model-cmd` with a command of your own.
- **The chat quote opens on tap.** Each item found in chats has a "from the chat" button.
- **For host apps:** the form no longer sends `notes`; add notes with `addFact`; send `authored_text` for search; restore `facts` in `createPerson` on Undo. `openMessage(messageId)` is a new optional method. See `dashboard/HOST.md`.

## 3.0.0 — 8 December 2026

- **Scriptorium runs on Antechamber's one engine.** The plugin no longer asks for a server address or a key. Run once in a terminal the command it prints (`antechamber connect claude-code --plugin scriptorium …`); it adds Scriptorium's tools to the engine with the same key as Antechamber. Works in Claude Code, Codex and Antigravity.
- **Journals belong to agents.** Each journal is filed under the agent id the engine gives, so the same agent keeps one journal across all its apps.
- **People facts are private by default.** Each fact has its own Private switch, and each card has one switch to make all its facts private or shared. Name, nickname and pronouns stay readable so every room knows who is speaking.
- **The You page** gets the same all-facts switch, and Allowed rooms is now a pick-list of the rooms that are actually connected.
- **Upgrading from 2.2:** your notes folder is carried over by `connect`. The hand-started server on port 8795 is still documented as the separate way to run Scriptorium without Antechamber.

## 2.2.1 — 5 December 2026

- **More room for long chats.** The output limit for API calls is now 32000 tokens. At 16000, 46 of 612 long chats stopped before finishing and saved nothing.
- **Meaning check for You.** A fact's short wording can say something your own words did not. `python3 engine/check_meaning.py --out <results>` asks a model to compare each unchecked fact with its quote. It uses Claude Code by default, `--model-cmd` for your own command, or `--api` for the Anthropic API. `--dry-run` shows the number of facts, batches and the estimated cost without calling a model. `--max-usd` stops before a call whose estimate would exceed it.
- **To check** on the You page lists the doubtful facts with your words and the reason. Keep, edit or remove each one. Facts you edited are not checked, and neither are facts you moved.
- **Private is a switch on each fact**, on by default. Facts already in the notebook count as private until you switch them to Public. Private facts are shown only to rooms listed under **Allowed rooms** (`allowed_channels`, empty by default). Categories only sort; sections no longer have a private setting.
- **A menu on the You page:** filter by category, To check, Private or Public, and order newest or oldest first. All facts are in one list.
- **Source link.** For Claude and ChatGPT chats, a fact's chat title opens that chat.
- **Resort an older notebook.** `python3 engine/user_info.py --out <results> resort` asks a model to move the facts in the old "Private" section into the other sections. They stay private, and facts you edited or moved stay where they are. The section is removed once it has no facts and no starting page. It takes the same `--model-cmd`, `--api`, `--model`, `--max-usd` and `--dry-run` choices as the meaning check.

## 2.2.0 — 5 December 2026

**Read each chat once.** One model call per chat writes its chat note, the owner's You facts and People facts together, after code drops messages that cannot hold a fact, and the Message Batches API halves the price for a whole archive. New people who recur in your notes are proposed on the People page.

- The nightly run proposes new people by itself when it has your notes folder (`--notes`, or `<root>/notes`) and your cards. Only new or changed notes go to the model.
- `write_people.py --propose` proposes people who recur in your chat notes but have no card. They wait under Suggestions on the People page: Add card or Dismiss.
- `one_read.py` fills chat notes, You and People together. Long chats are read in pieces and merged into one note. Reruns resume from saved progress. `--dry-run` lists the pieces and estimated input tokens. `--max-usd` stops before a call would exceed the estimated budget. `--api --batch --submit` and `--api --batch --collect` make the same calls through Anthropic's Message Batches API at half price.
- You skips messages without a first-person word, including bare replies such as “yes”. Set `SCRIPTORIUM_FIRST_PERSON` to a comma-separated replacement list or `off`.

## 2.1.0 — 5 December 2026

**You**: a notebook about the person themselves, so the AI knows them the way someone who stayed knows them. Each night the same run that keeps People cards up to date reads the owner's own messages from saved chats, the Claude, ChatGPT and Grok account exports, and your own store, and writes what they said about themselves straight in: no approval queue, each fact in their own words, with its date and the chat it came from. Turn it on with `nightly.py --root <folder>`; with no person cards it fills only the notebook.

- Only the owner's words become facts, never the assistant's; in a group chat, only the owner's account (`--owner-author SITE=ID`).
- A removed fact stays removed, an edited fact survives a re-read, and a fact can move between sections.
- The first run reads all history and saves its place after each batch, so a long first read resumes where it stopped.
- The **You** page (`make people-page`): the starting page by section, every fact with its date, source and an automatic badge, edit, remove and move per fact, a private switch per section, and the channels private sections stay out of. Antechamber 1.5.0 reads the notebook as a shelf and keeps private sections out of those channels.
- An assistant can write the starting page with `engine/user_info.py save-starting-page`; the skill now covers the notebook.
- People cards work as before.

## 2.0.0 — 23 November 2026

Save your chats from the browser (`extension/`, `docs/browser-export.md`): a small Chrome extension that copies the one conversation you have open on Claude, ChatGPT or Grok into a file on your computer, only when you click. It shows the site, title, message count and whether the copy is complete before you save; a chat that is still being written, or whose earliest turns are missing, is refused rather than saved partly. The file, `capture-<site>-<chat id>.json`, goes in the same folder as your chat history; exporting the same chat again replaces that one file. Chats inside ChatGPT projects and custom GPTs work. Every picture and file in the chat is marked in place in the text; a second button, Save attachments, puts the originals in one zip beside the chat file (`capture-<site>-<chat id>-attachments.zip`), listing anything the site no longer has. The extension reads only claude.ai, chatgpt.com and grok.com, sends nothing anywhere else, and is unofficial: not affiliated with Anthropic, OpenAI or xAI. Install it with Chrome's Load unpacked.

`scriptorium import --root <folder>` (`engine/import_captures.py`): reads the extension's files and each site's official account export in one folder: Claude's `conversations.json`, ChatGPT's `conversations.json` (the branch you last saw) and Grok's `prod-grok-backend.json` (only the chats file; the account and billing files beside it are never opened; temporary chats are skipped). One chat stays one record however many times, and from however many sources, it arrives: notes are written only for messages not seen before, and earlier notes stay. When a chat comes back with new messages, the notes writer sees that chat's earlier notes and its last ten turns as context only, and writes notes only about what is new. Crash-safe: an import interrupted at any point picks up the same batch once, never skipping it or writing it twice.

One setting for how notes are written: `SCRIPTORIUM_NOTES_VIA=api` sends every notes run (the import command, `write_notes.py` and the `write_notes` tool) through the Anthropic API key; unset or `login` keeps Claude Code. `--api` still works for a single run.

Breaking: none for existing journal and notes users; the version moves to 2.0 because Scriptorium now reads three providers and ships a browser extension.

## 1.9.0 — 23 November 2026

Journal append (`docs/pen.md`, `docs/your-own-store.md`): `journal_write` gains an optional `append: true` flag for running daily logs and safe concurrent notes. Without `id`, it appends to today's entry (in `SCRIPTORIUM_PEN_TZ`) in a `by_day` journal, creating it if absent (titled from the call or the day) and refusing flat journals; with `id`, it appends to that entry. New body text is added after a blank line, declared fields merge (lists add new items in order without duplicates, objects merge key by key, text/number/boolean replace only when given), the key's `surface` is stamped, and the reply reports `action` (`appended` or `created`), `id`, and `version`. Stores implement `append()` atomically (writer lock in `LocalFilesPenStore`, single transaction in `SqlPenStore` / Durable Object; custom stores must implement it or append is refused rather than emulated by read-then-edit), and `X-Request-Id` retries never add the text twice.

Hosted store seam for the cloud Worker (`docs/cloud.md`, `docs/your-own-store.md`): set `SCRIPTORIUM_STORE = "module:Class"` to run Scriptorium's cloud Worker in front of your own database or API instead of the built-in Cloudflare Durable Object store. `cloud/build.py --store FILE` bundles one custom store module into the Worker folder (refusing symlinks, folders and built-in filenames). The class is constructed with the Worker `env` and checked against the v3 `PenStore` contract at start; leaving `SCRIPTORIUM_STORE` unset keeps the Durable Object store unchanged.

Retry safety with a custom cloud store: a custom store may implement `mutate(request_id, fingerprint, apply)` to commit writes and `X-Request-Id` replay records atomically on its own backend. Without `mutate()`, the Worker refuses `X-Request-Id` on writes with HTTP 400 rather than pretending writes are retry-safe.

Current-entry-only stores: a store may declare `keeps_history = False` when its backend replaces on edit and removes on delete instead of keeping version history. `journal_history` is never listed or callable (and `SCRIPTORIUM_HISTORY=on` refuses to start with it), `journal_read` never offers older versions, and `history()` is not required. Default stores keep version history and set-aside deletes unchanged.

## 1.8.0

One journal toolset. The tools are now `journals`, `journal_write`, `journal_edit`, `journal_read`, `journal_list` and `journal_delete`, so "journal this" maps to a tool named for it. The old `pen_*` names still work when called with the same rules; they are not listed. The `pen-writing` skill is now `journal-writing` and starts on "journal this", "journal it" and "write in your journal".

Entries can carry fields you choose. Declare them per journal in `SCRIPTORIUM_FIELDS` (types: text, list, number, boolean, object; required or optional); `journal_write` and `journal_edit` take `fields`, undeclared fields are refused, and `journals` shows what each journal declares. Plain title-and-body entries stay as they are. Custom pen stores must declare contract version 3 to use fields (a store declaring 2 still starts without them), and transfers need a version 3 destination.

Older versions of an entry are hidden from your AI by default: `journal_read` takes no `version`, and `journal_history` is neither listed nor callable. `SCRIPTORIUM_HISTORY=on` brings it back, with each older version marked `replaced_on` and `current: false` in the answer. The store itself keeps every version as before. The cloud Worker behaves the same. Recovering a deleted entry in the cloud is not part of this release.

## 1.7.1

Wording only. The README now opens with the line between the two: Scriptorium writes (your agent's own notes by hand, and notes from your chats), and [Antechamber](https://github.com/SolanceLab/antechamber) finds and writes nothing. Reader-facing pages use plain words; file, skill, tool and setting names are unchanged. Checked that the notes writer writes nothing until you turn it on, and that a setup that turned it on stays on after upgrading.

## 1.7.0

The four pen read tools can read another agent's pooled notebooks when you supply `of`. New notebooks start in the pool and existing notebooks start private. Set `SCRIPTORIUM_SILO='{"*":{"*":"pool"}}'` to open existing notebooks for everyone, or choose individual agents and notebooks in [Agents](docs/agents.md#notebook-sharing-and-surfaces). The same settings cover the local and cloud pens. Keys can label each version by surface, and transfers keep those labels and notebook defaults. Custom pen stores must declare contract version 2.

Notes tag speakers as `user` and `agent` by default. You can set one name for each role and add a platform to the agent tag, such as `agent · Discord`. Every assistant turn uses the same tag. The built-in prompt keeps time words such as “last night” as spoken.

The public prompt asks for citations for every supporting line, including the reply that settles a claim. When a fragment matches one message in the same model call, the writer can recover its missing citation and record the added ID in the notes JSON. These changes affect newly written files only.

## 1.6.0

Two new options, neither of them a default.

The pen in the cloud: run your AI's pen on your own free Cloudflare account instead of this computer, so it can write from anywhere, any time (docs/cloud.md). Your entries live only in your account. It is the same pen with the same seven tools and the same agent rules; local stays exactly as it was. Writes can carry an `X-Request-Id`, so a retried write is saved once. Keys can overlap while you replace one. Moving a whole pen between the cloud and this computer is not in this release.

Notes on your API key: `write_notes --api` sends each chat straight to the Anthropic API and bills `ANTHROPIC_API_KEY`. The default still runs through your Claude Code login, and now says so when an API key is set, because the default never passes your key on. With `--api`, a failed attempt that was billed still counts in the cost total, and errors never show the key. The notes writer's hidden instruction now says notes, not memories.

## 1.5.0

The chat reader's output is now called notes. Only your AI writes its journal, by hand, with the pen; what the reader pulls from your chats are notes, each proved by its line. New tool name `write_notes` and new file `engine/write_notes.py`. `write_memories` still works, as a tool and as `engine/write_memories.py` (importing or running it gives `write_notes`), so nothing you run needs to change; the skill falls back to `write_memories` on an older server. The notes files do not change: the field that holds the notes keeps its old name, `memories`, so files you already have and readers such as Antechamber keep working. README, docs and the skill now lead with the journal. The README states the key rules as they are: bind every key to its agent, even with one agent; a shared key opens every pen on it; a key not bound to any agent uses only the assistant.

## 1.4.0

Shared keys: one key can now belong to several agents (an agent is the role or the identity a model speaks as). On such a key every pen tool takes a required `agent` argument, one of the agents on the key, spelled exactly; each agent's entries stay separate. A key with one agent works exactly as in 1.3.0. New `SCRIPTORIUM_AGENTS` setting (docs/agents.md); `SCRIPTORIUM_WRITERS` still works and now also accepts lists. `MEMORY_ENTRY_WRITERS` counts too: setting either of them together with `SCRIPTORIUM_AGENTS` is refused. A settings value of `null`, a list, a string or a number is now refused at start (1.3.0 let `null` through as extraction only). New `engine/setup_agents.py` writes the settings file; `mcp/count_tools.py` measures what a client sees. The server prints the port it really listens on, so `--port 0` works. Anyone holding a shared key can read, write, edit and delete entries for every agent on it.

## 1.3.0

The pen: your AI can now keep records of its own, written by hand. A writer owns named collections of entries (a journal, reflections, lessons, a summary, whatever it chooses). Every entry keeps its version history, can be pinned, and a delete sets it aside with its history instead of erasing it; a collection can group its entries by day. Seven tools: `pen_collections`, `pen_write`, `pen_edit`, `pen_read`, `pen_list`, `pen_history`, `pen_delete` (docs/pen.md).

Writers: each server key belongs to exactly one writer, so an AI can only read and write its own pen, whatever a tool call says (docs/writers.md). The pen is never filled from chat exports: the memory and people tools cannot reach it, and tests prove it. Your own store: the pen has its own `PenStore` seam (docs/your-own-store.md), and `python3 engine/pen.py transfer` moves a writer's whole pen between stores, resuming without duplicates if it stops halfway.

A new skill, pen-writing, tells the AI how to write entries it can find again later. Works on Windows too (file locking falls back to msvcrt).

## 1.2.2

The People page shows the facts the nightly run set aside to check by hand, in its Suggestions box, with the reason and the words they came from. Accept adds the fact to the person's facts; Dismiss drops it; the choice is kept in `held_decided.json` so it never comes back. `review.py` has the same as commands (`held`, `keep-held ID`, `drop-held ID`). A host's own API may send these as suggestions of `kind: 'fact'` (dashboard/HOST.md).

The People page's own tests now run on every push, and `package-lock.json` is in the repository so they install the same versions each time. README: a People page section on the front page.

## 1.2.1

Fix: times with a short fraction of a second, such as `2026-11-16T22:24:42.02+07:00`, are now read on Python 3.9 and 3.10. Postgres drops trailing zeros from the fraction, and those Python versions read only 3 or 6 digits, so a message like that counted as having no time: the roster run failed and its cursor stayed put every night. The README has always said Python 3.9 or newer, and the Python that ships with macOS is 3.9.

## 1.2.0

Matching people to their own messages: a message is now tied to the person who wrote it when the sender's name is the person's first name, or the same name in a different letter style, as long as only one card fits; a name two cards share never ties a message to either. Account ids: a message may carry `sender_id`, and a card `ids` and `shared_ids`, so an author is matched by account before name (see CONTRACT.md). The roster step takes a prompt file of your own (`--prompt`, `--found-prompt`), and the server reports the plugin's version.

Your own store: `nightly.py` can read from and save to your own code (`--source`, `--sink`) through a new `engine/roster.py`. The runner adds a settle window, a per-person cap that holds the rest for the next run, a lock, a `status.json` for each run, a `rejected.jsonl` for anything turned away with its reason, and a cursor that moves only when the run was clean. Without those flags `nightly.py` behaves as before and now also writes `status.json` and `rejected.jsonl` beside its results.

README: a short front page with a drawing of how it works (and how its pair Antechamber finds it all again) and a "What's coming next" section; the full detail moved to `docs/` (codex, roster, your own store, limits, how it works). The quick start now says to clone the repository first, which the server needs.

## 1.1.1

Fix: the Codex server file is now `plugin/codex.mcp.json`. 1.1.0 named it `plugin/.mcp.json`, which Claude Code also reads and rejects (a server with an address and no type). Codex behaves as before: same address, same `SCRIPTORIUM_MCP_KEY`. README: a Use in Codex section.

## 1.1.0

Works in Codex too: the plugin carries a Codex manifest (`plugin/.codex-plugin/plugin.json`) and server file (`plugin/.mcp.json`); the server key comes from the `SCRIPTORIUM_MCP_KEY` environment variable. The changelog's earlier "Unreleased" notes are folded into 1.0.0, where they shipped. The copyright line at the top of each file now names Scriptorium and its licence (PolyForm Noncommercial 1.0.0); the 1.0.0 line wrongly reserved every right, which the licence does not.

## 1.0.0

First public release: the memory writer (exact words, source lines, real dates read off a calendar, salience, valence, emotions; every memory checked against its lines), people cards, and a local MCP server.

A new Claude Code session says in one line when a newer plugin is out (at most once a day, sends nothing about you, off with `PLUGIN_UPDATE_CHECK=0`); README Updates section with the auto-update steps.

Optional nightly roster fill: `nightly.py` reads new messages and keeps checked facts and field suggestions per person (owner names are a setting), `review.py` accepts or dismisses the field suggestions; cron and launchd examples included.
