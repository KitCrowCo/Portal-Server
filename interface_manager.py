# core_files/interface_manager.py - Interface Manager (frame-isolated per-branch DBs + single-dispatch /im/in)
import json, uuid, pathlib, time, asyncio, traceback
from typing import Any, Optional, List
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import Column, String, Integer, JSON, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from .state import set_state

router = APIRouter()
_ELEMENT_HTML_CACHE = {}
_WS_MANAGER = None
def set_ws_manager(wm) -> None: global _WS_MANAGER; _WS_MANAGER = wm

_IM_CLASS_REGISTRY = {0: {}}
def register_im(im, level=1, branch=None) -> None:
    global _IM_CLASS_REGISTRY
    if not branch: branch = str(uuid.uuid4())
    if int(level) not in _IM_CLASS_REGISTRY: _IM_CLASS_REGISTRY[int(level)] = {}
    _IM_CLASS_REGISTRY[int(level)][branch] = im

# --- Module Descriptor ---

_DESCRIPTORS: dict[str, dict] = {}
def load_descriptor(module_name: str, module_path: str) -> dict:
    if module_name in _DESCRIPTORS: return _DESCRIPTORS[module_name]
    p = pathlib.Path(module_path) / "im_config.json"
    try: desc = json.loads(p.read_text()) if p.exists() else {}
    except Exception: desc = {}
    _DESCRIPTORS[module_name] = desc
    for intent_type, steps in desc.get("scripts", {}).items(): register_script(intent_type, steps)
    return desc

def get_descriptor(module_name: str) -> dict: return _DESCRIPTORS.get(module_name, {})

# --- Interface Database (separate per-frame / per-module DB for intentional domain isolation) ---

Base = declarative_base()

class ElementRegistry(Base):
    __tablename__ = "element_registry"
    id = Column(String, primary_key=True)
    branch_id = Column(String, index=True)
    nesting_level = Column(Integer)
    element_id = Column(String)
    role = Column(String)
    scope = Column(String)
    metadata_json = Column(JSON)

class Branch(Base):
    __tablename__ = "branches"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String)
    session_id = Column(String)

def register_branch(user_id: str, session_id: str, db: Session) -> str:
    try:
        b = Branch(id=str(uuid.uuid4()), user_id=user_id, session_id=session_id)
        db.add(b); db.commit()
        return b.id
    except Exception as e:
        db.rollback(); print(f"Error registering branch: {e}")
        raise HTTPException(status_code=500, detail="Error registering branch")

def get_branch_id(user_id: str, session_id: str, db: Session) -> Optional[str]:
    try:
        b = db.query(Branch).filter(Branch.user_id == user_id, Branch.session_id == session_id).first()
        return b.id if b else None
    except Exception as e:
        print(f"Error getting branch: {e}"); return None

# --- Script Registry ---

_SCRIPTS: dict[str, list] = {}
def register_script(name: str, steps: list) -> None: _SCRIPTS[name] = steps
def get_script(name: str) -> Optional[list]: return _SCRIPTS.get(name)

# --- Server-to-client push helpers ---

async def push_to_client(user_id: str, data: dict) -> None:
    if _WS_MANAGER and user_id: await _WS_MANAGER.send_personal_message(data, user_id)

async def push_fragment(user_id: str, element_id: str, html: str, swap: str = "innerHTML") -> None:
    await push_to_client(user_id, {"t": "oob", "id": element_id, "html": html, "swap": swap})

async def push_update(user_id: str, element_id: str, *, html: str = None, props: dict = None, attrs: dict = None, classes: dict = None) -> None:
    msg = {"t": "update", "id": element_id}
    if html is not None: msg["html"] = html
    if props is not None: msg["props"] = props
    if attrs is not None: msg["attrs"] = attrs
    if classes is not None: msg["classes"] = classes
    await push_to_client(user_id, msg)

async def push_trigger(user_id: str, event: str, detail: Any = None) -> None: await push_to_client(user_id, {"t": "trigger", "event": event, "detail": detail})
async def push_refresh_trigger(user_id: str, value: str = None) -> None: await push_fragment(user_id, "portal-refresh-trigger", value or str(int(time.time())))
async def push_cfg(user_id: str, **flags) -> None: await push_to_client(user_id, {"t": "cfg", "values": flags})
async def kill_client_drag(user_id: str) -> None: await push_to_client(user_id, {"t": "kill_drag"})

# --- Payload Substitution ---

def _sub(value: Any, p: dict) -> Any:
    if not isinstance(value, str): return value
    for k, v in p.items(): value = value.replace(f"{{{k}}}", str(v))
    return value

def _sub_dict(d: Any, p: dict) -> Any:
    if isinstance(d, dict): return {k: _sub_dict(v, p) for k, v in d.items()}
    if isinstance(d, list): return [_sub_dict(i, p) for i in d]
    return _sub(d, p)

# --- IMResponse ---

class IMResponse:
    """Assembles one HTMX HTTP response (OOB swaps + HX-Trigger headers)."""
    def __init__(self):
        self._triggers: dict = {}
        self._oob: list = []

    def trigger(self, event: str, detail: Any = True) -> "IMResponse": self._triggers[event] = detail; return self
    def oob(self, html: str, element_id: str, swap: str = "innerHTML") -> "IMResponse": self._oob.append(f"""<div id="{element_id}" hx-swap-oob="{swap}">{html}</div>"""); return self
    def raw(self, html: str) -> "IMResponse": self._oob.append(html); return self
    def status(self, message: str, level: str = "info") -> "IMResponse": return self.oob(f"""<span class="im-status-{level}">{message}</span>""", "im-status-bar")
    def build(self, body: str = "") -> HTMLResponse:
        full = body + "".join(self._oob)
        return HTMLResponse(full or " ", headers={"HX-Trigger": json.dumps(self._triggers)} if self._triggers else {})

# --- WebFrame ---

class WSRequestProxy:
    """Lightweight request proxy carrying authenticated username and real role across WS intent boundaries."""
    def __init__(self, username: str = "", role: str = "user", user_id: int = 0):
        class _U:
            def __init__(s, n, r, uid): s.username = n; s.role = r; s.id = uid
        class _S: pass
        self.state = _S(); self.state.user = _U(username, role, user_id)
        class _H:
            def get(self, k, d=""): return d
        self.headers = _H(); self.cookies = {}

async def route_ws_intent(user_id: str, data: dict, role: str = "user", uid: int = 0) -> Optional[str]:
    """Route WS intent through IM registry using the user's real role."""
    intent_type = data.get("type", "")
    if not intent_type: return None
    branch, lvl, target_im = data.get("branch", ""), int(data.get("lvl", 1)), None
    if branch:
        for level_ims in _IM_CLASS_REGISTRY.values():
            if branch in level_ims: target_im = level_ims[branch]; break
    if target_im is None:
        for check_lvl in sorted(_IM_CLASS_REGISTRY.keys(), key=lambda l: abs(l - lvl)):
            for im in _IM_CLASS_REGISTRY.get(check_lvl, {}).values():
                if intent_type in im.scripts: target_im = im; break
            if target_im: break
    if target_im is None or intent_type not in target_im.scripts: return None
    result = await target_im.run_script(target_im.scripts[intent_type], WSRequestProxy(username=user_id, role=role, user_id=uid), data, IMResponse())
    if not isinstance(result, IMResponse): return None
    html = result.build("").body.decode()
    return html if html.strip() else None

class WebFrame:
    def __init__(self, im: "InterfaceManager"): self.im = im
    async def handle_intent(self, intent: dict) -> dict: return await self.im.handle_intent(intent)
    async def render(self, response: dict) -> HTMLResponse: return HTMLResponse(response.get("content", "")) if response.get("type") == "html" else JSONResponse(response)
    async def handle_initial_load(self, user_id: str, nesting_level: int, branch_id: str): await push_to_client(user_id, {"t": "get_dom_structure", "qid": uuid.uuid4().hex[:8], "level": nesting_level, "branch_id": branch_id})

    async def translate_web_initialization(self, dom_elements: List[dict], db: Session):
        new_registrations = []
        for el in dom_elements:
            el_id = el.get("id") or f"gen_{uuid.uuid4().hex[:6]}"
            unique_key = f"{self.im.branch_id}_{el_id}"
            if not db.query(ElementRegistry).filter_by(id=unique_key).first():
                db.add(ElementRegistry(id=unique_key, branch_id=self.im.branch_id, nesting_level=self.im.nesting_level, element_id=el_id, role=el.get("role"), scope=el.get("scope"), metadata_json=el))
                new_registrations.append(el_id)
            self.im._registry_cache[(el.get("scope"), el.get("role"))] = el_id
        db.commit()
        self.im._dbg(f"Registered {len(new_registrations)} new elements to branch registry.")
        return new_registrations

    async def sync_registry_to_dom(self, user_id: str, db: Session):
        elms = db.query(ElementRegistry).filter_by(branch_id=self.im.branch_id).all()
        updates = [{"old_id": e.element_id, "new_id": e.id, "hx_post": "/im/in", "hx_trigger": "click" if e.role == "button" else "change"} for e in elms]
        if updates: await push_to_client(user_id, {"t": "sync_dom", "updates": updates})

# --- Interface Manager ---

class InterfaceManager:
    def __init__(self, nesting_level: int = 1, branch_id: str = None, db_path: str = "im_registry.db", operating_mode=None):
        self.branch_id = branch_id or str(uuid.uuid4())
        self.nesting_level = nesting_level
        self._registry_cache = {}
        self.scripts = {}
        db_file = pathlib.Path(db_path if db_path.startswith(("./", "/")) else f"./data/{db_path}")
        db_file.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine)
        self.om = (operating_mode or WebFrame)(self)
        register_im(self, self.nesting_level, self.branch_id)

    def template_context(self, extra: dict = None) -> dict: return {"shell_id": self.branch_id, "nesting_level": self.nesting_level, **(extra or {})}
    def _dbg(self, *args): print(f"[IM][lvl:{self.nesting_level}|Branch:{self.branch_id[:8]}]", *args)

    def resolve_target(self, target: Any) -> Optional[str]:
        if isinstance(target, dict):
            key = (target.get("scope"), target.get("role"))
            if key in self._registry_cache: return self._registry_cache[key]
            db = self.Session()
            res = db.query(ElementRegistry).filter_by(branch_id=self.branch_id, scope=target.get("scope"), role=target.get("role")).first()
            db.close()
        else:
            if target in self._registry_cache: return self._registry_cache[target]
            db = self.Session()
            res = db.query(ElementRegistry).filter_by(branch_id=self.branch_id, role=target).first()
            db.close()
            key = target
        if res:
            self._registry_cache[key] = res.element_id
            return res.element_id
        return None

    def mount_child(self, branch_id: str, manager: "InterfaceManager"):
        if not hasattr(self, "children"): self.children = {}
        self.children[branch_id] = manager
        manager.parent = self

    async def handle_intent(self, intent: dict, request: Request = None) -> dict:
        intent_type = intent.get("type")
        if intent_type == "initial_load": return {"status": "ok", "type": "initial_load"}
        if intent_type == "update_state": return await self.handle_state_update(intent, request)
        if intent_type == "query_element": return {"status": "ok", "element_id": self.resolve_target(intent.get("target", intent.get("id")))}
        if intent_type == "clipboard_set":
            user = getattr(request.state, "user", None) if request else None
            if user: await push_clipboard(str(user.id), intent.get("value", ""))
            return {"status": "ok"}
        if intent_type in self.scripts: return await self.run_script(self.scripts[intent_type], request, intent, IMResponse())
        if intent_type in _SCRIPTS: return await self.run_script(_SCRIPTS[intent_type], request, intent, IMResponse())
        return {"status": "error", "message": f"Unknown intent type: {intent_type}"}

    async def handle_state_update(self, intent: dict, request: Request) -> dict:
        data, scope, namespace, key = intent.get("data"), intent.get("scope"), intent.get("namespace"), intent.get("key")
        if not all([data is not None, scope, namespace, key]): return {"status": "error", "message": "Missing required fields for state update"}
        try:
            await set_state(request, data, scope=scope, namespace=namespace, key=key)
            return {"status": "success"}
        except Exception as e: return {"status": "error", "message": str(e)}

    async def run_script(self, steps: list, request: Request, payload: dict, imr: IMResponse) -> IMResponse:
        """Runs steps sequentially. Exceptions log a full traceback AND surface in #im-status-bar so errors are never silent."""
        p = dict(payload["intent"]) if isinstance(payload.get("intent"), dict) else dict(payload)
        user = getattr(request.state, "user", None) if request else None
        user_id = str(getattr(user, "id", "")) if user else ""
        for step in steps:
            try:
                if callable(step): imr = await step(request, p, imr)
                elif isinstance(step, dict):
                    t = step.get("type")
                    if t == "oob": imr.oob(_sub_dict(step.get("html", ""), p), _sub(step.get("id", ""), p), step.get("swap", "innerHTML"))
                    elif t == "trigger": imr.trigger(_sub(step.get("event", ""), p), step.get("detail"))
                    elif t == "state_write": await set_state(request, _sub_dict(step.get("value"), p), scope=step.get("scope", "user"), namespace=step.get("namespace"), key=step.get("key"))
                    elif t == "push": await push_to_client(user_id, _sub_dict(step.get("payload", {}), p))
                    elif t == "query": p.update(await query_element(user_id, _sub(step.get("id", ""), p), step.get("fields")))
            except Exception as e:
                traceback.print_exc()
                safe_err = f"{type(e).__name__}: {e}".replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                imr.status(f"""Intent error ({p.get("type", "")}): {safe_err}""", "error")
        return imr

# --- Routes ---

@router.post("/in")
async def handle_intent_route(request: Request) -> HTMLResponse:
    if getattr(request.state, "user", None) is None: raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        ct = request.headers.get("content-type", "")
        if "application/json" in ct:
            body = await request.json()
        else:
            form = await request.form(max_part_size=32 * 1024 * 1024)
            body = {key: (vals if len(vals) > 1 else vals[0]) for key in form.keys() for vals in [form.getlist(key)]}
        if "payload" in body and isinstance(body.get("payload"), str):
            try: body.update(json.loads(body["payload"]))
            except Exception: pass
        hx_prompt = request.headers.get("HX-Prompt")
        if hx_prompt is not None and "name" not in body: body["name"] = hx_prompt
        intent_type, lvl, branch = body.get("type", ""), int(body.get("lvl", 1)), body.get("branch", "")
        print(f"""[IM] in type={intent_type} lvl={lvl} branch={branch[:8]} user={getattr(request.state.user, "username", None)} fields={[k for k in body if k not in ("type", "lvl", "branch", "t")]}""", flush=True)
        target_im = None
        if branch:
            for level_ims in _IM_CLASS_REGISTRY.values():
                if branch in level_ims: target_im = level_ims[branch]; break
        if target_im is None:
            for check_lvl in sorted(_IM_CLASS_REGISTRY.keys(), key=lambda l: abs(l - lvl)):
                for im in _IM_CLASS_REGISTRY.get(check_lvl, {}).values():
                    if intent_type in im.scripts: target_im = im; break
                if target_im: break
        if target_im is None and intent_type in _SCRIPTS:
            for check_lvl in sorted(_IM_CLASS_REGISTRY.keys(), key=lambda l: abs(l - lvl)):
                if (ims := _IM_CLASS_REGISTRY.get(check_lvl, {})): target_im = next(iter(ims.values())); break
        if target_im is None:
            if intent_type in ("tap", "focus_change"): return HTMLResponse(" ")
            print(f"[IM] no handler for intent={intent_type}")
            return HTMLResponse(" ")
        result = await target_im.handle_intent(body, request)
        if isinstance(result, IMResponse): return result.build()
        if isinstance(result, (HTMLResponse, JSONResponse)): return result
        return HTMLResponse(" ")
    except Exception as e:
        print(f"[IM] handle_intent error: {e}")
        return HTMLResponse(" ", status_code=500)

@router.get("/out/{eid}")
async def get_element_html(eid: str) -> HTMLResponse:
    html = _ELEMENT_HTML_CACHE.get(eid)
    return HTMLResponse(html) if html else HTMLResponse("<!-- element not found -->", status_code=404)

@router.get("/context/{module_name}")
async def get_module_context(module_name: str) -> JSONResponse: return JSONResponse(get_descriptor(module_name).get("input_bridge", []))

_CLIPBOARD: dict[str, str] = {}
async def push_clipboard(user_id: str, value: str) -> None:
    _CLIPBOARD[user_id] = value
    await push_to_client(user_id, {"t": "clipboard_sync", "value": value})

@router.get("/clipboard")
async def get_clipboard(request: Request) -> JSONResponse:
    user = getattr(request.state, "user", None)
    return JSONResponse({"value": _CLIPBOARD.get(str(user.id), "") if user else ""})

_ELEMENT_QUERIES: dict[str, "asyncio.Future[dict]"] = {}
async def query_element(user_id: str, element_id: str, fields: list = None, timeout: float = 3.0) -> dict:
    if not _WS_MANAGER: return {}
    qid = uuid.uuid4().hex[:8]
    fut: asyncio.Future = asyncio.get_running_loop().create_future()
    _ELEMENT_QUERIES[qid] = fut
    await push_to_client(user_id, {"t": "query", "qid": qid, "id": element_id, "fields": fields or []})
    try: return await asyncio.wait_for(asyncio.shield(fut), timeout=timeout)
    except asyncio.TimeoutError: return {}
    finally: _ELEMENT_QUERIES.pop(qid, None)

@router.post("/element_data")
async def receive_element_data(request: Request) -> HTMLResponse:
    ct = request.headers.get("content-type", "")
    body = await request.json() if "application/json" in ct else dict(await request.form())
    try: data = json.loads(body.get("data", "{}"))
    except Exception: data = {}
    fut = _ELEMENT_QUERIES.get(body.get("qid", ""))
    if fut and not fut.done(): fut.set_result(data)
    return HTMLResponse(" ")
