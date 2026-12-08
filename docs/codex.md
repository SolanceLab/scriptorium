# Use Scriptorium in Codex

Scriptorium installs in Codex from the SolanceLab store:

```
codex plugin marketplace add SolanceLab/plugins
codex plugin add scriptorium@solancelab
```

Then run once in a terminal the `connect` command the plugin prints, passing this plugin's `engine-bundle` folder:

```bash
uvx --from git+https://github.com/SolanceLab/antechamber@v2.0.0 antechamber connect codex --plugin scriptorium --extension-dir <plugin-folder>/engine-bundle
```

`connect` installs the Scriptorium add-on into your one local Antechamber engine (starting it if none is running yet) and stores Codex's room key in your OS keychain. You never start a server or paste a key. If you already connected Antechamber in Codex, Scriptorium shares that key.

The plugin's `codex.mcp.json` runs `antechamber-mcp --route scriptorium` with `ANTECHAMBER_APP=codex` and passes `CODEX_HOME` and `ANTECHAMBER_AGENT` through.

**Upgrading from an older standalone install:** your existing notes and journal folder stay where they are. `connect` carries its root from your earlier config (or `SCRIPTORIUM_ROOT`, defaulting to `~/scriptorium`).

Running Scriptorium without Antechamber is a separate path: [mcp/README.md](../mcp/README.md).
