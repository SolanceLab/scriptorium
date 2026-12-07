# Scriptorium — Copyright (c) 2026 House of Solance. PolyForm Noncommercial 1.0.0. Required Notice: Copyright (c) 2026 House of Solance (https://github.com/SolanceLab)
"""Scriptorium's tools served by the engine (Antechamber's local service): POST /mcp/scriptorium.

Named in the engine's settings file:

    [service]
    extensions = ["engine_extension:register"]     # with this folder (mcp/) on the engine's import path
    [scriptorium]
    root = "~/scriptorium"      # the one folder the tools may read and write (or SCRIPTORIUM_ROOT)
    cards = "people"            # person cards, inside root (default "people")
    out = "found"               # the nightly run's folder, inside root (default "found")
    pen_timezone = "Asia/Jakarta"   # optional, as SCRIPTORIUM_PEN_TZ for the standalone server

Every call needs a room key from the engine (Authorization: Bearer <room key>, the badge in X-Antechamber-Badge),
checked by the engine's rooms module the same way as the engine's own /mcp. No key, an unknown or cancelled key, or a
badge from another room is refused. The writing agent is the key's badge (rooms.writer); an `agent` or `writer` named
in the arguments is dropped. A call that writes needs a badge.

The tools are mcp/server.py's (same handlers, same checks), plus two reads: people_read and you_read. A room without
private access gets identity fields (name, nicknames, pronouns, chat ids) and shared facts only; private facts are left
out with nothing in their place. This route is local only: the engine's remote door admits POST /mcp alone.
Standard library only."""
import importlib
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)


def _load_server():
    """mcp/server.py, the tools and their handlers, loaded by its path: inside the engine another module may be
    called `server`. An already imported copy of this same file is reused."""
    path = os.path.join(HERE, "server.py")
    for name in ("server", "scriptorium_mcp_server"):
        mod = sys.modules.get(name)
        if mod is not None and os.path.realpath(getattr(mod, "__file__", "") or "") == os.path.realpath(path):
            return mod
    spec = importlib.util.spec_from_file_location("scriptorium_mcp_server", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["scriptorium_mcp_server"] = mod
    spec.loader.exec_module(mod)
    return mod


server = _load_server()

PATH = "/mcp/scriptorium"
BADGE_HEADER = "X-Antechamber-Badge"
_rooms = None                 # the engine's rooms module, set by register()
_folders = {"cards": None, "out": None}

# A person card's fields that say who the person is. Every room may read them, so it knows who is speaking.
IDENTITY_KEYS = ("conversation_id", "title", "aka", "nicknames", "pronouns", "accounts", "discord_ids", "chat_ids")
# What a room with private access does not need from a card either: the writer's bookkeeping.
CARD_BOOKKEEPING = ("rejected", "calls", "writer")
EXTRA_TOOLS = [
    {"name": "people_read",
     "description": ("Read the person cards. Without `person`, lists who has a card. With `person` (a key from that "
                     "list), gives that card: who they are and the facts about them, each with its date and source. "
                     "Facts the owner keeps private appear only in rooms allowed to see them."),
     "inputSchema": {"type": "object", "properties": {
         "person": {"type": "string", "description": "The person's key, as people_read lists it."}},
         "additionalProperties": False}},
    {"name": "you_read",
     "description": ("Read the owner's notebook: what the owner has said about themselves, by section. Facts the "
                     "owner keeps private appear only in rooms allowed to see them."),
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
]
READ_TOOLS = {t["name"] for t in EXTRA_TOOLS} | {name for name, (_, is_read) in server.JOURNAL_METHODS.items() if is_read} \
    | {old for old, new in server.PEN_ALIASES.items() if server.JOURNAL_METHODS[new][1]}


def _engine_modules():
    """Scriptorium's engine folder, appended (never prepended) so the engine's own modules always win."""
    path = os.path.join(REPO, "engine")
    if path not in sys.path:
        sys.path.append(path)


def _setting(service, name, default=None):
    get = getattr(getattr(service, "C", None), "get", None)
    value = get("scriptorium", name, None) if callable(get) else None
    return default if value in (None, "") else value


def configure(root, cards="people", out="found", timezone=None, rooms_module=None):
    """Point the shared tool handlers at `root` and remember the engine's rooms module. SystemExit when it cannot."""
    global _rooms
    real = server.checked_root(root)
    if REPO not in sys.path:
        sys.path.append(REPO)
    from engine.pen import LocalFilesPenStore
    _engine_modules()
    server.Config.root = real
    server.Config.key = ""
    server.Config.keys = {}
    server.Config.key_refs = {"ANTECHAMBER_MCP_KEY", "SCRIPTORIUM_MCP_KEY"}   # never handed to a writer's process
    server.Config.policy = (frozenset(), {}, {})     # each badge reads its own journals
    server.Config.fields, server.Config.history, server.Config.shared_tools = {}, False, {}
    try:
        server.Config.pen = LocalFilesPenStore(real, timezone)
    except (ValueError, KeyError) as e:
        raise SystemExit("invalid pen timezone: " + str(e))
    _folders["cards"] = server.inside_root(cards)
    _folders["out"] = server.inside_root(out)
    _rooms = rooms_module if rooms_module is not None else importlib.import_module("rooms")


def register(service, rooms_module=None):
    """Called by the engine at start ([service] extensions). Mounts POST /mcp/scriptorium."""
    root = _setting(service, "root") or os.environ.get("SCRIPTORIUM_ROOT")
    configure(root, _setting(service, "cards", "people"), _setting(service, "out", "found"),
              _setting(service, "pen_timezone") or os.environ.get("SCRIPTORIUM_PEN_TZ"), rooms_module)
    service.add_post(PATH, route)


# ---- who is calling
def room_for(headers):
    """The engine's Caller for the request's room key and badge, or None (refused). Read the same way as the
    engine's /mcp: Bearer scheme case-insensitive, an unreadable registry admits no one."""
    token = _rooms.bearer_token(headers.get("Authorization") or "")
    if not token:
        return None
    try:
        return _rooms.default().identify(token, headers.get(BADGE_HEADER) or None)
    except (OSError, ValueError):
        return None


def badge_agent(caller):
    """The agent the caller's badge names, or None when the key has no badge."""
    try:
        return _rooms.writer(caller)
    except PermissionError:
        return None


# ---- the two reads, with the room's private access applied
def _shared(item):
    return isinstance(item, dict) and item.get("private") is False


def _read_json(path):
    if os.path.islink(path):
        raise ValueError("not found")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def people_read(args, private_ok):
    import review
    cards = _folders["cards"]
    person = args.get("person")
    if person is None:
        listed = []
        for name in sorted(os.listdir(cards)) if os.path.isdir(cards) else []:
            if not (name.startswith("person-") and name.endswith(".json")):
                continue
            try:
                card = _read_json(os.path.join(cards, name))
            except (OSError, ValueError):
                continue
            if isinstance(card, dict):
                listed.append({"person": name[len("person-"):-len(".json")], "title": card.get("title")})
        return json.dumps({"people": listed}, ensure_ascii=False), False
    if not isinstance(person, str):
        return "invalid person", True
    try:
        key = review.safe_key(person)
        card = _read_json(review.card_path(cards, key))
        _, facts = review._read_facts(_folders["out"], key, missing_ok=True)
    except (OSError, ValueError):
        return "not found", True
    if not isinstance(card, dict):
        return "not found", True
    if private_ok:
        shown = {k: v for k, v in card.items() if k not in CARD_BOOKKEEPING}
        shown["facts"] = facts
    else:
        shown = {k: card[k] for k in IDENTITY_KEYS if k in card}
        shown["memories"] = [m for m in card.get("memories") or [] if _shared(m)]
        shown["facts"] = [f for f in facts if _shared(f)]
    return json.dumps(dict(shown, person=key), ensure_ascii=False), False


def you_read(args, private_ok):
    import user_info
    try:
        doc = user_info.view(user_info.read(_folders["out"]))
    except (OSError, ValueError):
        return "the notebook could not be read", True
    doc.pop("allowed_channels", None)    # the owner's settings, not the room's business
    if not private_ok:
        doc["facts"] = [f for f in doc["facts"] if _shared(f)]
    return json.dumps(doc, ensure_ascii=False), False


EXTRA_HANDLERS = {"people_read": people_read, "you_read": you_read}


# ---- one JSON-RPC message
def handle(msg, caller):
    agent = badge_agent(caller)
    if isinstance(msg, dict) and msg.get("id") is None and isinstance(msg.get("method"), str):
        return None             # a notification: answered with nothing and never run, here as in server.handle
    if isinstance(msg, dict) and msg.get("method") == "tools/call":
        params = msg.get("params", {})
        if not isinstance(params, dict):
            return server._error(msg["id"], -32602, "params must be an object")
        name, args = params.get("name"), params.get("arguments", {})
        if isinstance(args, dict) and agent is not None:
            args = {k: v for k, v in args.items() if k not in ("agent", "writer")}   # the badge says who writes
            msg = dict(msg, params=dict(params, arguments=args))
        if name in EXTRA_HANDLERS:
            if not isinstance(args, dict):
                return server._error(msg["id"], -32602, "arguments must be an object")
            text, is_error = EXTRA_HANDLERS[name](args, bool(caller.private))
            return server._result(msg["id"], {"content": [{"type": "text", "text": text}], "isError": is_error})
        if agent is None and name not in READ_TOOLS:
            return server._result(msg["id"], {"content": [{"type": "text", "text": "a write needs a badge"}],
                                              "isError": True})
    answer = server.handle(msg, agent)
    if isinstance(msg, dict) and msg.get("method") == "tools/list" and answer and "result" in answer:
        answer["result"]["tools"] = answer["result"]["tools"] + EXTRA_TOOLS
    return answer


def _reply(h, code, obj=None):
    if obj is None:
        h.send_response(code)
        h.send_header("Content-Length", "0")
        h.end_headers()
        return
    h._send(code, obj)


def route(h):
    headers = getattr(h, "headers", None) or {}
    caller = room_for(headers)
    if caller is None:
        return _reply(h, 401, {"error": "unauthorized"})
    if (headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
        return _reply(h, 415, {"error": "Content-Type must be application/json"})
    try:
        size = int(headers.get("Content-Length") or 0)
        if size < 0:
            return _reply(h, 400, server._error(None, -32600, "bad Content-Length"))
        if size > server.MAX_BODY:
            return _reply(h, 413, {"error": "too large"})
        body = json.loads(h.rfile.read(size) or b"null")
    except (ValueError, json.JSONDecodeError):
        return _reply(h, 400, server._error(None, -32700, "parse error"))
    if isinstance(body, list):
        if not body:
            return _reply(h, 400, server._error(None, -32600, "empty batch"))
        answers = [a for a in (handle(m, caller) for m in body) if a is not None]
        return _reply(h, 202) if not answers else _reply(h, 200, answers)
    answer = handle(body, caller)
    return _reply(h, 202) if answer is None else _reply(h, 200, answer)
