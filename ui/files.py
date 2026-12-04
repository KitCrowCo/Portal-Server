"""ui/files.py - Root-isolated FileManager, folder/item pickers, upload/move modals, ImageGallery + thumbnails, keyed keyboard dispatch, and ShadowStore."""
import json, uuid, time, shutil, base64, asyncio, difflib, hashlib, mimetypes
from pathlib import Path
from fastapi import HTTPException
from PIL import Image as _PILImageThumb
from ..style import UI
from ..file_server import notify_manual_mutation
from .text import sanitize_filename, _safe

mimetypes.add_type("image/svg+xml", ".svg")

THUMB_MAX_SIDE = 220
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")

# --- File Manager ---

class FileManager:
    def __init__(self, root_dir: str | Path, IM = None, TM = None, on_change = None):
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.IM, self.TM = IM, TM
        self.on_change = on_change or self._default_notify_server
        if self.IM and self.TM:
            p = self.TM.intent_prefix
            self.IM.scripts[f"{p}_open_file"] = [self._intent_open_file]
            self.IM.scripts[f"{p}_save_file"] = [self._intent_save_file]

    def _default_notify_server(self, target: str | list[str], event_type: str = "modified"):
        targets = [target] if isinstance(target, str) else target
        notify_manual_mutation([self.resolve(t).as_posix() for t in targets], event_type)

    def _trigger_change(self, target: str | list[str] = "", event_type: str = "modified"):
        if not self.on_change: return
        if asyncio.iscoroutinefunction(self.on_change):
            try: coro = self.on_change(target, event_type)
            except TypeError: coro = self.on_change(target)
            try: asyncio.get_running_loop().create_task(coro)
            except RuntimeError: asyncio.run(coro)
        else:
            try: self.on_change(target, event_type)
            except TypeError: self.on_change(target)

    def resolve(self, rel_path: str) -> Path:
        if rel_path in (None, "", "."): return self.root
        p = (self.root / rel_path).resolve()
        try: p.relative_to(self.root)
        except ValueError: raise HTTPException(status_code=400, detail="Path outside allowed root")
        return p

    def read(self, rel_path: str) -> str:
        path = self.resolve(rel_path)
        if not path.is_file(): raise HTTPException(status_code=404, detail="File not found")
        return path.read_text(encoding="utf-8")

    def write(self, rel_path: str, content: str) -> bool:
        path = self.resolve(rel_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        self._trigger_change(rel_path, "modified")
        return True

    def write_bytes(self, rel_path: str, content: bytes) -> bool:
        path = self.resolve(rel_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        self._trigger_change(rel_path, "modified")
        return True

    def append(self, rel_path: str, content: str) -> bool:
        path = self.resolve(rel_path)
        if not path.exists(): return self.write(rel_path, content)
        with path.open("a", encoding="utf-8") as f: f.write(content)
        self._trigger_change(rel_path, "modified")
        return True

    def delete(self, rel_path: str) -> bool:
        path = self.resolve(rel_path)
        if not path.exists(): return False
        shutil.rmtree(path) if path.is_dir() else path.unlink()
        self._trigger_change(rel_path, "deleted")
        return True

    def rename(self, rel_path: str, new_name: str) -> str:
        path = self.resolve(rel_path)
        if not path.exists(): raise HTTPException(status_code=404, detail="File not found")
        new_path = path.parent / Path(new_name).name
        if new_path.exists() and new_path != path: raise HTTPException(status_code=409, detail=f"{new_path.name} already exists here")
        path.rename(new_path)
        new_rel = str(new_path.relative_to(self.root)).replace("\\", "/")
        self._trigger_change(rel_path, "deleted")
        self._trigger_change(new_rel, "created")
        return new_rel

    def move(self, rel_path: str, dest_dir_rel: str) -> str:
        path, dest_dir = self.resolve(rel_path), self.resolve(dest_dir_rel)
        if not path.exists(): raise HTTPException(status_code=404, detail="File not found")
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / path.name
        if dest_path.exists() and dest_path != path: raise HTTPException(status_code=409, detail=f"""{path.name} already exists in {dest_dir_rel or "the root"}""")
        shutil.move(str(path), str(dest_path))
        new_rel = str(dest_path.relative_to(self.root)).replace("\\", "/")
        self._trigger_change(rel_path, "deleted")
        self._trigger_change(new_rel, "created")
        return new_rel

    def copy(self, rel_path: str, dest_rel_path: str) -> str:
        path, dest_path = self.resolve(rel_path), self.resolve(dest_rel_path)
        if not path.exists(): raise HTTPException(status_code=404, detail="File not found")
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(path, dest_path, dirs_exist_ok=True) if path.is_dir() else shutil.copy2(path, dest_path)
        new_rel = str(dest_path.relative_to(self.root)).replace("\\", "/")
        self._trigger_change(new_rel, "created")
        return new_rel

    def batch_rename(self, rels: list, prefix: str, start: int = 1, pad: int = 3) -> list:
        out = []
        for i, rel in enumerate(rels):
            src = self.resolve(rel)
            if not src.exists() or src.is_dir(): continue
            dest = src.parent / f"{prefix}{start + i:0{pad}d}{src.suffix}"
            if dest.exists(): continue
            src.rename(dest)
            out.append(str(dest.relative_to(self.root)).replace("\\", "/"))
        if out: self._trigger_change(rels + out, "modified")
        return out

    def batch_delete(self, rels: list) -> int: return sum(1 for rel in rels if self.delete(rel))

    def free_name(self, rel_path: str) -> str:
        p, n = Path(rel_path), 2
        while self.resolve(str(p)).exists(): p, n = Path(rel_path).with_name(f"{Path(rel_path).stem}-{n}{Path(rel_path).suffix}"), n + 1
        return str(p).replace("\\", "/")

    def batch_move(self, rels: list, dest_dir_rel: str) -> list:
        out = [self.move(rel, dest_dir_rel) for rel in rels if self.resolve(rel).exists()]
        if out: self._trigger_change(rels + out, "modified")
        return out

    def folder_picker_html(self, selected: str = "", filter_fn = None, wire_to_input_id: str = "") -> str:
        onclick_extra = f" this.closest('.folder-picker-root').querySelector('#{wire_to_input_id}').value=this.value;" if wire_to_input_id else ""
        def _walk(rel="", depth=0):
            out = ""
            for child_rel, d, _ in UI.list_children(self.resolve(rel), self.root, filter_fn, dirs_only=True):
                children_html = _walk(child_rel, depth + 1)
                is_ancestor = selected == child_rel or selected.startswith(child_rel + "/")
                radio = f"""<input type="radio" name="parent" value="{child_rel}" {"checked" if child_rel == selected else ""} onclick="event.stopPropagation();{onclick_extra}">"""
                if children_html: out += f"""<details {"open" if is_ancestor else ""} style="margin:0;"><summary style="display:flex;align-items:center;gap:.3rem;padding:.15rem .3rem;padding-left:{depth * 0.9 + 0.3}rem;font-size:.78rem;cursor:pointer;list-style:none;"><span class="fp-mark"></span>{radio} &#x1F4C1; {UI.escape(d.name)}</summary>{children_html}</details>"""
                else: out += f"""<label style="display:flex;align-items:center;gap:.3rem;padding:.15rem .3rem;padding-left:{depth * 0.9 + 0.3}rem;font-size:.78rem;cursor:pointer;"><span class="fp-mark"></span>{radio} &#x1F4C1; {UI.escape(d.name)}</label>"""
            return out
        return f"""<div class="folder-picker-root" style="max-height:14rem;overflow-y:auto;border:var(--border-thick) solid var(--border);border-radius:var(--radius);padding:.3rem"><label style="display:flex;align-items:center;gap:.3rem;padding:.15rem .3rem;font-size:.8rem;cursor:pointer;"><input type="radio" name="parent" value="" {"checked" if not selected else ""} onclick="event.stopPropagation();{onclick_extra}"> &#x1F4C1; (root)</label><div style="padding-left:.9rem">{_walk()}</div></div>"""

    def items_picker_html(self, selected: list = (), wire_to_input_id: str = "", filter_fn=None, thumb_url=None) -> str:
        sel = set(selected or [])
        on = f"""onclick="event.stopPropagation();var r=this.closest('.items-picker-root');document.getElementById('{wire_to_input_id}').value=JSON.stringify([...r.querySelectorAll('input[type=checkbox]:checked')].map(e=>e.value));" """
        box = lambda rel: f"""<input type="checkbox" value="{UI.escape(rel)}" {"checked" if rel in sel else ""} {on}>"""
        def _walk(rel="", depth=0):
            out = ""
            for child_rel, d, is_dir in UI.list_children(self.resolve(rel), self.root, filter_fn):
                pad = f"padding:.15rem .3rem;padding-left:{depth * 0.9 + 0.3}rem;font-size:.78rem;"
                if not is_dir:
                    thumb = f"""<img src="{UI.escape(thumb_url(child_rel))}" loading="lazy" alt="" style="width:3rem;height:3rem;object-fit:contain;background:var(--bg);border-radius:.2rem;flex-shrink:0">""" if thumb_url and d.suffix.lower() in IMAGE_SUFFIXES else "&#x1F4C4;"
                    out += f"""<label style="display:flex;align-items:center;gap:.3rem;{pad}cursor:pointer;">{box(child_rel)} {thumb} {UI.escape(d.name)}</label>"""
                else:
                    out += f"""<details {"open" if any(x.startswith(child_rel + "/") for x in sel) else ""} style="margin:0;"><summary style="display:flex;align-items:center;gap:.3rem;{pad}cursor:pointer;list-style:none;">{box(child_rel)} &#x1F4C1; {UI.escape(d.name)}</summary>{_walk(child_rel, depth + 1)}</details>"""
            return out
        return f"""<div class="items-picker-root" style="max-height:16rem;overflow-y:auto;border:var(--border-thick) solid var(--border);border-radius:var(--radius);padding:.3rem">{_walk() or '<i style="color:var(--text_muted);font-size:.75rem">empty</i>'}</div>"""

    async def save_uploads(self, parent_rel: str, files: list, rel_paths: list[str] = None, on_complete=None) -> list[str]:
        saved = []
        for i, f in enumerate(files):
            if not getattr(f, "filename", ""): continue
            rel = self.safe_rel(rel_paths[i] if rel_paths and i < len(rel_paths) else f.filename)
            dest = self.resolve(parent_rel) / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with dest.open("wb") as out:
                while chunk := await f.read(65536): out.write(chunk)
            saved.append(str(Path(parent_rel) / rel).replace("\\", "/") if parent_rel else rel)
        if on_complete and saved: await on_complete(saved) if asyncio.iscoroutinefunction(on_complete) else on_complete(saved)
        if saved: self._trigger_change(saved, "created")
        return saved

    def new_item_modal_html(self, modal_id: str, create_url: str = "", parent: str = "", target_id: str = "body", swap: str = "none", filter_fn=None, intent_type: str = "", branch: str = "", lvl: int = 1) -> str: return new_item_modal_html(modal_id, create_url, self.folder_picker_html(parent, filter_fn), target_id, swap, intent_type=intent_type, branch=branch, lvl=lvl)
    def move_modal_html(self, modal_id: str, move_url: str, item_path: str, target_id: str = "body", swap: str = "none", filter_fn=None) -> str: return move_modal_html(modal_id, move_url, self.folder_picker_html(filter_fn=filter_fn), item_path, target_id, swap)

    async def _intent_open_file(self, request, payload: dict, imr):
        rel_path = payload.get("path")
        if not rel_path: return imr
        try: self.read(rel_path); filename = Path(rel_path).name
        except HTTPException: return imr
        return await self.TM._open(request, {"id": f"doc-{uuid.uuid5(uuid.NAMESPACE_URL, rel_path).hex[:8]}", "label": filename, "icon": "&#x1F4C4;", "path": rel_path, "dirty": False}, imr)

    async def _intent_save_file(self, request, payload: dict, imr):
        rel_path, content = payload.get("path"), payload.get("content", "")
        if not rel_path: return imr
        self.write(rel_path, content)
        state, tab_id = await self.TM._load(request), payload.get("id")
        if tab_id and tab_id in state.get("tabs", {}):
            state["tabs"][tab_id]["dirty"] = False
            await self.TM._save(request, state)
            imr.oob('<span class="saved-indicator" style="color:var(--accent);font-size:.8rem">Saved</span>', f"editor-autosave-{tab_id}")
        return imr

    def safe_join(self, parent_rel: str, name: str, default_ext: str = "") -> Path:
        clean = sanitize_filename(name)
        if default_ext and "." not in clean: clean = f"{clean}.{default_ext.lstrip('.')}"
        return self.resolve(parent_rel) / clean

    def safe_rel(self, rel_path: str) -> str: return "/".join(sanitize_filename(p) for p in rel_path.replace("\\", "/").split("/") if p not in ("", ".", ".."))

# --- File Browser Modals ---

def _modal_target(target_id: str) -> str: return target_id if target_id == "body" else f"#{target_id}"

def new_item_modal_html(modal_id: str, create_url: str = "", picker_html: str = "", target_id: str = "body", swap: str = "none", allow_upload: bool = True, intent_type: str = "", branch: str = "", lvl: int = 1) -> str:
    post_target = "/im/in" if intent_type else create_url
    hidden_intent = f"""<input type="hidden" name="type" value="{intent_type}"><input type="hidden" name="branch" value="{branch}"><input type="hidden" name="lvl" value="{lvl}">""" if intent_type else ""
    upload_radios = f"""<label style="display:flex;align-items:center;gap:.4rem;font-size:.8rem"><input type="radio" name="kind" value="upload" onchange="nimShowUpload('{modal_id}',false)"> Upload file(s)</label><label style="display:flex;align-items:center;gap:.4rem;font-size:.8rem"><input type="radio" name="kind" value="upload_folder" onchange="nimShowUpload('{modal_id}',true)"> Upload folder</label>""" if allow_upload else ""
    body = f"""<form id="nim-form-{modal_id}" hx-post="{post_target}" hx-target="{_modal_target(target_id)}" hx-swap="{swap}" hx-encoding="multipart/form-data" onsubmit="setTimeout(function(){{UI_closeModal('{modal_id}')}},50)" style="display:flex;flex-direction:column;gap:.6rem">
                    {hidden_intent}
                    <div id="nim-name-{modal_id}"><label style="font-size:.75rem;color:var(--text_muted)">Name<input type="text" name="name" class="module-select" placeholder="page.md or folder-name" style="width:100%"></label></div>
                    <div id="nim-upload-{modal_id}" style="display:none"><label style="font-size:.75rem;color:var(--text_muted)">Files<input type="file" id="nim-file-{modal_id}" name="upload" multiple class="module-select" style="width:100%" onchange="nimComputeRelPaths('{modal_id}')"></label><input type="hidden" name="rel_paths" id="nim-relpaths-{modal_id}"></div>
                    <label style="display:flex;align-items:center;gap:.4rem;font-size:.8rem"><input type="radio" name="kind" value="file" checked onchange="nimShowUpload('{modal_id}',false,true)"> File</label>
                    <label style="display:flex;align-items:center;gap:.4rem;font-size:.8rem"><input type="radio" name="kind" value="folder" onchange="nimShowUpload('{modal_id}',false,true)"> Folder</label>
                    {upload_radios}
                    <div style="font-size:.75rem;color:var(--text_muted)">Location</div>
                    {picker_html}
                    <button type="submit" class="ui-btn" style="margin-top:.3rem">Create</button>
                </form>
                <script>
                function nimShowUpload(mid, isDir, hide) {{
                    var u = document.getElementById('nim-upload-'+mid), n = document.getElementById('nim-name-'+mid), f = document.getElementById('nim-file-'+mid);
                    if (hide) {{ u.style.display='none'; n.style.display='block'; return; }}
                    u.style.display='block'; n.style.display='none';
                    if (isDir) f.setAttribute('webkitdirectory',''); else f.removeAttribute('webkitdirectory');
                }}
                function nimComputeRelPaths(mid) {{
                    var f = document.getElementById('nim-file-'+mid);
                    document.getElementById('nim-relpaths-'+mid).value = JSON.stringify(Array.from(f.files).map(function(file){{ return file.webkitRelativePath || file.name; }}));
                }}
                </script>"""
    return UI.modal(modal_id, "New File / Folder / Upload", body)

def move_modal_html(modal_id: str, move_url: str, picker_html: str, item_path: str, target_id: str = "body", swap: str = "none", intent_type: str = "", branch: str = "", lvl: int = 1) -> str:
    post_target = "/im/in" if intent_type else move_url
    hidden_intent = f"""<input type="hidden" name="type" value="{intent_type}"><input type="hidden" name="branch" value="{branch}"><input type="hidden" name="lvl" value="{lvl}">""" if intent_type else ""
    return UI.modal(modal_id, "Move Item", f"""<form hx-post="{post_target}" hx-target="{_modal_target(target_id)}" hx-swap="{swap}" onsubmit="setTimeout(function(){{UI_closeModal('{modal_id}')}},50)" style="display:flex; flex-direction:column; gap:.4rem">{hidden_intent}<input type="hidden" name="path" value="{UI.escape(item_path)}"><div style="font-size:.7rem;color:var(--text_muted)">Move &ldquo;{UI.escape(item_path)}&rdquo; to:</div>{picker_html}<button type="submit" class="ui-btn" style="margin-top:.3rem">Move</button></form>""")

# --- Image Tools & Gallery ---

def ensure_thumb_cached(fm, rel: str, max_side: int = THUMB_MAX_SIDE) -> Path | None:
    try:
        src = fm.resolve(rel)
        if not src.exists(): return None
        stat = src.stat()
        thumbs_dir = fm.root / ".thumbs"; thumbs_dir.mkdir(exist_ok=True)
        thumb_path = thumbs_dir / f"""{hashlib.sha1(f"{rel}|{stat.st_mtime}|{max_side}".encode()).hexdigest()[:24]}.jpg"""
        if not thumb_path.exists():
            img = _PILImageThumb.open(src)
            if img.mode not in ("RGB", "L"): img = img.convert("RGB")
            img.thumbnail((max_side, max_side))
            img.save(thumb_path, format="JPEG", quality=78)
        return thumb_path
    except Exception: return None

def thumb_data_uri(fm, rel: str, max_side: int = THUMB_MAX_SIDE) -> str:
    p = ensure_thumb_cached(fm, rel, max_side)
    return f"data:image/jpeg;base64,{base64.b64encode(p.read_bytes()).decode()}" if p else ""

def _parse_targets(raw) -> list:
    if isinstance(raw, list): return raw
    if isinstance(raw, str):
        raw = raw.strip()
        if raw.startswith("["):
            try: return json.loads(raw)
            except Exception: pass
        return [raw] if raw else []
    return []

_KEY_ROLE_REGISTRY: dict = {}
def register_key_role(role_prefix: str, handler): _KEY_ROLE_REGISTRY[role_prefix] = handler

async def _dispatch_key_by_role(request, payload, imr):
    handler = _KEY_ROLE_REGISTRY.get(payload.get("element_role", ""))
    return await handler(request, payload, imr) if handler else imr

def ensure_key_dispatch(IM):
    if "key" not in IM.scripts: IM.scripts["key"] = [_dispatch_key_by_role]

IMAGE_GALLERY_JS = """
function igalCheckedTargets(prefix) {
    return Array.from(document.querySelectorAll('#igal-grid-'+prefix+' input.igal-checkbox:checked')).map(function(c){ return c.value; });
}
function igalMoveConfirm(prefix, dir, lvl) {
    var picked = document.querySelector('#modal-igal-move-'+prefix+' input[name="parent"]:checked');
    var typed = document.getElementById('igal-mv-new-'+prefix);
    var base = picked ? picked.value : '', sub = typed ? typed.value.trim().replace(/^[/]+|[/]+$/g, '') : '';
    var dest = sub ? (base ? base + '/' + sub : sub) : base;
    var targets = igalCheckedTargets(prefix);
    UI_closeModal('igal-move-'+prefix);
    if (!targets.length) return;
    htmx.ajax('POST', '/im/in', {values: {type: prefix+'_move', branch: prefix, lvl: lvl, dir: dir, name: dest, delete_targets: JSON.stringify(targets)}, swap: 'none'});
}
"""

class ImageGallery:
    """Folder-aware image browser + lightbox root-isolated via FileManager."""
    CSS = """
    .igal-shell{display:flex;flex-direction:column;height:100%;overflow:hidden}
    .igal-crumbs{display:flex;gap:.3rem;align-items:center;padding:.4rem .6rem;border-bottom:var(--border-thick) solid var(--border);font-size:.7rem;flex-wrap:wrap;flex-shrink:0}
    .igal-crumb{cursor:pointer;color:var(--text_muted)}
    .igal-crumb:hover{color:var(--accent)}
    .igal-grid{flex:1;overflow-y:auto;display:grid;grid-template-columns:repeat(auto-fill,minmax(var(--igal-thumb,10rem),1fr));grid-auto-rows:max-content;gap:.2rem;padding:.4rem;align-items:start;align-content:start}
    .igal-folder{display:flex;flex-direction:column;align-items:center;justify-content:center;aspect-ratio:1;cursor:pointer;border:var(--border-thick) solid var(--border);border-radius:var(--radius);gap:.3rem;background:var(--glass)}
    .igal-folder:hover{border-color:var(--accent)}
    .igal-card{position:relative; display:flex; flex-direction:column; overflow:hidden; border-radius:var(--radius); border:var(--border-thick) solid var(--border);}
    .igal-thumb-wrap{width:100%;aspect-ratio:1 / 1;background:var(--bg);display:flex;align-items:center;justify-content:center;overflow:hidden;cursor:zoom-in}
    .igal-thumb-wrap img{width:100%;height:100%;object-fit:contain}
    .igal-lightbox{position:fixed;inset:0;background:rgba(0,0,0,.9);z-index:9000;display:flex;flex-direction:column}
    .igal-lb-top{display:flex;justify-content:space-between;align-items:center;padding:.6rem 1rem;color:#fff;font-size:.78rem;flex-shrink:0}
    .igal-lb-body{flex:1;display:flex;align-items:center;justify-content:center;overflow:hidden;position:relative}
    .igal-lb-body img{max-width:95vw;max-height:80vh;object-fit:contain;transition:transform .15s}
    .igal-lb-nav{position:absolute;top:50%;transform:translateY(-50%);background:rgba(255,255,255,.1);border:none;color:#fff;font-size:1.4rem;padding:.6rem .9rem;cursor:pointer;border-radius:var(--radius)}
    .igal-lb-nav.prev{left:1rem}.igal-lb-nav.next{right:1rem}
    .igal-lb-bottom{display:flex;justify-content:center;gap:.5rem;padding:.6rem;flex-shrink:0}
    .igal-checkbox{position:absolute; top:.4rem; left:.4rem; z-index:10; width:1.2rem; height:1.2rem; cursor:pointer;}
    .igal-controls{margin-left:auto;}
    .igal-folder-wrap{position:relative;}
    .igal-item-btn{background:none; border:none; color:var(--text_muted); cursor:pointer; font-size:.65rem; padding:.1rem .2rem; border-radius:.2rem; line-height:1.4; flex-shrink:0;}
    .igal-item-btn:hover{color:var(--accent); background:var(--accent_dim);}
    .igal-folder-wrap .igal-item-btn{position:absolute; top:.2rem; right:.2rem; opacity:0; transition:opacity .15s; background:var(--bg_panel);}
    .igal-folder-wrap:hover .igal-item-btn{opacity:1;}
    .igal-card-footer{display:flex; align-items:center; gap:.1rem; padding:.1rem .2rem; border-top:var(--border-thick) solid var(--border);}
    """
    IMG_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}

    def __init__(self, root_dir, IM=None, intent_prefix="igal", nesting_level=1, file_manager=None, select_mode=False, on_select=None, full_url_fn=None, transfer_targets: dict = None):
        self.fm, self.IM, self.intent_prefix, self.nesting_level = file_manager, IM, intent_prefix, nesting_level
        self.select_mode, self.on_select, self.full_url_fn, self.transfer_targets = select_mode, on_select, full_url_fn, transfer_targets or {}
        if self.IM:
            p = self.intent_prefix
            self.IM.scripts[f"{p}_browse"] = [self._im_browse]
            self.IM.scripts[f"{p}_create_folder"] = [self._intent_create_folder]
            self.IM.scripts[f"{p}_rename"] = [self._intent_rename]
            register_key_role(self.intent_prefix, self._im_key)
            register_key_role(f"{self.intent_prefix}_lb", self._im_lb_key)
            ensure_key_dispatch(self.IM)
            if self.select_mode and self.on_select: self.IM.scripts[f"{p}_pick"] = [self.on_select]
            else:
                for k, fn in (("lightbox", self._im_lightbox), ("move", self._intent_move), ("meta", self._intent_meta), ("delete", self._intent_delete), ("move_modal", self._im_move_modal), ("key", self._im_key), ("lb_action", self._im_lb_action)):
                    self.IM.scripts[f"{p}_{k}"] = [fn]
            if self.transfer_targets and not self.select_mode: self.IM.scripts[f"{p}_transfer"] = [self._intent_transfer]

    def _data_uri(self, rel: str) -> str:
        try:
            path = self.fm.resolve(rel)
            mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
            return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"
        except Exception: return ""

    def _entries(self, rel_dir: str, limit: int = None):
        root, dirs, files = self.fm.resolve(rel_dir), [], []
        for child_rel, path, is_dir in UI.list_children(root, root):
            full_rel = f"{rel_dir}/{child_rel}".strip("/") if rel_dir else child_rel
            if is_dir: dirs.append((full_rel, path.name))
            elif path.suffix.lower() in self.IMG_EXTS: files.append((full_rel, path.name, path.stat().st_mtime))
        files.sort(key=lambda x: x[2], reverse=True)
        return dirs, (files[:limit] if limit else files), len(files)

    def render_shell(self, rel_dir: str = "", include_css: bool = True, limit: int = 60) -> str:
        style_tag, p = f"<style>{self.CSS}</style>" if include_css else "", self.intent_prefix
        return f"""{style_tag}<div class="igal-shell" id="igal-shell-{p}">{self._crumbs_html(rel_dir)}<div class="igal-grid" id="igal-grid-{p}" tabindex="0" data-im-role="{p}" data-im-scope="{_safe(rel_dir)}" data-im-keys="Delete Backspace" data-im-read="input.igal-checkbox:checked">{self.grid_html(rel_dir, limit)}</div><div id="igal-lightbox-slot-{p}"></div></div>"""

    def lightbox_html(self, rel_dir: str, index: int) -> str:
        _, files, _ = self._entries(rel_dir)
        if not files: return ""
        index = max(0, min(index, len(files) - 1))
        full_rel, name, _ = files[index]
        p = self.intent_prefix
        _nav_vals = lambda i: json.dumps({"type": f"{p}_lightbox", "branch": p, "lvl": self.nesting_level, "dir": rel_dir, "index": i})
        prev_btn = f"""<button class="igal-lb-nav prev" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{_nav_vals((index - 1) % len(files))}'>&#x2039;</button>""" if len(files) > 1 else ""
        next_btn = f"""<button class="igal-lb-nav next" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{_nav_vals((index + 1) % len(files))}'>&#x203A;</button>""" if len(files) > 1 else ""
        img_src = self.full_url_fn(full_rel) if self.full_url_fn else self._data_uri(full_rel)
        _act = lambda key: json.dumps({"type": f"{p}_lb_action", "branch": p, "lvl": self.nesting_level, "key": key, "element_scope": f"{rel_dir}|{index}"})
        copy_btns = "".join(f"""<button class="cm-qbtn" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{json.dumps({"type": f"{p}_transfer", "branch": p, "lvl": self.nesting_level, "path": full_rel, "dest": k})}' title="Copy this image to {UI.escape(k)} (a free name is used if one is taken)">&#x2934; {UI.escape(k)}</button>""" for k in self.transfer_targets)
        delete_btn = f"""<button class="cm-qbtn" style="color:#ff4444" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{_act("Delete")}' title="Delete this image and show the next">&#x1F5D1; Delete</button>"""
        return f"""<div class="igal-lightbox" tabindex="-1" data-im-role="{p}_lb" data-im-keys="ArrowLeft ArrowRight Delete Backspace Escape" data-im-scope="{_safe(rel_dir)}|{index}" onclick="if(event.target===this) this.innerHTML=''"><div class="igal-lb-top"><span>{UI.escape(name)} &middot; {index + 1}/{len(files)}</span><span style="cursor:pointer" onclick="document.getElementById('igal-lightbox-slot-{p}').innerHTML=''">&#x2715;</span></div><div class="igal-lb-body">{prev_btn}<img id="igal-lb-img-{p}" src="{img_src}" onwheel="event.preventDefault(); var s=(this.dataset.z||1)*1+(event.deltaY<0?.15:-.15); s=Math.max(1,Math.min(s,4)); this.dataset.z=s; this.style.transform='scale('+s+')'">{next_btn}</div><div class="igal-lb-bottom"><button class="cm-qbtn" onclick="document.getElementById('igal-lb-img-{p}').dataset.z=1;document.getElementById('igal-lb-img-{p}').style.transform='scale(1)'">Reset zoom</button>{copy_btns}{delete_btn}<span id="igal-lb-msg-{p}" style="color:#fff;font-size:.7rem"></span></div></div>"""

    async def _im_lightbox(self, request, payload, imr):
        imr.raw(f"""<div hx-swap-oob="innerHTML:#igal-lightbox-slot-{self.intent_prefix}">{self.lightbox_html(payload.get("dir", ""), int(payload.get("index", 0)))}<script>var el=document.querySelector("[data-im-role={self.intent_prefix}_lb]");if(el)el.focus();</script></div>""")
        return imr

    async def _im_browse(self, request, payload, imr):
        rel_dir, limit = payload.get("dir", ""), int(payload.get("limit", 60))
        imr.oob(self._crumbs_html(rel_dir), f"igal-crumbs-{self.intent_prefix}", swap="outerHTML")
        imr.oob(self.grid_html(rel_dir, limit), f"igal-grid-{self.intent_prefix}")
        return imr

    def grid_html(self, rel_dir: str, limit: int = 60) -> str:
        dirs, files, total = self._entries(rel_dir, limit)
        p, cells = self.intent_prefix, ""
        for full_rel, name in dirs:
            browse_vals = json.dumps({"type": f"{p}_browse", "branch": p, "lvl": self.nesting_level, "dir": full_rel})
            rename_vals = json.dumps({"type": f"{p}_rename", "branch": p, "lvl": self.nesting_level, "dir": rel_dir, "path": full_rel})
            cells += f"""<div class="igal-folder-wrap"><div class="igal-folder" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{browse_vals}'><span style="font-size:1.8rem">&#x1F4C1;</span><span style="font-size:.7rem;text-align:center;padding:0 .3rem;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:90%">{_safe(name)}</span></div><button class="igal-item-btn" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{rename_vals}' hx-prompt="Rename folder to:" title="Rename folder">&#x270E;</button></div>"""
        for i, (full_rel, name, _mtime) in enumerate(files):
            thumb_url = thumb_data_uri(self.fm, full_rel)
            if self.select_mode:
                pick_vals = json.dumps({"type": f"{p}_pick", "branch": p, "lvl": self.nesting_level, "path": full_rel})
                cells += f"""<div class="igal-card"><div class="igal-thumb-wrap" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{pick_vals}'><img src="{thumb_url}" loading="lazy" alt="{_safe(name)}"></div><div class="igal-card-footer"><span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:.6rem;color:var(--text_muted)">{_safe(name)}</span></div></div>"""
                continue
            lb_vals = json.dumps({"type": f"{p}_lightbox", "branch": p, "lvl": self.nesting_level, "dir": rel_dir, "index": i})
            meta_vals = json.dumps({"type": f"{p}_meta", "branch": p, "lvl": self.nesting_level, "path": full_rel})
            rename_vals = json.dumps({"type": f"{p}_rename", "branch": p, "lvl": self.nesting_level, "dir": rel_dir, "path": full_rel})
            dl_href = self.full_url_fn(full_rel) if self.full_url_fn else self._data_uri(full_rel)
            cells += f"""<div class="igal-card"><input type="checkbox" class="igal-checkbox" name="delete_targets" value="{_safe(full_rel)}"><div class="igal-thumb-wrap" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{lb_vals}'><img src="{thumb_url}" loading="lazy" alt="{_safe(name)}"></div><div class="igal-card-footer"><span title="{_safe(name)}" style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:.6rem;color:var(--text_muted)">{_safe(name)}</span><a class="igal-item-btn" href="{dl_href}" download="{_safe(name)}" title="Download">&#x2B07;</a><button class="igal-item-btn" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{meta_vals}' title="Info">&#x2139;</button><button class="igal-item-btn" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{rename_vals}' hx-prompt="Rename to:" title="Rename">&#x270E;</button></div></div>"""
        if total > limit:
            more_vals = json.dumps({"type": f"{p}_browse", "branch": p, "lvl": self.nesting_level, "dir": rel_dir, "limit": limit + 60})
            cells += f"""<div style="grid-column:1/-1;text-align:center;padding:.8rem"><button class="cm-qbtn" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{more_vals}'>Load more ({total - limit} remaining)</button></div>"""
        return cells or """<div style="grid-column:1/-1;color:var(--text_muted);padding:1rem;font-size:.7rem">Empty folder.</div>"""

    async def _intent_create_folder(self, request, payload, imr):
        rel_dir, name = payload.get("dir", ""), (payload.get("name") or "").strip()
        if not name: return imr
        try:
            dest = self.fm.safe_join(rel_dir, name)
            dest.mkdir(parents=True, exist_ok=True)
            self.fm._trigger_change(str(dest.relative_to(self.fm.root)).replace("\\", "/"), "created")
        except Exception as e: return imr.oob(f"""<span style="color:#ff5f5f;font-size:.7rem">&#x26A0; {_safe(str(e)[:60])}</span>""", "igal-action-msg")
        return await self._im_browse(request, {"dir": rel_dir}, imr)

    async def _intent_rename(self, request, payload, imr):
        rel_path, new_name, rel_dir = payload.get("path", ""), (payload.get("name") or "").strip(), payload.get("dir", "")
        if not rel_path or not new_name: return imr
        ext = Path(rel_path).suffix
        if not self.fm.resolve(rel_path).is_dir() and Path(new_name).suffix.lower() != ext.lower(): new_name += ext
        try: self.fm.rename(rel_path, new_name)
        except Exception as e: return imr.oob(f"""<span style="color:#ff5f5f;font-size:.7rem">&#x26A0; {_safe(str(e)[:60])}</span>""", "igal-action-msg")
        return await self._im_browse(request, {"dir": rel_dir}, imr)

    async def _intent_meta(self, request, payload, imr):
        rel = payload.get("path", "")
        if not rel: return imr
        try:
            path = self.fm.resolve(rel); img = _PILImageThumb.open(path); stat = path.stat(); w, h = img.size; info = img.info or {}
            rows = "".join(f"""<div style="font-size:.7rem;padding:.1rem 0;border-bottom:var(--border-thick) solid var(--border)"><span style="color:var(--text_muted)">{_safe(str(k))}:</span> {_safe(str(v))}</div>""" for k, v in info.items())
            html = f"""<div class="glass igal-meta-card"><div style="font-size:.8rem; font-weight:600; margin-bottom:.3rem">{_safe(path.name)}</div><div style="font-size:.8rem; color:var(--text_muted); margin-bottom:.4rem">{w}&times;{h} &middot; {stat.st_size // 1024} KB &middot; {img.mode}</div>{rows or '<div style="font-size:.8rem;color:var(--text_muted)">No embedded metadata.</div>'}<button class="cm-qbtn" style="margin-top:.4rem" onclick="document.getElementById('igal-lightbox-slot-{self.intent_prefix}').innerHTML=''">&#x2715; Close</button></div>"""
            imr.oob(html, f"igal-lightbox-slot-{self.intent_prefix}")
        except Exception as e:
            imr.oob(f"""<div class="glass" style="padding:.5rem;font-size:.7rem;color:#ff5f5f">{_safe(str(e)[:80])}</div>""", f"igal-lightbox-slot-{self.intent_prefix}")
        return imr

    async def _intent_transfer(self, request, payload, imr):
        dest_key = payload.get("dest", "")
        dest_root, rels = self.transfer_targets.get(dest_key), [payload["path"]] if payload.get("path") else _parse_targets(payload.get("delete_targets", []))
        if not dest_root or not rels: return imr.oob('<span style="color:#ffaa44;font-size:.7rem">Select items first</span>', "igal-action-msg")
        dest, done = FileManager(Path(dest_root)), []
        for rel in rels:
            name = dest.free_name(Path(rel).name)
            dest.write_bytes(name, self.fm.resolve(rel).read_bytes())
            done.append(name)
        msg = f"""<span style="color:var(--accent);font-size:.7rem">&#x2713; Copied {len(done)} to {_safe(dest_key)}{": " + _safe(done[0]) if len(done) == 1 else ""}</span>"""
        imr.oob(msg, f"igal-lb-msg-{self.intent_prefix}")
        return imr.oob(msg, "igal-action-msg")

    def _crumbs_html(self, rel_dir: str) -> str:
        parts, p = [x for x in rel_dir.split("/") if x], self.intent_prefix
        crumbs = [f"""<span class="igal-crumb" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{json.dumps({"type": f"{p}_browse", "branch": p, "lvl": self.nesting_level, "dir": ""})}'>&#x1F3E0; root</span>"""]
        acc = ""
        for part in parts:
            acc = f"{acc}/{part}".strip("/")
            crumbs.append(f"""<span style="opacity:.4">/</span><span class="igal-crumb" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{json.dumps({"type": f"{p}_browse", "branch": p, "lvl": self.nesting_level, "dir": acc})}'>{_safe(part)}</span>""")
        copy_sel = f"""<select class="module-select" style="width:auto;margin:0;font-size:.7rem" title="Copy the checked images to..." onchange="if(this.value){{htmx.ajax('POST','/im/in',{{values:{{type:'{p}_transfer', branch:'{p}', lvl:{self.nesting_level}, dest:this.value, delete_targets: JSON.stringify(igalCheckedTargets('{p}'))}}, swap:'none'}}); this.value='';}}"><option value="">Copy checked to...</option>{"".join(f'<option value="{_safe(k)}">{_safe(k)}</option>' for k in self.transfer_targets)}</select>""" if self.transfer_targets and not self.select_mode else ""
        controls = f"""<div class="igal-controls">{copy_sel}<button class="cm-qbtn" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{json.dumps({"type": f"{p}_create_folder", "branch": p, "lvl": self.nesting_level, "dir": rel_dir})}' hx-prompt="New folder name:" title="New folder">&#x1F4C1;+</button><button class="cm-qbtn" onclick="htmx.ajax('POST','/im/in',{{values:{{type:'{p}_move_modal', branch:'{p}', lvl:{self.nesting_level}, dir:'{rel_dir}', delete_targets: JSON.stringify(igalCheckedTargets('{p}'))}}, swap:'none'}})" title="Move selected">&#x21C6;</button><button class="cm-qbtn" style="color:#ff4444" hx-post="/im/in" hx-target="body" hx-swap="none" hx-include="#igal-grid-{p}" hx-vals='{json.dumps({"type": f"{p}_delete", "branch": p, "lvl": self.nesting_level, "dir": rel_dir})}' hx-confirm="Delete selected items?" title="Delete selected">&#x1F5D1;</button></div>"""
        return f"""<div class="igal-crumbs" id="igal-crumbs-{p}">{"".join(crumbs)}<span id="igal-action-msg" style="font-size:.7rem;margin-left:.4rem"></span>{controls}</div>"""

    def _move_modal_html(self, rel_dir: str, count: int) -> str:
        p = self.intent_prefix
        body = f"""<div style="font-size:.75rem;color:var(--text_muted);margin-bottom:.5rem">Move {count} item(s) to:</div>{self.fm.folder_picker_html()}<input type="text" id="igal-mv-new-{p}" placeholder="new folder inside the picked one (optional)" class="module-select" style="width:100%;font-size:.75rem;margin-top:.4rem"><button type="button" class="ui-btn" style="width:100%;margin-top:.6rem" onclick="igalMoveConfirm('{p}','{_safe(rel_dir)}',{self.nesting_level})">Move</button>"""
        return UI.modal(f"igal-move-{p}", "Move Items", body)

    async def _im_move_modal(self, request, payload, imr):
        rel_dir, targets = payload.get("dir", ""), _parse_targets(payload.get("delete_targets", []))
        if not targets: return imr.oob('<span style="color:#ffaa44;font-size:.7rem">Select items first</span>', "igal-action-msg")
        imr.raw(f"""<div hx-swap-oob="innerHTML:#igal-lightbox-slot-{self.intent_prefix}">{self._move_modal_html(rel_dir, len(targets))}</div>""")
        return imr

    async def _intent_move(self, request, payload, imr):
        targets, dest, rel_dir, kept = _parse_targets(payload.get("delete_targets", [])), (payload.get("name") or "").strip().strip("/"), payload.get("dir", ""), []
        for rel in targets:
            try: self.fm.move(rel, dest)
            except HTTPException as e: kept.append(str(e.detail))
        await self._im_browse(request, {"dir": rel_dir}, imr)
        return imr.oob(f"""<span style="color:#ffaa44;font-size:.7rem">Not moved: {_safe("; ".join(kept))}</span>""", "igal-action-msg") if kept else imr

    async def _intent_delete(self, request, payload, imr):
        targets = payload.get("delete_targets", [])
        if isinstance(targets, str): targets = [targets]
        if targets: self.fm.batch_delete(targets)
        return await self._im_browse(request, payload, imr)

    async def _im_key(self, request, payload, imr):
        if payload.get("key") in ("Delete", "Backspace") and (targets := _parse_targets(payload.get("selected", []))):
            self.fm.batch_delete(targets)
            return await self._im_browse(request, {"dir": payload.get("element_scope", "")}, imr)
        return imr

    async def _im_lb_action(self, request, payload, imr): return await self._im_lb_key(request, payload, imr)

    async def _im_lb_key(self, request, payload, imr):
        key = payload.get("key", "")
        rel_dir, _, idx = payload.get("element_scope", "").rpartition("|")
        index = int(idx or 0)
        if key == "Escape": return imr.raw(f"""<div hx-swap-oob="innerHTML:#igal-lightbox-slot-{self.intent_prefix}"></div>""")
        _, files, _ = self._entries(rel_dir)
        if not files: return imr
        if key in ("Delete", "Backspace"):
            self.fm.delete(files[index][0])
            imr.oob(self.grid_html(rel_dir), f"igal-grid-{self.intent_prefix}")
            _, files, _ = self._entries(rel_dir)
            if not files: return imr.raw(f"""<div hx-swap-oob="innerHTML:#igal-lightbox-slot-{self.intent_prefix}"></div>""")
            return await self._im_lightbox(request, {"dir": rel_dir, "index": min(index, len(files) - 1)}, imr)
        new_index = (index - 1) % len(files) if key == "ArrowLeft" else (index + 1) % len(files) if key == "ArrowRight" else index
        return await self._im_lightbox(request, {"dir": rel_dir, "index": new_index}, imr)

# --- ShadowStore (Stakes Rule Staging Layer) ---

class ShadowStore:
    """Reversible-write layer over a FileManager. Every staged change waits for explicit accept() unless auto_accept is opted in."""
    _PREV_KEEP = 30

    def __init__(self, fm, store_dir, auto_accept: bool = False, **kwargs):
        self.fm, self.dir, self.auto_accept = fm, Path(store_dir), auto_accept
        self.dir.mkdir(parents=True, exist_ok=True)

    def _key(self, rel_path): return hashlib.sha1(rel_path.encode()).hexdigest()[:20]
    def _sp(self, rel_path): return self.dir / f"{self._key(rel_path)}.json"
    def _bp(self, rel_path): return self.dir / f"{self._key(rel_path)}.bin"

    def stage(self, rel_path: str, new_content: str, author: str = "ai", tag: str = "") -> dict:
        try: base = self.fm.read(rel_path)
        except Exception: base = ""
        old = self.get(rel_path)
        prev = (old.get("prev", []) + [{k: old.get(k) for k in ("proposed", "tag", "staged")}])[-self._PREV_KEEP:] if old and old.get("status") == "pending" and old.get("kind") == "text" and old.get("author") == author else []
        entry = {"path": rel_path, "kind": "text", "base": base, "proposed": new_content, "author": author, "status": "pending", "staged": time.time(), **({"tag": tag} if tag else {}), **({"prev": prev} if prev else {})}
        self._sp(rel_path).write_text(json.dumps(entry, indent=2))
        if self.auto_accept: self.accept(rel_path); entry["status"] = "accepted"
        return entry

    def stage_binary(self, rel_path: str, data: bytes, author: str = "ai") -> dict:
        entry = {"path": rel_path, "kind": "binary", "author": author, "status": "pending", "staged": time.time(), "size": len(data)}
        self._bp(rel_path).write_bytes(data)
        self._sp(rel_path).write_text(json.dumps(entry, indent=2))
        if self.auto_accept: self.accept(rel_path); entry["status"] = "accepted"
        return entry

    def pending(self) -> list:
        out = []
        for f in self.dir.glob("*.json"):
            try:
                e = json.loads(f.read_text())
                if e.get("status") == "pending": out.append(e)
            except Exception: continue
        return sorted(out, key=lambda e: e.get("staged", 0), reverse=True)

    def get(self, rel_path: str): p = self._sp(rel_path); return json.loads(p.read_text()) if p.exists() else None

    def diff(self, rel_path: str) -> str:
        e = self.get(rel_path)
        if not e or e.get("kind") == "binary": return ""
        try: current = self.fm.read(rel_path)
        except Exception: current = ""
        return "\n".join(difflib.unified_diff(current.splitlines(), e["proposed"].splitlines(), fromfile=f"current/{rel_path}", tofile=f"proposed/{rel_path}", lineterm=""))

    def _backup(self, rel_path: str, read_bytes: bool):
        try:
            p = self.fm.resolve(rel_path)
            if not p.exists(): return
            backup_dir = self.dir / "_history" / self._key(rel_path)
            backup_dir.mkdir(parents=True, exist_ok=True)
            ts = int(time.time())
            (backup_dir / f"{ts}{p.suffix}").write_bytes(p.read_bytes()) if read_bytes else (backup_dir / f"{ts}.txt").write_text(p.read_text())
        except Exception: pass

    def _crlf(self, rel_path: str) -> bool: p = self.fm.resolve(rel_path); return p.is_file() and b"\r\n" in p.read_bytes()[:65536]
    def _apply_text(self, entry: dict):
        self._backup(entry["path"], read_bytes=False)
        self.fm.write(entry["path"], entry["proposed"].replace("\r\n", "\n").replace("\n", "\r\n") if self._crlf(entry["path"]) else entry["proposed"])

    def _apply_binary(self, rel_path: str):
        self._backup(rel_path, read_bytes=True)
        self.fm.write_bytes(rel_path, self._bp(rel_path).read_bytes())

    def stale(self, rel_path: str) -> bool:
        e = self.get(rel_path)
        if not e or e.get("kind") == "binary" or "base" not in e: return False
        try: current = self.fm.read(rel_path)
        except Exception: current = ""
        return current.replace("\r\n", "\n") != e["base"].replace("\r\n", "\n")

    def accept(self, rel_path: str, force: bool = False) -> bool:
        e = self.get(rel_path)
        if not e or e["status"] != "pending" or (not force and self.stale(rel_path)): return False
        self._apply_binary(rel_path) if e.get("kind") == "binary" else self._apply_text(e)
        self._sp(rel_path).unlink(missing_ok=True)
        self._bp(rel_path).unlink(missing_ok=True)
        return True

    def undo_tag(self, rel_path: str, tag: str) -> str:
        e = self.get(rel_path)
        if not e or e.get("status") != "pending" or e.get("tag") != tag:
            return "later" if e and e.get("status") == "pending" and any(v.get("tag") == tag for v in e.get("prev", [])) else ""
        prev = list(e.get("prev", []))
        while prev and prev[-1].get("tag") == tag: prev.pop()
        if not prev: self.reject(rel_path); return "rejected"
        top = prev.pop()
        self._sp(rel_path).write_text(json.dumps({**e, "proposed": top["proposed"], "tag": top.get("tag", ""), "staged": top.get("staged", e["staged"]), "prev": prev}, indent=2))
        return "undone"

    def reject(self, rel_path: str) -> bool:
        found = self._sp(rel_path).exists()
        self._sp(rel_path).unlink(missing_ok=True)
        self._bp(rel_path).unlink(missing_ok=True)
        return found

    def history(self, rel_path: str) -> list:
        d = self.dir / "_history" / self._key(rel_path)
        return sorted((f.name for f in d.glob("*")), reverse=True) if d.exists() else []

    def rollback(self, rel_path: str, filename: str) -> bool:
        f = self.dir / "_history" / self._key(rel_path) / filename
        if not f.exists(): return False
        if f.suffix == ".txt": self._apply_text({"path": rel_path, "proposed": f.read_text()})
        else: self._bp(rel_path).write_bytes(f.read_bytes()); self._apply_binary(rel_path); self._bp(rel_path).unlink(missing_ok=True)
        return True

def shadow_review_html(shadow, intent_type: str, extra_vals: dict = None, list_id: str = "shadow-list") -> str:
    pend = shadow.pending()
    if not pend: return '<div style="color:var(--text_muted);font-size:.8rem;padding:.5rem">No pending changes.</div>'
    rows = ""
    for e in pend:
        rp = e["path"]; did = f"shadow-diff-{abs(hash(rp)) % 99999}"; stale = shadow.stale(rp)
        _vals = lambda action, rp=rp, did=did: json.dumps({"type": intent_type, "action": action, "path": rp, "diff_target": did, **({"force": "1"} if stale and action == "accept" else {}), **(extra_vals or {})})
        diff_btn = "" if e.get("kind") == "binary" else f"""<button class="cm-qbtn" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{_vals("diff")}'>Diff</button>"""
        size_note = f"""<span style="font-size:.6rem;color:var(--text_muted)">{e.get("size", 0) // 1024} KB</span>""" if e.get("kind") == "binary" else ""
        stale_note = '<span style="font-size:.65rem;color:#ffaa44" title="Accepting replaces the file as it is now with a version built on the older one - check the diff">file changed since proposed</span>' if stale else ""
        confirm_attr = ' hx-confirm="This file changed after the change was proposed. Accepting replaces the newer file with this version. Accept anyway?"' if stale else ""
        rows += f"""<div class="glass" style="padding:.5rem .7rem;margin-bottom:.3rem"><div style="display:flex;align-items:center;gap:.4rem"><span style="flex:1;font-family:var(--font-mono);font-size:.78rem">{rp}</span><span style="font-size:.65rem;color:var(--text_muted)">{e.get("author", "")}</span>{diff_btn}{size_note}{stale_note}<button class="cm-qbtn" style="color:var(--accent)" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{_vals("accept")}'{confirm_attr}>{"Accept anyway" if stale else "Accept"}</button><button class="cm-qbtn" style="color:#ff5f5f" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{_vals("reject")}'>Reject</button></div><div id="{did}" style="font-size:.68rem;font-family:var(--font-mono);white-space:pre-wrap;margin-top:.3rem"></div></div>"""
    return rows
