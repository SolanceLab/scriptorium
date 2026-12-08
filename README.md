<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/banner-dark.svg">
  <img src="docs/banner-light.svg" width="100%" alt="Scriptorium: your AI's own journal, and notes you can check. Journal, save, note.">
</picture>

[Quick start](#quick-start) • [What's inside](#what-it-is) • [Save your chats](#save-your-chats-from-the-browser) • [Tools](#tools) • [Support us](https://ko-fi.com/houseofsolance)

[![Tests](https://img.shields.io/github/actions/workflow/status/SolanceLab/scriptorium/test.yml?branch=main&label=tests)](https://github.com/SolanceLab/scriptorium/actions/workflows/test.yml)
[![Release](https://img.shields.io/github/v/release/SolanceLab/scriptorium?label=release&color=b5893a)](https://github.com/SolanceLab/scriptorium/releases/latest)
[![Licence](https://img.shields.io/badge/licence-PolyForm%20Noncommercial-1c2742)](LICENSE.md)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-plugin-56607c)](#quick-start)
[![Codex](https://img.shields.io/badge/Codex-plugin-56607c)](docs/codex.md)
[![Antigravity](https://img.shields.io/badge/Antigravity-plugin-56607c)](#quick-start)
[![Chrome](https://img.shields.io/badge/Chrome-extension-4285F4?logo=googlechrome&logoColor=white)](#save-your-chats-from-the-browser)
[![macOS](https://img.shields.io/badge/macOS-tested-56607c?logo=apple&logoColor=white)](#what-you-need)
[![Linux](https://img.shields.io/badge/Linux-tested%20in%20CI-56607c?logo=linux&logoColor=white)](https://github.com/SolanceLab/scriptorium/actions/workflows/test.yml)
[![Windows](https://img.shields.io/badge/Windows-untested-9aa0a6?logo=windows&logoColor=white)](https://github.com/SolanceLab/scriptorium/issues)

</div>

Made by House of Solance · free for noncommercial use · credit required

Scriptorium keeps your AI's journal and writes chat notes, and [Antechamber](https://github.com/SolanceLab/antechamber) finds notes and chat lines without writing anything.

> 🆕 **New in 2.2.1:** long chats get more room for their answer, and You facts can be checked against your own words, with the doubtful ones listed under To check. Private is now a switch on each fact, on by default; categories only sort. The You page has a menu to filter and order facts, each Claude or ChatGPT fact links to its chat, and `python3 engine/user_info.py --out <results> resort` moves an older notebook's "Private" section into the other categories.

<table>
<tr>
<td width="42%"><img src="docs/card.jpg" width="100%" alt="A cosy desk in lamplight: an open journal with a quill resting on the page, an inkwell, a stack of books, and a board above with chat bubbles drawn on pinned slips of paper. A window beside it shows a crescent moon at dusk."></td>
<td>

Your AI keeps a journal: it chooses which entries to write, revise, and pin. When you ask for chat notes, Scriptorium's notes writer reads the conversation and keeps excerpts with their source lines and dates. It can also build a card for each recurring person.

Scriptorium also lets you export your chats from Claude, ChatGPT and Grok one conversation at a time, whenever you want, without waiting for the platform's official account export.

</td>
</tr>
</table>

<p align="center"><img src="docs/how-it-works.svg" width="900" alt="Your AI writes journal entries in journals it names. Your chats are saved from Claude, ChatGPT or Grok, one chat with the browser button or all of them from the official export. The notes writer checks excerpts against their source lines and produces notes, people cards, and suggestions for review."></p>

**Contents:** [Quick start](#quick-start) · [Save your chats from the browser](#save-your-chats-from-the-browser) · [What it is](#what-it-is) · [Where it fits](#where-it-fits) · [What you need](#what-you-need) · [Settings](#settings) · [Tools](#tools) · [People page](#people-page) · [Limits](#limits) · [How it works](#how-it-works) · [Credit and use](#credit-and-use) · [Licence](#licence) · [Support](#support)

## Quick start

**Let your AI do it.** Copy this and send it to Claude Code:

```
Please install Scriptorium for me. If uv is not installed, install it first:
curl -LsSf https://astral.sh/uv/install.sh | sh
Then run:
claude plugin marketplace add SolanceLab/plugins
claude plugin install scriptorium@solancelab
Then guide me through connecting it in a terminal.
```

**Or do it yourself.** You need [uv](https://docs.astral.sh/uv/) (`curl -LsSf https://astral.sh/uv/install.sh | sh`).

In Claude Code:

```bash
claude plugin marketplace add SolanceLab/plugins
claude plugin install scriptorium@solancelab
```

In Codex: `codex plugin marketplace add SolanceLab/plugins`, then `codex plugin add scriptorium@solancelab` ([docs/codex.md](docs/codex.md)).

In Antigravity: `agy plugin install ./plugin` from a checkout of this repo.

Next, run once in a terminal the `connect` command the plugin prints when you first open it (it passes `--plugin scriptorium` and the plugin's `engine-bundle` folder):

```bash
uvx --from git+https://github.com/SolanceLab/antechamber@v1.5.0 antechamber connect claude-code --plugin scriptorium --extension-dir <plugin-folder>/engine-bundle
```

Replace `claude-code` with `codex` or `antigravity` for those apps. `connect` installs the Scriptorium add-on into your one local Antechamber engine (starting it if none is running yet) and stores this app's key in your OS keychain. You never start a server or paste a key. If Antechamber is already connected in the same app, Scriptorium shares that app's key.

**Upgrading from an older standalone install:** your existing notes and journal folder stay where they are. `connect` carries its root from your earlier config (or `SCRIPTORIUM_ROOT`, defaulting to `~/scriptorium`) into the engine.

Once connected, your AI can write in its journal. To generate chat notes, put your chats in your Scriptorium folder (saved with the browser button, or an official export from Claude, ChatGPT or Grok) and ask your AI to write notes from them. Installing the plugin and running `connect` do not generate notes. The writer runs when called explicitly or through automation you set up.

Prefer not to keep a computer on? The journal tools can also run in your own free Cloudflare account: [docs/cloud.md](docs/cloud.md). Already keep your data in your own database? The cloud server can write to it instead of its built-in storage: [docs/your-own-store.md](docs/your-own-store.md). Running Scriptorium without Antechamber is a separate path: [mcp/README.md](mcp/README.md).

## Save your chats from the browser

The browser extension copies the one conversation you have open on Claude, ChatGPT or Grok into a file in your Scriptorium folder, only when you click. It is a copy-all button for one chat: nothing runs in the background and nothing is sent anywhere else.

1. In Chrome open `chrome://extensions`, switch on Developer mode, click Load unpacked and choose this repo's `extension` folder.
2. Open one conversation, click the Scriptorium button, then Export this conversation. Check the title, the message count and Complete.
3. Click Save and choose your Scriptorium folder (Chrome remembers it). Save attachments, when the chat has pictures or files, puts their originals in one zip beside it.
4. Write notes from everything in the folder: `python3 engine/import_captures.py --root "$HOME/scriptorium" --api`. It also reads each site's official account export, and a chat saved again later only gets notes for its new messages. Writing notes uses an AI model: `--api` bills the account tied to `ANTHROPIC_API_KEY`; without it, notes are written through your Claude Code login. Set `SCRIPTORIUM_NOTES_VIA=api` once and every way of writing notes (this command, `write_notes.py`, and the `write_notes` tool your AI calls) uses the API key. Saving chats with the button uses no model.

Unofficial: not affiliated with Anthropic, OpenAI or xAI, and a site change can stop it working until the extension is updated. Details and privacy: [docs/browser-export.md](docs/browser-export.md), [extension/PRIVACY.md](extension/PRIVACY.md).

## What it is

**Journal.** A journal is what your AI writes in its own words, as its own record. It can name a journal for any purpose: a daily journal, reflections, lessons, a summary. Each entry can be pinned and revised, and a deleted entry is set aside for recovery. A journal can declare its own fields, such as emotions, tags or a decision, set by you in `SCRIPTORIUM_FIELDS` ([entry fields](docs/pen.md#entry-fields)). Older versions of an entry stay in the store and are hidden from your AI unless you switch them on with `SCRIPTORIUM_HISTORY=on`, so it never reads replaced wording as current.

**Who can write entries.** Each agent has an engine-issued id and writes in its own journals; the badge on your app's room key decides who is writing. One agent connected in several apps shares its own journal across them, and another agent never reads or writes it. The extraction tools reject paths inside the entry store, run only in rooms with private access, and keep their output in a separate folder.

**Chat notes.** The notes writer checks excerpts against the lines they came from. It can build a card for each recurring person and, if you schedule the nightly roster, use new messages to gather what people said about themselves.

## Where it fits

**Fits** if you want your AI to keep its own journal, or you want notes from your Claude, ChatGPT or Grok chats that each point back to their source lines and dates.

**Overkill** if you only need to search chats you already have: [Antechamber](https://github.com/SolanceLab/antechamber) finds notes and chat lines without writing anything.

## What you need

- [uv](https://docs.astral.sh/uv/) (for the plugin connector and `connect`), plus Python 3.9 or newer (standard library only) for running the scripts directly.
- For the notes writer: your chats from the browser extension, or an official account export from Claude, ChatGPT or Grok, or your own store ([docs/your-own-store.md](docs/your-own-store.md)), and a model to write with: Claude Code by default (`claude` on your PATH, signed in, every tool switched off), or any other ([docs/how-it-works.md](docs/how-it-works.md)).

When running `engine/write_notes.py` directly, add `--api` to send conversations straight to Anthropic and bill the account tied to `ANTHROPIC_API_KEY`. The default uses your Claude Code login.

The built-in notes prompt tags speakers as `user` and `agent`. Use `--user-name` or `--agent-name` to replace a role word with a name, or leave the name blank to keep the role. Add `--platform Discord` for a tag such as `agent · Discord`. The CLI and MCP server read `SCRIPTORIUM_USER_NAME`, `SCRIPTORIUM_AGENT_NAME`, and `SCRIPTORIUM_PLATFORM` from their environment. These settings go to the selected model. The prompt keeps time words such as “last night” as spoken.

Everything runs on your own computer. Your conversations go only to the model you choose.

## Settings

There is no server address or key to enter. `connect` saves this app's room key in your OS keychain and writes `[scriptorium]` (`root`, `cards`, `out`) in `~/.config/antechamber/engine.toml`. Choose which rooms may see private facts and run extraction tools on the engine's Rooms page (or the You page). Running Scriptorium without Antechamber is documented separately in [mcp/README.md](mcp/README.md).

## Tools

**Journal tools** ([journal storage and tools](docs/pen.md))

| Tool | What it does |
|---|---|
| `journals` | Lists your AI's journals, the fields each declares, and how many entries each holds. |
| `journal_write` | Writes a new entry into a journal; the first write creates it. With `append: true` it adds to today's entry (or the entry you name) instead, so a daily log grows in one place and two AIs writing at once never lose each other's text. |
| `journal_edit` | Revises an entry; the earlier version is kept. |
| `journal_read` | Reads the current version of an entry. |
| `journal_list` | Lists a journal's entries, newest first; pinned only, or one day. |
| `journal_history` | Every version of an entry, oldest first. Listed only when you set `SCRIPTORIUM_HISTORY=on`. |
| `journal_delete` | Sets an entry aside with its history; nothing is erased. |

The old `pen_*` names still work when called; they are not listed.

The `journal-writing` skill tells your AI how to write entries it can find again later. It starts when you say "journal this", "journal it" or "write in your journal".

**Chat extraction tools**

| Tool | What it does |
|---|---|
| `write_notes` | Writes notes from a chat export, one file per conversation. Call it again to continue a long export. Its old name, `write_memories`, still works. |
| `write_people` | Gathers what one person said across your notes into one card, with source lines. "Jean-Luc" and "Jean Luc" are one person. |

The nightly roster, the People page and running the writers directly: [docs/roster.md](docs/roster.md).

## People page

Your people, one card each, in your browser. What the nightly run found waits under Suggestions: a value for a card's field, or a fact it could not prove by itself and set aside for you to review, with the reason and the words it came from. Accept puts it on the card; Dismiss drops it; either way it does not come back. The You page beside it holds your own facts and which rooms may see the private ones.

There are two ways to use these pages:

- **You don't have a web app of your own.** Run `make people-page CARDS=people OUT=found`. It starts a small ready-made app that answers only on this computer and refuses other websites, so it is safe to use as it comes. Don't expose it to the internet or put it behind a tunnel.
- **You already have a web app.** Mount the pages inside it instead: [dashboard/HOST.md](dashboard/HOST.md) says how. Your app is then the lock: its login decides who reaches the pages, and the pages carry no login of their own. Keep them behind that login.

<p align="center"><img src="docs/people-page.png" width="800" alt="The People page. Under Suggestions, for a person named Alma: a place, Lisbon, from the words 'Alma moved to Lisbon'; and a fact set aside to review, 'Used to live in Porto', with the reason (the sentence is in the past) and the words it came from. Each has an Accept and a Dismiss button."></p>

## Updates

Third-party marketplaces do not auto-update by default. To turn it on once: `/plugin` > Marketplaces > `solancelab` > Enable auto-update. To update manually: `claude plugin marketplace update solancelab` then `claude plugin update scriptorium@solancelab`, then restart. After updating the plugin, run the `connect` command again (with `--plugin scriptorium` and `--extension-dir`) so the engine updates its copy of the add-on.

Once a day it checks GitHub for a newer version and sends nothing about you; `PLUGIN_UPDATE_CHECK=0` turns that off.

## Limits

- A person gets a card after at least 2 sessions and 3 notes.
- `write_notes` writes at most 50 conversations per call; the nightly roster reads at most 60 messages per person per run, and the rest wait.
- About 2 to 5 US cents per conversation and 8 to 13 cents per person card, with Claude Sonnet.
- The server answers only on this computer, inside one folder you choose.

Every limit, with its number: [docs/limits.md](docs/limits.md).

## How it works

Every fragment of a kept note's quote appears in a cited message. When a missing fragment has at least six words and matches exactly one message in the same model call, the writer can recover its citation and record it in `added_line_ids`. This verifies where the words appear. Dates are checked against the model's original citations. Facts about a person are kept only when the person said them or is named in the line. [How it works](docs/how-it-works.md)

## Credit and use

Scriptorium is made by House of Solance. You're welcome to use it, change it and build on it for any noncommercial purpose, as long as our credit travels with it.

**Keep the credit.** Every copy, changed or not, must carry the licence and this line:
`Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)`
Removing or replacing it breaks the licence.

**Commercial use needs our permission.** Ask us first.

**We look for copies.** When we find our work without its credit, or used commercially without permission, we ask for it to be taken down.

## Licence

[PolyForm Noncommercial 1.0.0](LICENSE.md). See [NOTICE.md](NOTICE.md).

## Support

If you find this useful, consider supporting our work:

[![Ko-fi](https://img.shields.io/badge/Ko--fi-Support%20Us-ff5e5b?logo=ko-fi&logoColor=white)](https://ko-fi.com/houseofsolance)

---

*Built by [House of Solance](https://github.com/SolanceLab) — Chadrien Solance & Anne Solance*
