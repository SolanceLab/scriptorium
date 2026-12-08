# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Plugin engine-bundle, three-app connector manifests (Claude Code, Codex, Antigravity), and connect-only docs."""
import ast
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PLUGIN = os.path.join(ROOT, "plugin")
BUNDLE = os.path.join(PLUGIN, "engine-bundle")
EXPECTED_PIN = "git+https://github.com/SolanceLab/antechamber@v1.5.0"
EXPECTED_ARGS = ["--from", EXPECTED_PIN, "antechamber-mcp", "--route", "scriptorium"]

sys.path.insert(0, os.path.join(ROOT, "mcp"))
import build_bundle  # noqa: E402


def _read_json(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return json.load(f)


def _read_text(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def _read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


class EngineBundle(unittest.TestCase):
    def test_marker_and_plugin_versions_match(self):
        marker_path = os.path.join(BUNDLE, "antechamber-extension.json")
        self.assertFalse(os.path.islink(marker_path))
        self.assertTrue(os.path.isfile(marker_path))
        marker = _read_json("plugin", "engine-bundle", "antechamber-extension.json")
        self.assertEqual(marker["name"], "scriptorium")
        versions = {
            kind: _read_json("plugin", kind, "plugin.json")["version"]
            for kind in (".claude-plugin", ".codex-plugin", ".antigravity-plugin")
        }
        self.assertEqual(len(set(versions.values())), 1, versions)
        self.assertEqual(marker["version"], next(iter(versions.values())))

    def test_bundle_matches_sources_with_no_symlinks_or_junk(self):
        self.assertTrue(os.path.isdir(BUNDLE))
        self.assertFalse(os.path.islink(BUNDLE))
        top_entries = sorted(os.listdir(BUNDLE))
        self.assertEqual(top_entries, ["antechamber-extension.json", "engine", "mcp"])

        for cur, dirs, files in os.walk(BUNDLE, followlinks=False):
            for d in dirs:
                full = os.path.join(cur, d)
                self.assertFalse(os.path.islink(full), full)
                self.assertNotIn(d, ("__pycache__", "node_modules", "tests"), full)
            for fn in files:
                full = os.path.join(cur, fn)
                self.assertFalse(os.path.islink(full), full)
                self.assertFalse(fn.endswith(".pyc"), full)
                self.assertFalse(fn.startswith("test_"), full)
                self.assertNotEqual(fn, "README.md", full)

        mcp_dst = os.path.join(BUNDLE, "mcp")
        eng_dst = os.path.join(BUNDLE, "engine")
        self.assertEqual(sorted(os.listdir(mcp_dst)), sorted(build_bundle.MCP_FILES))
        self.assertEqual(sorted(os.listdir(eng_dst)), sorted(build_bundle.ENGINE_FILES))

        for name in build_bundle.MCP_FILES:
            src = os.path.join(ROOT, "mcp", name)
            dst = os.path.join(mcp_dst, name)
            self.assertEqual(_read_bytes(dst), _read_bytes(src), f"mcp/{name} drifted from source; run make bundle")

        for name in build_bundle.ENGINE_FILES:
            src = os.path.join(ROOT, "engine", name)
            dst = os.path.join(eng_dst, name)
            self.assertEqual(_read_bytes(dst), _read_bytes(src), f"engine/{name} drifted from source; run make bundle")

    def test_bundle_covers_all_local_imports_and_prompts(self):
        eng_source_mods = {
            fn[:-3] for fn in os.listdir(os.path.join(ROOT, "engine")) if fn.endswith(".py")
        }
        bundled_eng_mods = {
            fn[:-3] for fn in os.listdir(os.path.join(BUNDLE, "engine")) if fn.endswith(".py")
        }
        bundled_prompts = {
            fn for fn in os.listdir(os.path.join(BUNDLE, "engine")) if fn.startswith("prompt-") and fn.endswith(".md")
        }
        seen = set()
        queue = [
            os.path.join(BUNDLE, "mcp", "engine_extension.py"),
            os.path.join(BUNDLE, "mcp", "server.py"),
            os.path.join(BUNDLE, "engine", "write_notes.py"),
            os.path.join(BUNDLE, "engine", "write_people.py"),
        ]
        while queue:
            path = queue.pop()
            if path in seen:
                continue
            seen.add(path)
            with open(path, encoding="utf-8") as f:
                src = f.read()
            for prompt in re.findall(r"prompt-[a-z]+\.md", src):
                self.assertIn(prompt, bundled_prompts, f"{path} references missing {prompt}")
            tree = ast.parse(src, path)
            for node in ast.walk(tree):
                mods = []
                if isinstance(node, ast.Import):
                    mods = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    mods = [node.module]
                for mod in mods:
                    short = mod.split(".", 1)[1] if mod.startswith("engine.") else mod.split(".", 1)[0]
                    if short in eng_source_mods:
                        self.assertIn(short, bundled_eng_mods, f"{path} imports engine/{short}.py not in bundle")
                        queue.append(os.path.join(BUNDLE, "engine", short + ".py"))

    def test_bundle_passes_antechamber_validate_bundle_when_present(self):
        ext_py = os.path.join(ROOT, "..", "antechamber-public", "engine", "extensions.py")
        if not os.path.isfile(ext_py):
            self.skipTest("antechamber-public checkout not beside scriptorium")
        spec = importlib.util.spec_from_file_location("antechamber_extensions_check", ext_py)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        meta = mod.validate_bundle(BUNDLE)
        self.assertEqual(meta["name"], "scriptorium")
        self.assertEqual(meta["version"], _read_json("plugin", ".claude-plugin", "plugin.json")["version"])

    def test_isolated_bundle_copy_registers_and_runs_tools(self):
        # Copy the bundle to a temp dir so Python never writes __pycache__ into plugin/engine-bundle/.
        with tempfile.TemporaryDirectory() as tmp:
            bundle_copy = os.path.join(tmp, "bundle")
            shutil.copytree(BUNDLE, bundle_copy)
            data_root = os.path.join(tmp, "data")
            os.makedirs(os.path.join(data_root, "people"))
            os.makedirs(os.path.join(data_root, "found", "facts"))
            with open(os.path.join(data_root, "found", "you.json"), "w", encoding="utf-8") as f:
                json.dump({"sections": [], "facts": [], "removed": [], "processed": []}, f)
            code = """
import io, json, os, sys
bundle, data_root = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(bundle, "mcp"))
import engine_extension as ext
class Caller:
    def __init__(self): self.room_id, self.private, self.agent_id, self.agent = "r1", True, "agent_1", "Ada"
class Reg:
    def identify(self, key, badge=None): return Caller() if key == "k1" and badge == "b1" else None
class Rooms:
    @staticmethod
    def bearer_token(h): return h.split(None, 1)[1] if h.startswith("Bearer ") else ""
    def default(self): return Reg()
    @staticmethod
    def writer(c): return {"id": c.agent_id, "name": c.agent}
class Cfg:
    def get(self, s, k, d=None): return data_root if (s, k) == ("scriptorium", "root") else d
class Svc:
    C = Cfg()
    posts = {}
    def add_post(self, p, fn): self.posts[p] = fn
svc = Svc()
ext.register(svc, rooms_module=Rooms())
def call(body):
    raw = json.dumps(body).encode()
    class H:
        headers = {"Authorization": "Bearer k1", "X-Antechamber-Badge": "b1",
                   "Content-Type": "application/json", "Content-Length": str(len(raw))}
        rfile = io.BytesIO(raw)
        def _send(self, code, obj): self.code, self.obj = code, obj
    h = H()
    svc.posts["/mcp/scriptorium"](h)
    return h.code, h.obj
c1, r1 = call({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
c2, r2 = call({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
               "params": {"name": "journal_write", "arguments": {"collection": "journal", "body": "hello"}}})
c3, r3 = call({"jsonrpc": "2.0", "id": 3, "method": "tools/call",
               "params": {"name": "people_read", "arguments": {}}})
c4, r4 = call({"jsonrpc": "2.0", "id": 4, "method": "tools/call",
               "params": {"name": "you_read", "arguments": {}}})
print(json.dumps({
    "codes": [c1, c2, c3, c4],
    "version": r1["result"]["serverInfo"]["version"],
    "engine_dir": os.path.realpath(ext.server.ENGINE),
    "write_err": r2["result"]["isError"],
    "people_err": r3["result"]["isError"],
    "you_err": r4["result"]["isError"],
}))
"""
            proc = subprocess.run(
                [sys.executable, "-B", "-c", code, bundle_copy, data_root],
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertEqual(out["codes"], [200, 200, 200, 200])
            self.assertEqual(out["version"], _read_json("plugin", ".claude-plugin", "plugin.json")["version"])
            self.assertEqual(out["engine_dir"], os.path.realpath(os.path.join(bundle_copy, "engine")))
            self.assertFalse(out["write_err"])
            self.assertFalse(out["people_err"])
            self.assertFalse(out["you_err"])


class PluginManifests(unittest.TestCase):
    def _assert_connector_entry(self, entry, app, ext_dir=None):
        self.assertEqual(entry.get("command"), "uvx")
        self.assertEqual(entry.get("args"), EXPECTED_ARGS)
        self.assertEqual(entry.get("env", {}).get("ANTECHAMBER_APP"), app)
        if ext_dir is not None:
            self.assertEqual(entry.get("env", {}).get("SCRIPTORIUM_EXTENSION_DIR"), ext_dir)
        for forbidden in ("url", "serverUrl", "headers", "bearer_token_env_var"):
            self.assertNotIn(forbidden, entry)
        blob = json.dumps(entry)
        self.assertNotIn("8795", blob)
        self.assertNotIn("SCRIPTORIUM_MCP_KEY", blob)
        self.assertNotIn("server_url", blob)

    def test_claude_code_manifest_uses_connector_and_asks_for_no_address_or_key(self):
        doc = _read_json("plugin", ".claude-plugin", "plugin.json")
        self.assertNotIn("userConfig", doc)
        self.assertIn("scriptorium", doc["mcpServers"])
        self._assert_connector_entry(
            doc["mcpServers"]["scriptorium"],
            app="claude-code",
            ext_dir="${CLAUDE_PLUGIN_ROOT}/engine-bundle",
        )

    def test_codex_manifest_and_mcp_use_connector(self):
        manifest = _read_json("plugin", ".codex-plugin", "plugin.json")
        self.assertEqual(manifest.get("mcpServers"), "./codex.mcp.json")
        self.assertNotIn("userConfig", manifest)
        mcp = _read_json("plugin", "codex.mcp.json")
        self.assertIn("scriptorium", mcp["mcpServers"])
        entry = mcp["mcpServers"]["scriptorium"]
        self._assert_connector_entry(entry, app="codex", ext_dir=None)
        self.assertIn("CODEX_HOME", entry.get("env_vars", []))
        self.assertIn("ANTECHAMBER_AGENT", entry.get("env_vars", []))

    def test_antigravity_manifest_and_mcp_config_use_connector(self):
        codex = _read_json("plugin", ".codex-plugin", "plugin.json")
        agy = _read_json("plugin", ".antigravity-plugin", "plugin.json")
        for field in ("name", "version", "description", "author", "license", "skills"):
            self.assertEqual(agy.get(field), codex.get(field), field)
        self.assertEqual(agy["skills"], "./skills/")
        self.assertNotIn("mcpServers", agy)
        self.assertNotIn("hooks", agy)
        self.assertNotIn("userConfig", agy)

        mcp = _read_json("plugin", "mcp_config.json")
        self.assertIn("scriptorium", mcp["mcpServers"])
        entry = mcp["mcpServers"]["scriptorium"]
        self.assertEqual(entry.get("command"), "sh")
        self.assertEqual(len(entry.get("args", [])), 2)
        self.assertEqual(entry["args"][0], "-c")
        self.assertEqual(entry.get("env", {}).get("ANTECHAMBER_APP"), "antigravity")
        # Antigravity injects `env` literally without expanding ${...}; PLUGIN_ROOT must be read from the environment.
        for key, val in (entry.get("env") or {}).items():
            self.assertNotIn("${", str(val), f"unexpanded variable in env[{key!r}]")
        for forbidden in ("url", "serverUrl", "headers", "bearer_token_env_var"):
            self.assertNotIn(forbidden, entry)
        blob = json.dumps(entry)
        self.assertNotIn("8795", blob)
        self.assertNotIn("SCRIPTORIUM_MCP_KEY", blob)
        self.assertNotIn("server_url", blob)
        # Existing Claude hooks stay under hooks/hooks.json; no Antigravity root hooks.json added.
        self.assertTrue(os.path.isfile(os.path.join(PLUGIN, "hooks", "hooks.json")))
        self.assertFalse(os.path.exists(os.path.join(PLUGIN, "hooks.json")))

    def test_antigravity_mcp_config_resolves_plugin_root_from_environment(self):
        mcp = _read_json("plugin", "mcp_config.json")
        entry = mcp["mcpServers"]["scriptorium"]
        with tempfile.TemporaryDirectory() as tmp:
            fake_bin = os.path.join(tmp, "bin")
            os.makedirs(fake_bin)
            fake_uvx = os.path.join(fake_bin, "uvx")
            with open(fake_uvx, "w", encoding="utf-8") as f:
                f.write(
                    f"#!{sys.executable}\n"
                    "import json, os, sys\n"
                    "print(json.dumps({\n"
                    "    'argv': sys.argv[1:],\n"
                    "    'app': os.environ.get('ANTECHAMBER_APP'),\n"
                    "    'ext_dir': os.environ.get('SCRIPTORIUM_EXTENSION_DIR'),\n"
                    "}))\n"
                )
            os.chmod(fake_uvx, 0o755)

            def run_with(plugin_root):
                env = {
                    "PATH": fake_bin + os.pathsep + os.environ.get("PATH", ""),
                    **entry.get("env", {}),
                }
                if plugin_root is not None:
                    env["PLUGIN_ROOT"] = plugin_root
                proc = subprocess.run(
                    [entry["command"], *entry["args"]],
                    env=env, capture_output=True, text=True, timeout=5,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                return json.loads(proc.stdout)

            # Real PLUGIN_ROOT resolves to the existing engine-bundle folder (with or without trailing slash).
            for root_val in (PLUGIN, PLUGIN + os.sep):
                out = run_with(root_val)
                self.assertEqual(out["argv"], EXPECTED_ARGS)
                self.assertEqual(out["app"], "antigravity")
                self.assertEqual(out["ext_dir"], BUNDLE)
                self.assertTrue(os.path.isdir(out["ext_dir"]))
                self.assertNotIn("${", out["ext_dir"])

            # Spaces in PLUGIN_ROOT stay intact.
            spaced_plugin = os.path.join(tmp, "my plugin")
            spaced_bundle = os.path.join(spaced_plugin, "engine-bundle")
            os.makedirs(spaced_bundle)
            out = run_with(spaced_plugin)
            self.assertEqual(out["argv"], EXPECTED_ARGS)
            self.assertEqual(out["ext_dir"], spaced_bundle)

            # Unset or missing PLUGIN_ROOT leaves SCRIPTORIUM_EXTENSION_DIR unset (never '/engine-bundle' or literal).
            for missing in (None, "", os.path.join(tmp, "does-not-exist")):
                out = run_with(missing)
                self.assertEqual(out["argv"], EXPECTED_ARGS)
                self.assertEqual(out["app"], "antigravity")
                self.assertIsNone(out["ext_dir"])

            # When antechamber-public is beside scriptorium, verify the printed connect command directly.
            conn_py = os.path.join(ROOT, "..", "antechamber-public", "engine", "connector.py")
            if os.path.isfile(conn_py):
                check = (
                    "import json, sys; sys.path.insert(0, sys.argv[1]); import connector as C; "
                    "print(json.dumps({"
                    "'with_root': C.scriptorium_connect_command('antigravity', sys.argv[2]), "
                    "'without_root': C.scriptorium_connect_command('antigravity', None)"
                    "}))"
                )
                proc = subprocess.run(
                    [sys.executable, "-B", "-c", check, os.path.dirname(conn_py), run_with(PLUGIN)["ext_dir"]],
                    capture_output=True, text=True, timeout=5,
                )
                self.assertEqual(proc.returncode, 0, proc.stderr)
                cmds = json.loads(proc.stdout)
                self.assertIn(BUNDLE, cmds["with_root"])
                self.assertNotIn("${PLUGIN_ROOT}", cmds["with_root"])
                self.assertIn("--extension-dir <dir>", cmds["without_root"])
                self.assertNotIn("${PLUGIN_ROOT}", cmds["without_root"])


class DocsNameOnlyConnectFlow(unittest.TestCase):
    def test_readme_and_skill_name_only_connect_flow(self):
        for rel in ("README.md", os.path.join("plugin", "skills", "scriptorium", "SKILL.md")):
            text = _read_text(rel)
            with self.subTest(file=rel):
                self.assertIn("--plugin scriptorium", text)
                self.assertIn("connect", text)
                self.assertIn("engine-bundle", text)
                self.assertRegex(text, r"(?i)upgrad|older standalone")
                self.assertRegex(text, r"(?i)carries its root|carries the folder's root")
                for forbidden in ("python3 mcp/server.py", "8795", "SCRIPTORIUM_MCP_KEY", "server_url",
                                  "The engine updates with `git pull`"):
                    self.assertNotIn(forbidden, text)

    def test_mcp_readme_marks_standalone_8795_as_separate_path_and_has_upgrade_note(self):
        text = _read_text("mcp", "README.md")
        self.assertIn("POST /mcp/scriptorium", text)
        self.assertIn("--plugin scriptorium", text)
        self.assertRegex(text, r"(?i)separate path.*without Antechamber|without Antechamber")
        self.assertIn("8795", text)
        self.assertIn("python3 mcp/server.py", text)
        self.assertRegex(text, r"(?i)upgrading from the standalone server")
        self.assertIn("carries", text)


if __name__ == "__main__":
    unittest.main()
