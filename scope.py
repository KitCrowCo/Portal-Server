"""scope.py - who may do what on this portal, the same for every user (people and AI alike).

A principal is a portal user account or a sub-user of one: "<parent>/<name>", made for a task (ephemeral, held in memory) or kept (persisted).
A thing is "<kind>:<path>" - file:/data/notes, pool:ingest, pipeline:chat_turn, machine:N2, tool:pause, account:create - and a grant names a pattern of things (fnmatch, and every thing under a path).
Acts are ordered: see < use < edit (change without asking) < own (decide about it, remove it, grant it); each includes the ones before.
- A portal admin (the primary user) may do everything; asking is still how the stakes rule is kept for things others own too (others()).
- Any other account may do what it owns and what it was granted (until a grant runs out).
- Account creation (make_account) is allowed for admins and for any user granted edit/own on "account:create" (always strictly "user" or "guest", never "admin").
- A sub-user may do only what it was granted AND what its parent may AND what every account it is also bound by may ("also").
- Granting needs the act on the thing plus the right to pass it on ("may_grant"), or owning it; a sub-user's grants are checked the same way against its parent.
Nothing here changes data outside its own file (data/_portal/scopes.json); places that act ask may() / check() before acting.
"""
import json, time, uuid, fnmatch, pathlib, threading

ACTS = ("see", "use", "edit", "own")
RANK = {a: i for i, a in enumerate(ACTS)}
PATH = pathlib.Path("./data/_portal/scopes.json")
LOCK = threading.Lock()
DB = {"grants": [], "owners": {}, "subs": {}}
LIVE = {}
ACCOUNTS = {"t": 0.0, "users": {}}

# --- Store ---

def load():
    """Reads the stored scopes (once at start); a missing file is an empty store."""
    src = PATH if PATH.exists() else pathlib.Path("./data/_core/scopes.json")
    if src.exists(): DB.update(json.loads(src.read_text()))
    DB["grants"] = [g for g in DB["grants"] if "/" not in g["to"] or g["to"] in DB["subs"]]

def _save():
    PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(DB, indent=1))
    tmp.replace(PATH)

# --- Principals ---

def accounts() -> dict:
    """The portal's accounts as {name: {"role", "kind"}} (a user is a user; kind defaults to "user")."""
    if time.time() - ACCOUNTS["t"] > 5:
        from .database import SessionLocal
        from .models import User
        with SessionLocal() as db: ACCOUNTS["users"] = {u.username: {"role": u.role, "kind": (u.settings or {}).get("kind", "user")} for u in db.query(User).all()}
        ACCOUNTS["t"] = time.time()
    return ACCOUNTS["users"]

def set_kind(by: str, name: str, k: str):
    """Optional descriptive label on an account's settings; carries no special portal permissions."""
    if not admin(by): raise PermissionError(f"{by} may not change account metadata for {name}")
    if k not in ("user", "person", "ai"): raise ValueError("kind is user, person, or ai")
    from .database import SessionLocal
    from .models import User
    with SessionLocal() as db:
        u = db.query(User).filter(User.username == name).first()
        if not u: raise KeyError(f"no account {name}")
        u.settings = {**(u.settings or {}), "kind": k}
        db.commit()
    ACCOUNTS["t"] = 0.0

def can_make_account(by: str) -> tuple:
    """(may by create new non-admin portal accounts, reason). Admins always may; other users need edit/own on account:create."""
    if admin(by): return True, f"{by} is a primary user (admin)"
    return why(by, "account:create", "edit")

def make_account(by: str, name: str, password: str = "", role: str = "user") -> str:
    """Creates a new non-admin portal user account (user or guest). Allowed for admins or accounts granted edit on account:create.
    Starts with zero grants: the creator can only pass on grants within their own authority ceiling. Never shares another account's password."""
    ok, how = can_make_account(by)
    if not ok: raise PermissionError(f"{by} may not make portal accounts: {how}")
    if role not in ("user", "guest"): raise ValueError("role is user or guest (a primary user is made in User Management)")
    if not (name := name.strip()) or any(c in name for c in "/:*?"): raise ValueError("an account name is needed, without / : * ?")
    from .database import SessionLocal
    from .models import User
    from .auth import hash_password
    with SessionLocal() as db:
        if db.query(User).filter(User.username == name).first(): raise ValueError(f"there is already an account {name}")
        db.add(User(username=name, password_hash=hash_password(password or uuid.uuid4().hex + uuid.uuid4().hex), role=role, settings={"made_by": by}))
        db.commit()
    ACCOUNTS["t"] = 0.0
    return name

def _sub(p: str) -> dict:
    s = LIVE.get(p) or DB["subs"].get(p)
    return s if s and not (s.get("until") and s["until"] < time.time()) else {}

def known(p: str) -> bool: return p in accounts() or bool(_sub(p))
def admin(p: str) -> bool: return accounts().get(p, {}).get("role") == "admin"
def kind(p: str) -> str: return "sub-user" if "/" in p else accounts().get(p, {}).get("kind", "?")
def subs(parent: str = "") -> dict: return {i: {**s, "kept": i in DB["subs"]} for i, s in [*LIVE.items(), *DB["subs"].items()] if _sub(i) and (not parent or s["parent"] == parent)}

# --- Things ---

def covers(pattern: str, thing: str) -> bool: return fnmatch.fnmatchcase(thing, pattern) or thing.startswith(pattern.rstrip("/") + "/")
def owners(thing: str) -> list: return sorted({o for pat, os_ in DB["owners"].items() if covers(pat, thing) for o in os_})
def others(thing: str, who: str) -> list: return [o for o in owners(thing) if o != who]

# --- Checking ---

def _live(g: dict) -> bool: return not (g.get("until") and g["until"] < time.time())

def _direct(p: str, thing: str, act: str) -> tuple:
    if p in owners(thing): return True, f"{p} owns it"
    g = next((g for g in DB["grants"] if g["to"] == p and _live(g) and covers(g["on"], thing) and RANK[g["act"]] >= RANK[act]), None)
    return (True, f"""granted {g["act"]} on {g["on"]} by {g["by"]}""") if g else (False, f"{p} holds no grant for {act} on {thing}")

def why(p: str, thing: str, act: str) -> tuple:
    """(may p do act on thing, one-line reason) - identical for any account or sub-user."""
    if act not in RANK: raise ValueError(f"""unknown act {act!r} - one of {", ".join(ACTS)}""")
    if admin(p): return True, f"{p} is a primary user (admin)"
    if not known(p): return False, f"{p} is no account or live sub-user"
    ok, how = _direct(p, thing, act)
    if not ok or not (s := _sub(p)): return ok, how
    for up in [s["parent"], *s.get("also", [])]:
        ok2, how2 = why(up, thing, act)
        if not ok2: return False, f"{how}, but {up} may not ({how2})"
    return True, f"""{how}, within {", ".join([s["parent"], *s.get("also", [])])}"""

def may(p: str, thing: str, act: str) -> bool: return why(p, thing, act)[0]

def check(p: str, thing: str, act: str):
    ok, how = why(p, thing, act)
    if not ok: raise PermissionError(f"{p} may not {act} {thing}: {how}")

def can_grant(by: str, thing: str, act: str) -> tuple:
    if admin(by) or by in owners(thing): return True, f"{by} owns it" if not admin(by) else f"{by} is a primary user"
    g = next((g for g in DB["grants"] if g["to"] == by and _live(g) and g.get("may_grant") and covers(g["on"], thing) and RANK[g["act"]] >= RANK[act]), None)
    if not g: return False, f"{by} may not pass {act} on {thing} to others"
    return (True, f"""{by} may pass it on (grant {g["id"]})""") if not _sub(by) or may(by, thing, act) else (False, f"{by} holds the grant but not within its parent's scope")

# --- Changing ---

def grant(by: str, to: str, on: str, act: str, may_grant: bool = False, until: float = None, note: str = "") -> dict:
    if act not in RANK: raise ValueError(f"""unknown act {act!r} - one of {", ".join(ACTS)}""")
    if not known(to): raise ValueError(f"{to} is no account or live sub-user")
    ok, how = can_grant(by, on, act)
    if not ok: raise PermissionError(how)
    g = {"id": uuid.uuid4().hex[:10], "to": to, "on": on, "act": act, "may_grant": bool(may_grant), "by": by, "until": until, "note": note, "t": round(time.time())}
    with LOCK:
        DB["grants"].append(g)
        _save()
    return g

def revoke(by: str, gid: str) -> dict:
    g = next((g for g in DB["grants"] if g["id"] == gid), None)
    if not g: raise KeyError(f"no grant {gid}")
    if not (admin(by) or g["by"] == by or by in owners(g["on"])): raise PermissionError(f"""{by} neither gave grant {gid} nor owns {g["on"]}""")
    with LOCK:
        DB["grants"] = [x for x in DB["grants"] if x["id"] != gid]
        _save()
    return g

def set_owners(by: str, thing: str, who: list) -> list:
    cur = DB["owners"].get(thing, [])
    if not (admin(by) or (by in cur and not [o for o in cur if o != by])): raise PermissionError(f"""{by} may not change who owns {thing}{" - also owned by " + ", ".join(o for o in cur if o != by) if cur else ""}""")
    with LOCK:
        if who: DB["owners"][thing] = sorted(set(who))
        else: DB["owners"].pop(thing, None)
        _save()
    return DB["owners"].get(thing, [])

def owned() -> dict: return {k: list(v) for k, v in DB["owners"].items()}
def grants(to: str = "", by: str = "") -> list: return [{**g, "live": _live(g)} for g in DB["grants"] if (not to or g["to"] == to) and (not by or g["by"] == by)]

# --- Sub-users (ephemeral guest/task identities masked inside parent authority) ---

def spawn(parent: str, name: str, scope: list = (), also: list = (), keep: bool = False, until: float = None, note: str = "") -> str:
    if not known(parent): raise ValueError(f"{parent} is no account or live sub-user")
    sid = f"{parent}/{name}"
    for t, a in scope:
        ok, how = can_grant(parent, t, a)
        if not ok: raise PermissionError(f"{sid} cannot be given {a} on {t}: {how}")
    s = {"parent": parent, "also": list(also), "name": name, "until": until, "t": round(time.time()), "note": note}
    with LOCK:
        (DB["subs"] if keep else LIVE)[sid] = s
        DB["grants"] = [g for g in DB["grants"] if g["to"] != sid] + [{"id": uuid.uuid4().hex[:10], "to": sid, "on": t, "act": a, "may_grant": False, "by": parent, "until": until, "note": note, "t": s["t"]} for t, a in scope]
        _save()
    return sid

def end(by: str, sid: str):
    s = _sub(sid) or LIVE.get(sid) or DB["subs"].get(sid)
    if not s: raise KeyError(f"no sub-user {sid}")
    if not (admin(by) or sid.startswith(f"{by}/")): raise PermissionError(f"{by} is not above {sid}")
    with LOCK:
        LIVE.pop(sid, None)
        DB["subs"].pop(sid, None)
        DB["grants"] = [g for g in DB["grants"] if g["to"] != sid and not g["to"].startswith(f"{sid}/")]
        _save()

SERVICE = {"may": may, "why": why, "check": check, "can_grant": can_grant, "can_make_account": can_make_account, "grant": grant, "revoke": revoke, "grants": grants, "owners": owners, "owned": owned, "others": others, "set_owners": set_owners, "spawn": spawn, "end": end, "subs": subs, "accounts": accounts, "kind": kind, "set_kind": set_kind, "make_account": make_account, "admin": admin, "acts": ACTS}
