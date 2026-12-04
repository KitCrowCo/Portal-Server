"""ui/settings.py - Agnostic settings forms (SettingField, SettingsGroup, SettingsPanel), DataBundle backup/export, and PromptBlockLibrary."""
import json, html, uuid, base64
from pathlib import Path
from datetime import datetime
from ..style import UI
from .text import write_json_atomic

# --- Settings Manager ---

def as_name_list(v) -> list:
    """A list of names from form or stored values (list, single string, comma-separated, or empty)."""
    return [str(x).strip() for x in (v if isinstance(v, (list, tuple, set)) else str(v or "").split(",")) if str(x).strip()]

class SettingField:
    """Typed setting descriptor for SettingsGroup (text, number, checkbox, select, checklist, combo, lines, json, file_picker, items, textarea, password)."""
    def __init__(self, name, label, type="text", default=None, options=None, hint="", hx_intent=None, hx_target=None, step=None, min=None, max=None, advanced=False, hx_get=None, invert=False, section="", thumb_url=None):
        self.name, self.label, self.type, self.invert = name, label, type, invert
        self.default = default if default is not None else ({} if type == "json" else [] if type in ("checklist", "lines") else "")
        self.hx_intent, self.options, self.hint, self.hx_get, self.hx_target = hx_intent, options if options is not None else [], hint, hx_get, hx_target
        self.step = step if step is not None else ("any" if (isinstance(default, float) or default is None) else 1)
        self.min, self.max, self.advanced, self.section, self.thumb_url = min, max, advanced, section, thumb_url

    def get_options(self, values=None):
        if callable(self.options):
            try: return self.options(values)
            except TypeError: return self.options()
        return self.options

    def checklist_value(self, form: dict, name_prefix: str = "") -> list:
        fname, ticked = f"{name_prefix}{self.name}", as_name_list(form.get(f"{name_prefix}{self.name}"))
        return [*as_name_list(form.get(f"{fname}__keep")), *(v for v in as_name_list(form.get(f"{fname}__shown")) if v not in ticked)] if self.invert else ticked

class SettingsError(ValueError):
    """A form value that cannot be stored as its field's type."""

class SettingsGroup:
    def __init__(self, name, label, fields, json_path):
        self.name, self.label, self.fields, self.json_path = name, label, fields, Path(json_path)

    def load(self) -> dict:
        if not self.json_path.exists(): return {f.name: f.default for f in self.fields}
        try:
            with open(self.json_path, "r", encoding="utf-8") as fp:
                data = json.load(fp)
                return {f.name: data.get(f.name, f.default) for f in self.fields}
        except Exception:
            return {f.name: f.default for f in self.fields}

    def save(self, form_data: dict):
        self.json_path.parent.mkdir(parents=True, exist_ok=True)
        write_json_atomic(self.json_path, self.parse(form_data), indent=2)

    def parse(self, form_data: dict, name_prefix: str = "") -> dict:
        data = {}
        for f in self.fields:
            raw = form_data.get(f"{name_prefix}{f.name}")
            if f.type == "checklist": data[f.name] = f.checklist_value(form_data, name_prefix)
            elif f.type == "checkbox": data[f.name] = bool(raw)
            elif f.type == "number":
                try:
                    v = float(raw) if raw not in (None, "") else f.default
                    data[f.name] = int(v) if f.step == 1 and v is not None else v
                except Exception: data[f.name] = f.default
            elif f.type == "lines":
                data[f.name] = raw if isinstance(raw, list) else [x.strip() for x in str(raw).splitlines() if x.strip()] if raw is not None else f.default
            elif f.type in ("json", "items"):
                if isinstance(raw, (dict, list)): data[f.name] = raw
                elif raw and raw.strip():
                    try: data[f.name] = json.loads(raw)
                    except ValueError as e: raise SettingsError(f"""{f.label}: not valid JSON ({e})""") from e
                else: data[f.name] = f.default
            else:
                data[f.name] = raw if raw is not None else f.default
        return data

    def _render_field(self, f, values: dict, fm=None, name_prefix: str = "") -> str:
        val = values.get(f.name, f.default)
        hint = f"""<div style="font-size:.6rem;color:var(--text_muted)">{html.escape(f.hint)}</div>""" if f.hint else ""
        tgt = 'hx-swap="none"' if f.hx_target == "none" else f"""hx-target="{f.hx_target}" """
        hx_attr = f""" hx-post="/im/in" hx-vals='{{"type":"{f.hx_intent}"}}' {tgt} hx-trigger="change" hx-include='closest form'""" if (f.hx_intent and f.hx_target) else ""
        fname = f"{name_prefix}{f.name}"
        if f.type == "checklist": return self._render_checklist(f, val, values, fname, hint, hx_attr)
        if f.type == "combo": return f"""<label style="display:block;margin-bottom:1rem">{html.escape(f.label)}{hint}<input type="text" name="{fname}" value="{html.escape(str(val))}" list="{fname}_list" class="module-select" style="width:100%" autocomplete="off"{hx_attr}></label>{self._combo_list(f, values, fname)}"""
        if f.type == "select":
            opts = "".join(f"""<option value="{html.escape(str(v))}" {"selected" if str(val) == str(v) else ""}>{html.escape(str(l))}</option>""" for v, l in ((o if isinstance(o, (tuple, list)) else (o, o)) for o in f.get_options(values)))
            select_html = f"""<select name="{fname}"{hx_attr} class="module-select" style="width:100%">{opts}</select>"""
            return f"""<label style="display:block;margin-bottom:1rem" id="{name_prefix}{f.name}_wrap">{html.escape(f.label)}{hint}{select_html}</label>""" if f.name == "model" else f"""<label style="display:block;margin-bottom:1rem">{html.escape(f.label)}{hint}{select_html}</label>"""
        if f.type == "number":
            attrs = f""" step="{f.step}" """ + (f""" min="{f.min}" """ if getattr(f, "min", None) is not None else "") + (f""" max="{f.max}" """ if getattr(f, "max", None) is not None else "")
            return f"""<label style="display:block;margin-bottom:1rem">{html.escape(f.label)}{hint}<input type="number" name="{fname}" value="{val if val is not None else ""}"{attrs} class="module-select" style="width:100%"{hx_attr}></label>"""
        if f.type == "checkbox":
            return f"""<label style="display:block;margin-bottom:1rem"><input type="checkbox" name="{fname}" value="1" {"checked" if val else ""}{hx_attr}> {html.escape(f.label)}{hint}</label>"""
        if f.type == "lines":
            items = val if isinstance(val, list) else [x for x in str(val or "").splitlines() if x.strip()]
            return f"""<label style="display:block;margin-bottom:1rem">{html.escape(f.label)} <span style="font-size:.6rem;color:var(--text_muted)">(one per line)</span>{hint}<textarea name="{fname}"{hx_attr} class="cm-input" style="width:100%" rows="{max(3, len(items) + 1)}">{html.escape(chr(10).join(map(str, items)))}</textarea></label>"""
        if f.type == "json":
            val_str = json.dumps(val, indent=2) if isinstance(val, (dict, list)) else str(val)
            return f"""<label style="display:block;margin-bottom:1rem">{html.escape(f.label)}{hint}<textarea name="{fname}"{hx_attr} class="cm-input" style="width:100%;font-family:monospace" rows="4">{html.escape(val_str)}</textarea></label>"""
        if f.type == "file_picker":
            input_id = f"fp-{fname}-{id(self)}"
            picker_html = fm.folder_picker_html(selected=str(val), wire_to_input_id=input_id) if fm else '<i style="color:var(--text_muted)">No file manager context</i>'
            return f"""<div style="margin-bottom:1rem"><label>{html.escape(f.label)}{hint}</label><input type="text" id="{input_id}" name="{fname}" value="{html.escape(str(val))}" class="module-select" style="width:100%;font-family:monospace"><div style="max-height:8rem;overflow-y:auto;border:var(--border-thick) solid var(--border);border-radius:var(--radius);padding:.2rem;margin-top:.2rem">{picker_html}</div></div>"""
        if f.type == "items":
            input_id = f"ip-{fname}-{id(self)}"
            picked = val if isinstance(val, list) else json.loads(val) if val else []
            tree = fm.items_picker_html(picked, input_id, thumb_url=getattr(f, "thumb_url", None)) if fm else '<i style="color:var(--text_muted)">No file manager context</i>'
            return f"""<div style="margin-bottom:1rem"><label>{html.escape(f.label)}{hint}</label><input type="hidden" id="{input_id}" name="{fname}" value="{html.escape(json.dumps(picked))}">{tree}</div>"""
        if f.type == "textarea":
            return f"""<label style="display:block;margin-bottom:1rem">{html.escape(f.label)}{hint}<textarea name="{fname}"{hx_attr} class="cm-input" style="width:100%" rows="4">{html.escape(str(val))}</textarea></label>"""
        auto = ' autocomplete="new-password"' if f.type == "password" else ""
        return f"""<label style="display:block;margin-bottom:1rem">{html.escape(f.label)}{hint}<input type="{f.type}" name="{fname}" value="{html.escape(str(val))}" class="module-select" style="width:100%"{auto}{hx_attr}></label>"""

    def _combo_list(self, f, values: dict, fname: str, oob: str = "") -> str:
        items = "".join(f"""<option value="{html.escape(str(v))}" label="{html.escape(str(l))}"></option>""" for v, l, *_ in ((o if isinstance(o, (tuple, list)) else (o, o)) for o in f.get_options(values)))
        return f"""<datalist id="{fname}_list"{oob}>{items}</datalist>"""

    def _render_checklist(self, f, val, values: dict, fname: str, hint: str, hx_attr: str) -> str:
        chosen, opts, groups = set(as_name_list(val)), [(*o, "", "")[:4] if isinstance(o, (tuple, list)) else (o, o, "", "") for o in f.get_options(values)], {}
        for o in opts: groups.setdefault(o[3], []).append(o)
        note = lambda h: f""" <span style="font-size:.65rem;color:var(--text_muted)">{html.escape(str(h))}</span>""" if h else ""
        box = lambda v, l, h, _: f"""<label style="display:block;margin:0 0 .15rem"><input type="checkbox" name="{fname}" value="{html.escape(str(v))}" {"checked" if (str(v) in chosen) != f.invert else ""}{hx_attr}> {html.escape(str(l))}{note(h)}</label>"""
        body = "".join((f"""<div class="status-label" style="margin-top:.3rem">{html.escape(str(g))}</div>""" if g else "") + "".join(box(*o) for o in items) for g, items in groups.items())
        hidden = "".join(f"""<input type="hidden" name="{fname}__shown" value="{html.escape(str(o[0]))}">""" for o in opts) + "".join(f"""<input type="hidden" name="{fname}__keep" value="{html.escape(v)}">""" for v in chosen - {str(o[0]) for o in opts}) if f.invert else ""
        return f"""<details class="sec" id="{fname}_wrap" style="margin-bottom:1rem"{" open" if not f.invert else ""}><summary>{html.escape(f.label)} ({len(opts)})</summary>{hint}{body or '<div class="status-label">(nothing available with these settings)</div>'}{hidden}</details>"""

    def field_oob(self, name: str, values: dict, name_prefix: str = "") -> str:
        f, fname = next(x for x in self.fields if x.name == name), f"{name_prefix}{name}"
        if f.type == "combo": return self._combo_list(f, values, fname, ' hx-swap-oob="true"')
        return self._render_field(f, values, None, name_prefix).replace("<details ", '<details hx-swap-oob="true" ', 1)

    def _section(self, title: str, fields: list, values: dict, fm, name_prefix: str) -> str:
        held = sum(1 for f in fields if values.get(f.name) not in (None, "", [], {}))
        return f"""<details class="settings-section" style="margin:.3rem 0 .5rem"><summary style="cursor:pointer;font-size:.8rem;user-select:none">&#x25B8; {title} ({held} of {len(fields)} set)</summary><div style="margin-top:.4rem;padding-left:.6rem;border-left:var(--border-thick) solid var(--border)">{"".join(self._render_field(f, values, fm, name_prefix) for f in fields)}</div></details>"""

    def render(self, values: dict, fm=None, name_prefix: str = "") -> str:
        primary = [f for f in self.fields if not getattr(f, "advanced", False)]
        advanced = [f for f in self.fields if getattr(f, "advanced", False)]
        out = "".join(self._section(f.section, [g for g in primary if getattr(g, "section", "") == f.section], values, fm, name_prefix) if getattr(f, "section", "") else self._render_field(f, values, fm, name_prefix) for f in primary if not getattr(f, "section", "") or f is next(g for g in primary if getattr(g, "section", "") == f.section))
        if advanced:
            out += f"""<details style="margin-top:.3rem;margin-bottom:.5rem"><summary style="cursor:pointer;font-size:.72rem;color:var(--text_muted);list-style:none;user-select:none">&#x25B8; Advanced ({len(advanced)})</summary><div style="margin-top:.5rem;padding-left:.6rem;border-left:var(--border-thick) solid var(--border)">{"".join(self._render_field(f, values, fm, name_prefix) for f in advanced)}</div></details>"""
        return out

class SettingsPanel:
    def __init__(self, title, groups):
        self.title, self.groups = title, groups
    def get(self, key, default=None):
        for g in self.groups:
            data = g.load()
            if key in data: return data[key]
        return default
    def get_all(self): return {g.name: g.load() for g in self.groups}
    def get_group(self, name): return next((g for g in self.groups if g.name == name), None)
    def page_shell(self, body_html: str, close_url: str = "", target_id: str = "", title: str = None) -> str:
        close_btn = f"""<button type="button" class="close-btn" style="position:absolute;top:2rem; right:2rem" hx-get="{close_url}" hx-target="#{target_id}" hx-swap="innerHTML">&#x2715;</button>""" if (close_url and target_id) else ""
        return f"""<div style="padding:1rem; max-width:40rem; position:relative; height:100%; overflow-y:auto; box-sizing:border-box">{close_btn}<h2 style="margin:0 0 1rem; font-size:1rem">{UI.escape(title or self.title)}</h2>{body_html}</div>"""

# --- Data Bundles ---

DATA_BUNDLE_CSS = """
.bundle-row{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem;margin:.25rem 0;}
"""

DATA_BUNDLE_JS = r"""
function bundleFileToField(input){ var f = input.files && input.files[0], field = input.form.querySelector('[name=bundle]'); if (!f) return; var r = new FileReader(); r.onload = function(){ field.value = r.result; }; r.readAsText(f); }
"""

class DataBundle:
    """Export/import bundle UI and intent handlers with automatic pre-import backup."""
    def __init__(self, name: str, IM, parts: dict, backup_dir, nesting_level: int = 2, on_import=None):
        self.name, self.IM, self.parts, self.backup_dir, self.lvl, self.on_import = name, IM, parts, Path(backup_dir), nesting_level, on_import
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        IM.scripts.update({f"{name}_bundle_export": [self._im_export], f"{name}_bundle_import": [self._im_import]})

    def _vals(self, action: str, ctx: dict) -> str: return json.dumps({"type": f"{self.name}_bundle_{action}", "lvl": self.lvl, "ctx": json.dumps(ctx)})
    def _chosen(self, payload) -> list: v = payload.get("parts", []); return [p for p in (v if isinstance(v, list) else [v]) if p in self.parts]
    def _bundle(self, username: str, ctx: dict, parts: list) -> dict: return {"kind": f"portal-bundle:{self.name}", "version": 1, "created": datetime.utcnow().isoformat(), "from": username, "parts": {p: self.parts[p][1](username, ctx) for p in parts}}

    def panel_html(self, ctx: dict) -> str:
        checks = "".join(f"""<label class="status-label"><input type="checkbox" name="parts" value="{k}" checked> {v[0]}</label>""" for k, v in self.parts.items())
        return f"""<form class="bundle-row" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{self._vals("export", ctx)}' hx-include="this">{checks}<button type="submit" class="ui-btn">Export</button><span id="{self.name}-bundle-link"></span></form>
                   <form class="bundle-row" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{self._vals("import", ctx)}' hx-include="this" hx-confirm="Import this bundle? A backup of the chosen parts is saved first.">{checks}<select name="mode"><option value="merge">Merge into current</option><option value="replace">Replace current</option></select><input type="file" accept=".json" onchange="bundleFileToField(this)"><input type="hidden" name="bundle"><button type="submit" class="ui-btn">Import</button></form>
                   <div id="{self.name}-bundle-status" class="status-label">Import first saves a backup bundle of the chosen parts, so it can be undone by importing that file.</div>"""

    async def _im_export(self, request, payload, imr):
        username, ctx = request.state.user.username, json.loads(payload.get("ctx") or "{}")
        data = base64.b64encode(json.dumps(self._bundle(username, ctx, self._chosen(payload)), indent=1).encode()).decode()
        name = f"""{self.name}-{Path(username).name}-{datetime.utcnow().strftime("%Y%m%d-%H%M")}.json"""
        return imr.oob(f"""<a class="ui-btn" href="data:application/json;base64,{data}" download="{name}">Download {name}</a>""", f"{self.name}-bundle-link")

    async def _im_import(self, request, payload, imr):
        username, ctx = request.state.user.username, json.loads(payload.get("ctx") or "{}")
        b = json.loads(payload.get("bundle") or "{}")
        if b.get("kind") != f"portal-bundle:{self.name}": return imr.oob('<span class="err-box">Not imported - pick a bundle file exported from this module.</span>', f"{self.name}-bundle-status")
        parts = [p for p in self._chosen(payload) if p in b.get("parts", {})]
        backup = self.backup_dir / Path(username).name / f"""{datetime.utcnow().strftime("%Y%m%d-%H%M%S")}.json"""
        backup.parent.mkdir(parents=True, exist_ok=True); write_json_atomic(backup, self._bundle(username, ctx, parts), indent=1)
        notes = [self.parts[p][2](username, ctx, b["parts"][p], payload.get("mode") == "replace") for p in parts]
        if self.on_import: await self.on_import(request, ctx, imr)
        return imr.oob(f"""<span class="status-label">&#x2713; Imported {html.escape("; ".join(notes) or "nothing (the bundle has none of the chosen parts)")} - backup: {backup.name}</span>""", f"{self.name}-bundle-status")

# --- Prompt Block Library ---

class PromptBlockLibrary:
    """Reusable text-block library stored in flat JSON."""
    def __init__(self, json_path):
        self.path = Path(json_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
    def list(self, tag: str = None) -> list:
        blocks = json.loads(self.path.read_text()) if self.path.exists() else []
        return [b for b in blocks if not tag or tag in b.get("tags", [])]
    def get(self, block_id: str): return next((b for b in self.list() if b["id"] == block_id), None)
    def save(self, name: str, text: str, tags: list = None, block_id: str = None) -> dict:
        blocks = self.list()
        if block_id and (b := next((b for b in blocks if b["id"] == block_id), None)): b.update(name=name, text=text, tags=tags or [])
        else:
            block_id = block_id or f"blk_{uuid.uuid4().hex[:8]}"
            blocks.append({"id": block_id, "name": name, "text": text, "tags": tags or []})
        self.path.write_text(json.dumps(blocks, indent=2))
        return self.get(block_id)
    def delete(self, block_id: str): self.path.write_text(json.dumps([b for b in self.list() if b["id"] != block_id], indent=2))

def prompt_block_picker_html(library: "PromptBlockLibrary", textarea_id: str, save_url: str) -> str:
    blocks = library.list()
    opts = "".join(f"""<option value="{b["id"]}" data-text="{UI.escape(b["text"])}">{UI.escape(b["name"])}</option>""" for b in blocks) or '<option value="">(no blocks saved)</option>'
    return f"""<div class="pb-picker" data-save-url="{save_url}" style="display:flex;gap:.3rem;align-items:center;margin:.2rem 0"><select class="pb-select module-select" style="font-size:.68rem;flex:1" data-target="{textarea_id}">{opts}</select><button type="button" class="cm-qbtn" onclick="pbInsert(this)">&#x2193; Insert</button><button type="button" class="cm-qbtn" onclick="pbSaveAs(this)">&#x1F4BE; Save as block</button></div>"""

PROMPT_BLOCK_JS = """
function pbInsert(btn){
    var wrap = btn.closest('.pb-picker'); var sel = wrap.querySelector('.pb-select');
    var opt = sel.selectedOptions[0]; var ta = document.getElementById(sel.dataset.target);
    if(!ta || !opt || !opt.dataset.text) return;
    ta.value = (ta.value ? ta.value + '\\n\\n' : '') + opt.dataset.text;
    ta.dispatchEvent(new Event('input',{bubbles:true}));
}
async function pbSaveAs(btn){
    var wrap = btn.closest('.pb-picker'); var sel = wrap.querySelector('.pb-select');
    var ta = document.getElementById(sel.dataset.target);
    var name = prompt('Save current text as block named:'); if(!name) return;
    var fd = new FormData(); fd.append('name', name); fd.append('text', ta.value); fd.append('target', ta.id);
    var r = await fetch(wrap.dataset.saveUrl, {method:'POST', body:fd});
    wrap.outerHTML = await r.text();
}
"""
