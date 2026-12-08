# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Refresh plugin/engine-bundle/ from mcp/ and engine/. Standard library only."""
import json
import os
import shutil
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
MARKER = "antechamber-extension.json"
ENGINE_FILES = (
    "batch_api.py",
    "capture_file.py",
    "chatgpt_export.py",
    "check_meaning.py",
    "found_in_chats.py",
    "grok_export.py",
    "import_captures.py",
    "nightly.py",
    "one_read.py",
    "pen.py",
    "prompt-found.md",
    "prompt-people.md",
    "prompt-public.md",
    "prompt-suggest.md",
    "propose_people.py",
    "read_owner.py",
    "resort.py",
    "review.py",
    "roster.py",
    "suggest_fields.py",
    "user_info.py",
    "write_memories.py",
    "write_notes.py",
    "write_people.py",
)
MCP_FILES = (
    "engine_extension.py",
    "server.py",
)
REPO = os.path.dirname(HERE)
MANIFESTS = (
    os.path.join("plugin", ".claude-plugin", "plugin.json"),
    os.path.join("plugin", ".codex-plugin", "plugin.json"),
    os.path.join("plugin", ".antigravity-plugin", "plugin.json"),
)


def plugin_version(repo=REPO):
    versions = {}
    for rel in MANIFESTS:
        path = os.path.join(repo, rel)
        with open(path, encoding="utf-8") as f:
            versions[rel] = str(json.load(f)["version"])
    unique = set(versions.values())
    if len(unique) != 1:
        raise ValueError(f"plugin manifest versions disagree: {versions}")
    return next(iter(unique))


def _copy_regular(src, dst):
    if os.path.islink(src) or not os.path.isfile(src):
        raise ValueError(f"expected regular file: {src}")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)


def build_bundle(repo=REPO):
    """Rebuild plugin/engine-bundle/ with the marker and runtime copies of mcp/ and engine/."""
    version = plugin_version(repo)
    plugin_dir = os.path.join(repo, "plugin")
    target = os.path.join(plugin_dir, "engine-bundle")
    staging = tempfile.mkdtemp(prefix=".engine-bundle-", dir=plugin_dir)
    try:
        marker_path = os.path.join(staging, MARKER)
        with open(marker_path, "w", encoding="utf-8") as f:
            json.dump({"name": "scriptorium", "version": version}, f, indent=2)
            f.write("\n")
        for name in MCP_FILES:
            _copy_regular(os.path.join(repo, "mcp", name), os.path.join(staging, "mcp", name))
        for name in ENGINE_FILES:
            _copy_regular(os.path.join(repo, "engine", name), os.path.join(staging, "engine", name))
        if os.path.lexists(target):
            shutil.rmtree(target)
        os.replace(staging, target)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    return target, version


def main():
    target, version = build_bundle()
    count = len(MCP_FILES) + len(ENGINE_FILES)
    print(f"wrote {target} (scriptorium {version}, {count} files)")


if __name__ == "__main__":
    main()
