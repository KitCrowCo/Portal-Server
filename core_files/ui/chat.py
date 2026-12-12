"""ui/chat.py - Toolbar toggle intent, TabManager (persistent tabbed navigation), and ChatManager (stream-aware + voice-ready chat UI)."""
import json, uuid, copy
from ..style import UI
from ..state import get_state, set_state
from ..interface_manager import push_update
from .markdown import md_plus_transpiler, MD_CODE_MIRROR_INIT_JS

# --- Toolbar Toggle ---

async def _intent_toggle_toolbar(request, payload, imr):
    bar_id = payload.get("id", "")
    if not bar_id: return imr
    toolbar_states = await get_state(request, scope="session", namespace="_toolbars") or {}
    new_open = not toolbar_states.get(bar_id, False)
    toolbar_states[bar_id] = new_open
    await set_state(request, toolbar_states, scope="session", namespace="_toolbars")
    imr.trigger("toolbarToggle", {"id": bar_id, "side": payload.get("side", "left"), "size": payload.get("size", "18rem"), "mode": payload.get("mode", "shrink"), "open": new_open, "level": int(payload.get("level", 1)), "arrowOpen": payload.get("arrow_open", ""), "arrowClosed": payload.get("arrow_closed", "")})
    return imr

# --- Tab Manager ---

async def tab_bar_from_state(state: dict, tab_bar_id: str, intent_prefix: str = "", nesting_level = 1, allow_new: bool = True, closable: bool = True, show_back: bool = False) -> str:
    ordered = sorted(state.get("tabs", {}).values(), key=lambda t: t.get("order", 0))
    tabs_html = "".join(UI.tab(t.get("label", "tab"), t.get("id", t.get("order", 0)), active=(t.get("id", t.get("order", 0)) == state.get("active")), icon=t.get("icon", ""), tooltip=t.get("path", ""), back_attrs=({"post": "/im/in", "swap": "none", "target": "body", "vals": json.dumps({"type": f"{intent_prefix}_back", "lvl": nesting_level, "branch": intent_prefix, "id": t.get("id", t.get("order", 0))})} if t.get("history") else None), data_reorder_type=f"{intent_prefix}_reorder", data_branch=intent_prefix, data_lvl=nesting_level, on_close=({"post": "/im/in", "swap": "none", "target": "body", "vals": json.dumps({"type": f"{intent_prefix}_close_tab", "lvl": nesting_level, "branch": intent_prefix, "id": t.get("id", t.get("order", 0))})} if closable else None), htmx={"post": "/im/in", "swap": "none", "target": "body", "vals": json.dumps({"type": f"{intent_prefix}_focus_tab", "lvl": nesting_level, "branch": intent_prefix, "id": t.get("id", t.get("order", 0))})}) for t in ordered)
    add_btn = {"post": "/im/in", "target": "body", "vals": json.dumps({"type": f"{intent_prefix}_open_tab", "lvl": nesting_level, "branch": intent_prefix}), "swap": "none"} if allow_new else None
    active_tab = state.get("tabs", {}).get(state.get("active"), {})
    back_btn = {"post": "/im/in", "target": "body", "vals": json.dumps({"type": f"{intent_prefix}_back", "lvl": nesting_level, "branch": intent_prefix}), "swap": "none"} if (show_back and active_tab.get("history")) else None
    return UI.tab_bar(content=tabs_html, id=tab_bar_id, add_btn=add_btn, back_btn=back_btn, nesting_level=nesting_level)

class TabManager:
    _ROUTING_KEYS = {"type", "lvl", "branch", "intent", "module_intent", "cid", "t"}

    def __init__(self, namespace, tab_bar_id, content_id, render_content_fn, intent_prefix="", scope="user", empty=None, IM=None, tab_bar_fn=None, nesting_level=1, allow_new=True, closable=True, dedupe_path=False, show_back=False):
        self.show_back, self.namespace, self.tab_bar_id, self.content_id = show_back, namespace, tab_bar_id, content_id
        self.render_content_fn, self.tab_bar_fn = render_content_fn, tab_bar_fn or tab_bar_from_state
        self.intent_prefix, self.scope, self.IM, self.nesting_level = intent_prefix, scope, IM, nesting_level
        self.allow_new, self.closable, self.dedupe_path = allow_new, closable, dedupe_path
        self.empty = copy.deepcopy(empty) if isinstance(empty, dict) else {"tabs": {}}
        if not isinstance(self.empty.get("tabs"), dict): self.empty["tabs"] = {}
        if self.IM:
            p = self.intent_prefix
            for k, fn in (("open_tab", self._open), ("focus_tab", self._focus), ("close_tab", self._close), ("reorder", self._reorder), ("back", self._back)):
                self.IM.scripts[f"{p}_{k}"] = [fn]

    async def safe_render_content(self, request, state: dict) -> tuple[dict, str]:
        try: return await self.render_content_fn(request, state)
        except Exception as e:
            active_id = state.get("active")
            current_tab = state.get("tabs", {}).get(active_id, {}) if active_id else {}
            failed_target = UI.escape(str(current_tab.get("path") or current_tab.get("id") or "Unknown View"))
            error_html = f"""<div class="glass" style="display:flex;flex-direction:column;align-items:center;justify-content:center;padding:2rem;margin:1rem;text-align:center;gap:.8rem;"><div style="font-size:2.4rem;">&#x26A0;</div><h2 style="margin:0;font-size:1.1rem;">Panel Execution Failed</h2><div class="status-label">The requested module or view raised an exception.</div><div class="err-box" style="text-align:left;max-width:42rem;width:100%;overflow-x:auto;"><div class="mono tiny" style="margin-bottom:.3rem;">Target: {failed_target}</div><pre class="mono pre-wrap" style="margin:0;font-size:.78rem;">{UI.escape(str(e))}</pre></div><button class="ui-btn" hx-post="/im/in" hx-swap="none" hx-target="body" hx-vals='{{"type": "{self.intent_prefix}_open_tab", "path": "/launcher"}}'>Return to Launcher</button></div>"""
            return state, error_html

    def next_active(self, state, order=None):
        if not isinstance(state, dict): state = copy.deepcopy(self.empty)
        tabs = state.setdefault("tabs", {})
        if not isinstance(tabs, dict): tabs = state["tabs"] = {}
        if not tabs:
            if self.empty["tabs"]: state["tabs"] = copy.deepcopy(self.empty["tabs"])
            else:
                fid = f"tab-{uuid.uuid4().hex[:6]}"
                state["tabs"][fid] = {"id": fid, "order": 0, "label": "Home", "path": "/launcher"}
        active = state.get("active")
        if not active or active not in state["tabs"]:
            ordered_tabs = sorted(state["tabs"].values(), key=lambda t: t.get("order", 0) if isinstance(t, dict) else 0)
            active = ordered_tabs[-1].get("id", "") if (ordered_tabs and isinstance(ordered_tabs[-1], dict)) else list(state["tabs"].keys())[0]
        state["active"] = active
        return state

    async def _load(self, request) -> dict:
        state = await get_state(request, scope=self.scope, namespace=self.namespace) or {}
        if not isinstance(state, dict): state = copy.deepcopy(self.empty)
        if not isinstance(state.get("tabs"), dict): state["tabs"] = copy.deepcopy(self.empty.get("tabs", {}))
        state["tabs"] = {k: v for k, v in state["tabs"].items() if isinstance(v, dict)}
        for k, v in state["tabs"].items(): v["id"] = k
        return state

    async def _save(self, request, state): return await set_state(request, state, scope=self.scope, namespace=self.namespace)

    async def render_active(self, request) -> str:
        _, html = await self.safe_render_content(request, self.next_active(await self._load(request)))
        return html

    def _bar_oob(self, bar_html: str) -> str:
        return bar_html.replace(f'id="{self.tab_bar_id}"', f'id="{self.tab_bar_id}" hx-swap-oob="true"', 1) if f'id="{self.tab_bar_id}"' in bar_html else f'<div id="{self.tab_bar_id}" hx-swap-oob="outerHTML">{bar_html}</div>'

    async def _push(self, request, state=None, imr=None):
        state = self.next_active(state or await self._load(request))
        state, content_html = await self.safe_render_content(request, state)
        bar_html = await self.tab_bar_fn(state, self.tab_bar_id, self.intent_prefix, self.nesting_level, allow_new=self.allow_new, closable=self.closable, show_back=self.show_back)
        await self._save(request, state)
        imr.raw(self._bar_oob(bar_html))
        imr.oob(content_html, self.content_id)
        return imr

    async def _open(self, request, payload, imr):
        state = await self._load(request)
        tab_id = payload.get("id") or f"tab-{uuid.uuid4().hex[:6]}"
        order = max((t.get("order", 0) for t in state["tabs"].values() if isinstance(t, dict)), default=-1) + 1
        base_tab = {"id": tab_id, "order": order, "label": payload.get("label", "Tab"), "icon": payload.get("icon", ""), "dirty": False}
        if "path" in payload or "path" in self.empty.get("tabs", {}).get(tab_id, {}):
            p = payload.get("path")
            if not p or str(p).strip() in ("/", ""):
                empty_tab = self.empty["tabs"].get(tab_id, {})
                p = empty_tab.get("path", "/launcher") if isinstance(empty_tab, dict) else "/launcher"
            base_tab["path"] = p
        if self.dedupe_path and base_tab.get("path") and tab_id not in state["tabs"]:
            if existing := next((k for k, v in state["tabs"].items() if v.get("path") == base_tab["path"]), None): tab_id = base_tab["id"] = existing
        if tab_id not in state["tabs"]: state["tabs"][tab_id] = base_tab
        else:
            old_path = state["tabs"][tab_id].get("path")
            if old_path and base_tab.get("path") and old_path != base_tab["path"]: self.push_history(state["tabs"][tab_id], old_path)
            state["tabs"][tab_id].update(base_tab)
        for k, v in payload.items():
            if k not in ("id", "label", "icon", "order") and k not in self._ROUTING_KEYS: state["tabs"][tab_id][k] = v
        state["active"] = tab_id
        return await self._push(request, state, imr)

    async def _focus(self, request, payload, imr):
        state, tab_id = await self._load(request), payload.get("id", "")
        if tab_id in state["tabs"]:
            state["active"] = tab_id
            return await self._push(request, state, imr)
        if payload.get("path"): return await self._open(request, payload, imr)
        return await self._push(request, state, imr)

    async def _close(self, request, payload, imr):
        state = await self._load(request)
        state["tabs"].pop(payload.get("id", ""), None)
        return await self._push(request, self.next_active(state), imr)

    async def _reorder(self, request, payload, imr):
        state = await self._load(request)
        src, dst, keys = payload.get("from", ""), payload.get("to", ""), list(state["tabs"].keys())
        if src in keys and dst in keys:
            keys.insert(keys.index(dst), keys.pop(keys.index(src)))
            state["tabs"] = {k: state["tabs"][k] for k in keys}
            for i, k in enumerate(keys):
                if isinstance(state["tabs"][k], dict): state["tabs"][k]["order"] = i
        await self._save(request, state)
        imr.raw(self._bar_oob(await self.tab_bar_fn(state, self.tab_bar_id, self.intent_prefix, self.nesting_level, allow_new=self.allow_new, closable=self.closable, show_back=self.show_back)))
        return imr

    def push_history(self, tab: dict, old_path: str):
        if old_path: tab["history"] = (tab.setdefault("history", []) + [old_path])[-50:]

    async def _back(self, request, payload, imr):
        state = self.next_active(await self._load(request))
        tab = state["tabs"].get(payload.get("id") or state.get("active"))
        if not tab or not tab.get("history"): return imr
        tab["path"] = tab["history"].pop()
        return await self._push(request, state, imr)

# --- Chat Manager ---

CHAT_CSS = """
.cm-shell{display:flex;flex-direction:column;height:100%;width:100%;overflow:hidden;box-sizing:border-box;align-items:center;}
.cm-shell-inner{display:flex;flex-direction:column;width:100%;max-width:70rem;flex:1;min-height:0;}
.cm-header{flex-shrink:0;padding:.35rem .6rem;border-bottom:var(--border-thick) solid var(--border);display:flex;align-items:center;gap:.4rem;min-height:2.2rem;width:100%;}
.cm-msgs{flex:1;overflow-y:auto;padding:.5rem .6rem;display:flex;flex-direction:column;gap:.45rem;min-height:0;scroll-behavior:smooth;}
.cm-msgs::-webkit-scrollbar{width:.25rem;}
.cm-msgs::-webkit-scrollbar-thumb{background:var(--border);border-radius:.15rem;}
.cm-stream{flex-shrink:0;padding:0 .6rem;min-height:0;max-height:40vh;overflow-y:auto;}
.cm-footer{flex-shrink:0;border-top:var(--border-thick) solid var(--border);padding:.4rem .55rem;display:flex;flex-direction:column;gap:.25rem;}
.cm-no-input .cm-footer{display:none;}
.cm-input{width:100%;background:var(--bg);color:var(--text);border:var(--border-thick) solid var(--border);border-radius:var(--radius);padding:.4rem .55rem;font-family:var(--font-main);font-size:var(--font-size);resize:none;overflow-y:auto;min-height:2.4rem;line-height:1.45;box-sizing:border-box;}
.cm-input:focus{outline:none;border-color:var(--accent);}
.cm-opts-row{display:flex;align-items:center;gap:.3rem;flex-wrap:wrap;}
.cm-send{background:var(--accent_dim);color:var(--accent);border:var(--border-thick) solid var(--accent);padding:.28rem .9rem;border-radius:var(--radius);cursor:pointer;font-weight:600;font-size:.8rem;white-space:nowrap;margin-left:auto;}
.cm-send:hover{background:var(--accent);color:var(--bg);}
.cm-opt-lbl{display:flex;align-items:center;gap:.2rem;font-size:.7rem;color:var(--text_muted);cursor:pointer;white-space:nowrap;user-select:none;}
.cm-qbtn{background:none;border:none;color:var(--text_muted);font-size:.8rem;cursor:pointer;padding:.15rem .3rem;border-radius:.3rem;line-height:1;}
.cm-qbtn:hover{color:var(--accent);background:var(--accent_dim);}
.cm-tok-hint{font-size:.6rem;color:var(--text_muted);opacity:.7;white-space:nowrap;}
.cm-msg{display:flex;gap:.3rem;align-items:flex-end;width:100%; position:relative;}
.cm-msg.cm-me{flex-direction:row-reverse;}
.cm-msg.cm-sys{opacity:.75;}
.cm-avatar{width:2.5rem; height:2.5rem; border-radius:50%; flex-shrink:0; display:flex; align-items:center; justify-content:center; font-size:.65rem; font-weight:700; color:var(--accent); background:var(--accent_dim);border:var(--border-thick) solid var(--border);overflow:hidden;}
.cm-avatar img{width:100%; height:100%; object-fit:cover;}
.cm-bwrap{flex:1;display:flex;flex-direction:column;min-width:0;max-width:92%;}
.cm-msg.cm-me .cm-bwrap{align-items:flex-end;}
.cm-msg.cm-sys .cm-bwrap,.cm-msg.cm-full .cm-bwrap{max-width:100%;}
.cm-msg:hover .cm-acts-side{opacity:1;}
.cm-acts-side{display:flex;flex-direction:column;gap:.15rem;opacity:0;transition:opacity .15s;flex-shrink:0;justify-content:flex-end;padding-bottom:.35rem;}
.cm-act{background:var(--surface);border:var(--border-thick) solid var(--border);color:var(--text_muted);border-radius:.3rem;padding:.15rem .35rem;cursor:pointer;font-size:.7rem;line-height:1.2;display:block;white-space:nowrap;text-align:center;}
.cm-act:hover{color:var(--accent);border-color:var(--accent);}
.cm-bubble{padding:.5rem .75rem; border-radius:1rem;overflow-wrap:break-word;word-break:break-word;min-width:0;border:var(--border-thick) solid transparent;}
.cm-me .cm-bubble{border-bottom-right-radius:.2rem;}
.cm-other .cm-bubble{border-bottom-left-radius:.2rem;}
.cm-sys .cm-bubble{background:var(--bg_panel);border-color:var(--border);border-radius:.35rem;font-size:.78rem;}
.cm-meta{font-size:.63rem;opacity:.62;margin-bottom:.12rem;display:flex;align-items:center;gap:.3rem;flex-wrap:wrap;}
.cm-me .cm-meta{justify-content:flex-end;}
.cm-content{font-size:.84rem;line-height:1.5;overflow-wrap:break-word;word-break:break-word;min-width:0;}
.cm-content p{margin:.12rem 0;}.cm-content p:first-child{margin-top:0;}.cm-content p:last-child{margin-bottom:0;}
.cm-content pre{overflow-x:auto;white-space:pre-wrap;word-break:break-word;overflow-wrap:break-word;background:var(--surface);border:var(--border-thick) solid var(--border);border-radius:.3rem;padding:.4rem .6rem;margin:.3rem 0;max-width:100%;tab-size:4;}
.cm-content code{font-family:var(--font-mono);font-size:.82rem;}
.cm-content pre code{background:none;border:none;padding:0;white-space:pre-wrap;word-break:break-word;}
.cm-content img{max-width:100%;border-radius:var(--radius);}
.cm-think{margin-top:.28rem;}
.cm-think summary{font-size:.67rem;color:var(--text_muted);cursor:pointer;list-style:none;user-select:none;}
.cm-think summary::-webkit-details-marker{display:none;}
.cm-think-body{font-size:.7rem;color:var(--text_muted);font-family:var(--font-mono);padding:.3rem .5rem;background:var(--surface);border-radius:.3rem;margin-top:.2rem;white-space:pre-wrap;border:var(--border-thick) solid var(--border);max-height:14rem;overflow-y:auto;}
.cm-s-list .cm-bubble{border-radius:.35rem;}
.cm-s-compact .cm-msg{gap:.2rem;}
.cm-s-compact .cm-bubble{padding:.22rem .4rem;border-radius:.3rem;}
.cm-s-compact .cm-content{font-size:.78rem;}
.cm-s-compact .cm-meta{font-size:.58rem;}
.cm-s-log .cm-msg{flex-direction:column;gap:.08rem;}
.cm-s-log .cm-bubble{background:none;border:none;padding:.08rem .25rem;border-left:.18rem solid var(--border);border-radius:0;}
.cm-s-log .cm-bwrap{max-width:100%;}
.cm-working{display:none;align-items:center;gap:.4rem;font-size:.7rem;color:var(--text_muted);padding:.25rem .6rem;flex-shrink:0;border-top:var(--border-thick) solid var(--border);}
.cm-working.cm-on{display:flex;}
.cm-stream-bubble{padding:.5rem .75rem;border-radius:1rem;border-bottom-left-radius:.2rem;background:var(--glass);border:var(--border-thick) solid var(--border);font-size:.84rem;line-height:1.5;white-space:pre-wrap;word-break:break-word;overflow-wrap:break-word;}
.cm-empty{opacity:.45;text-align:center;padding:1.5rem;font-size:.82rem;}
.cm-pin-on{color:var(--accent) !important;}
.cm-unread-dot{width:.45rem;height:.45rem;border-radius:50%;background:var(--accent);flex-shrink:0;display:inline-block;}
"""

CHAT_VOICE_CSS = """
.cm-audio{display:block;width:100%;max-width:22rem;height:2rem;margin-top:.3rem;}
.cm-mic,.cm-call,.cm-hush{touch-action:none;user-select:none;-webkit-user-select:none;}
.cm-mic.active,.cm-call.active,.cm-hush.active{background:var(--accent);color:var(--bg);}
.cm-mic-off{opacity:.68;border-style:dashed;}
.cm-vad{font-size:.65rem;color:var(--text_muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:12rem;}
.cm-cap{flex-shrink:0;max-height:7.5rem;overflow-y:auto;padding:.25rem .6rem;border-top:var(--border-thick) solid var(--border);font-size:.84rem;line-height:1.5;}
.cm-cap:empty{display:none;}
.cm-cap-line{color:var(--text_muted);}
.cm-cap-now{color:inherit;}
.cm-cap-miss{font-style:italic;}
.cm-cap-miss::after{content:" (not spoken)";font-size:.65rem;}
.cm-cap-note{font-size:.65rem;font-style:italic;}
"""

CHAT_VOICE_JS = r"""
window.cmVoice = window.cmVoice || (function(){
    var WORKLET = "class P extends AudioWorkletProcessor{constructor(){super();this.n=0;this.a=new Float32Array(Math.round(sampleRate*0.02));this.b=new Float32Array(this.a.length)}process(i){var x=i[0];if(!x||!x[0])return true;var r=x[0],f=x[1]||x[0];for(var k=0;k<r.length;k++){this.a[this.n]=r[k];this.b[this.n]=f[k];if(++this.n===this.a.length){this.port.postMessage([this.a.slice(0),this.b.slice(0)]);this.n=0}}return true}}registerProcessor('cm-frames',P)";
    var M = null, S = null, P = null, O = null, playing = new Set(), AQ = {};
    var D = {threshold_db: 10, bargein_db: 6, min_db: -55, start_ms: 180, end_ms: 800, preroll_ms: 400, max_ms: 60000, calib_ms: 500, voicing: 0.45, min_voiced_ms: 250, bargein_ms: 400, echo_margin_db: 8, talkover: 1, echo_route: 1, merge_running: 1, captions: 1, caption_lines: 4};
    document.addEventListener('play', function(e){ var a = e.target; if (!(a.classList && a.classList.contains('cm-audio')) || hushed(a) || replayed(a)) return; playing.add(a); if (S) route(a); }, true);
    document.addEventListener('submit', function(e){ var f = e.target; if (f.classList && f.classList.contains('cm-form') && AQ[f.dataset.cmSid]) AQ[f.dataset.cmSid].spoken = false; }, true);
    ['pause', 'ended', 'emptied'].forEach(function(n){ document.addEventListener(n, function(e){ playing.delete(e.target); }, true); });
    document.addEventListener('visibilitychange', function(){ if (!document.hidden) revive(); });
    async function revive(){
        if (O && O.ctx.state !== 'running') O.ctx.resume().catch(function(){});
        if (!S || S.mode !== 'call' || !M) return;
        if (M.ctx.state !== 'running') await M.ctx.resume().catch(function(){});
        if (M.ctx.state === 'running' && M.stream.getAudioTracks().some(function(t){ return t.readyState === 'live'; })) return;
        var sid = S.cfg.sid; close(); Object.assign(S, {state: 'listening', rec: [], pre: [], above: 0, vrun: 0, below: 0, voiced: 0});
        try { await mic(); show('back - stay quiet a moment', sid); } catch (e) { fail(e, sid); }
    }
    document.addEventListener('cm-voice', function(e){
        var d = e.detail || {}; if (!P || P.sid !== d.sid) return;
        if (!d.heard) { resume(P.els); show('nothing heard - reply continues', d.sid); } else if (AQ[d.sid]) drop(AQ[d.sid]);
        P = null;
    });
    document.addEventListener('cm-voice-audio', function(e){
        var d = e.detail || {}, q = AQ[d.sid];
        if (!q || q.turn !== d.turn) {
            var gone = q ? q.gone : {};
            if (gone[d.turn]) return;
            if (q) { gone[q.turn] = 1; drop(q); }
            q = AQ[d.sid] = {sid: d.sid, turn: d.turn, next: 0, parts: {}, seen: {}, cur: null, dropped: false, spoken: false, gone: gone};
        }
        if (q.dropped || d.last || MUTE[d.sid]) return;
        if (q.seen[d.seq]) return;
        q.seen[d.seq] = 1;
        q.spoken = true; q.parts[d.seq] = d; playNext(d.sid);
    });
    document.addEventListener('cm-voice-say', function(e){ var d = e.detail || {}; show(d.text || '', d.sid); });
    document.addEventListener('cm-voice-stop', function(e){ var d = e.detail || {}; silence(d.sid); if (P && P.sid === d.sid) P.els = []; });
    var MUTE = {};
    try { MUTE = JSON.parse(localStorage.getItem('cmVoiceMute') || '{}') || {}; } catch (e) {}
    function hush(btn, ev){
        ev.preventDefault();
        var sid = btn.dataset.cmSid;
        if (MUTE[sid]) delete MUTE[sid]; else { MUTE[sid] = 1; silence(sid); }
        try { localStorage.setItem('cmVoiceMute', JSON.stringify(MUTE)); } catch (e) {}
        mark(sid);
    }
    function silence(sid){
        if (AQ[sid]) drop(AQ[sid]);
        var f = document.querySelector('.cm-form[data-cm-sid="' + sid + '"]'), shell = f && f.closest('.cm-shell');
        Array.from(playing).forEach(function(a){ if (shell && shell.contains(a)) a.pause(); });
    }
    function hushed(a){
        if (!a.autoplay) return false;
        var f = a.closest('.cm-shell'), form = f && f.querySelector('.cm-form');
        if (!form || !MUTE[form.dataset.cmSid]) return false;
        a.autoplay = false; a.pause();
        return true;
    }
    function mark(sid){ document.querySelectorAll('.cm-hush[data-cm-sid="' + sid + '"]').forEach(function(b){ var m = !!MUTE[sid]; b.classList.toggle('active', m); b.innerHTML = m ? '&#x1F507;' : '&#x1F50A;'; b.title = m ? 'Replies are muted in this chat (this browser) - tap to hear them again' : 'Stop speaking now and mute replies (the reply is still written); tap again to hear replies'; }); }
    function marks(r){ if (r && r.querySelectorAll) r.querySelectorAll('.cm-hush').forEach(function(b){ if (MUTE[b.dataset.cmSid]) mark(b.dataset.cmSid); }); }
    document.addEventListener('htmx:load', function(e){ marks(e.target); });
    marks(document);
    function drop(q){
        if (q.dropped) return;
        if (q.cur || Object.keys(q.parts).length) caption(q.sid, 'reply cut', 'cm-cap-note');
        q.dropped = true; q.parts = {};
        if (q.cur) { q.cur.pause(); q.cur.remove(); q.cur = null; }
    }
    function replayed(a){
        if (!a.autoplay) return false;
        a.autoplay = false;
        var f = a.closest('.cm-shell'), form = f && f.querySelector('.cm-form'), q = form && AQ[form.dataset.cmSid];
        if (!q || !q.spoken) return false;
        q.spoken = false; a.pause();
        return true;
    }
    function playNext(sid){
        var q = AQ[sid]; if (!q || q.dropped || q.cur) return;
        if (S && S.mode === 'call' && S.state === 'speaking') { setTimeout(function(){ playNext(sid); }, 300); return; }
        var d = q.parts[q.next]; if (!d) return;
        delete q.parts[q.next]; q.next++;
        if (!d.audio_b64) { caption(sid, d.error ? d.text + ' [not spoken - ' + d.error + ']' : d.text, 'cm-cap-miss'); playNext(sid); return; }
        var a = document.createElement('audio'); a.className = 'cm-audio'; a.style.display = 'none'; a.src = 'data:audio/' + (d.format || 'wav') + ';base64,' + d.audio_b64;
        document.body.appendChild(a); q.cur = a;
        var line = null, done = function(){ a.remove(); if (q.cur === a) q.cur = null; playNext(sid); };
        a.addEventListener('ended', done); a.addEventListener('error', done);
        var p = a.play(); if (p && p.catch) p.catch(function(e){ if (!e || e.name !== 'NotAllowedError') return; show('tap the page once to allow audio', sid); if (line) line.classList.add('cm-cap-miss'); done(); });
        line = caption(sid, d.text);
    }
    function capBox(sid){
        var f = document.querySelector('.cm-form[data-cm-sid="' + sid + '"]'), shell = f && f.closest('.cm-shell');
        if (!shell || !copt(sid, 'captions')) return null;
        var c = shell.querySelector('.cm-cap');
        if (!c) { var foot = f.closest('.cm-footer'); c = document.createElement('div'); c.className = 'cm-cap'; c.setAttribute('role', 'log'); c.setAttribute('aria-label', 'Spoken reply captions'); foot.parentNode.insertBefore(c, foot); }
        return c;
    }
    function caption(sid, text, cls){
        var c = text && capBox(sid); if (!c) return null;
        var now = c.querySelector('.cm-cap-now'), l = document.createElement('div');
        if (now) now.classList.remove('cm-cap-now');
        l.className = 'cm-cap-line cm-cap-now' + (cls ? ' ' + cls : ''); l.textContent = text; c.appendChild(l);
        while (c.children.length > copt(sid, 'caption_lines')) c.removeChild(c.firstChild);
        c.scrollTop = c.scrollHeight;
        return l;
    }
    function out(){
        if (O) return O;
        var ctx = new AudioContext(), an = ctx.createAnalyser(), sink = ctx.createGain();
        an.fftSize = 2048; sink.connect(ctx.destination);
        O = {ctx: ctx, an: an, sink: sink, buf: new Float32Array(an.fftSize), hist: []};
        if (opt('echo_route')) loop(O).catch(function(e){ console.warn('cmVoice: echo loopback unavailable, replies play directly', e); });
        return O;
    }
    async function loop(o){
        var dest = o.ctx.createMediaStreamDestination(), a = new RTCPeerConnection(), b = new RTCPeerConnection(), el = new Audio();
        a.onicecandidate = function(e){ if (e.candidate) b.addIceCandidate(e.candidate); };
        b.onicecandidate = function(e){ if (e.candidate) a.addIceCandidate(e.candidate); };
        b.ontrack = function(e){ el.srcObject = e.streams[0]; el.play().then(function(){ o.sink.disconnect(o.ctx.destination); o.looped = el; }).catch(function(){}); };
        o.sink.connect(dest); dest.stream.getTracks().forEach(function(t){ a.addTrack(t, dest.stream); });
        var off = await a.createOffer(); await a.setLocalDescription(off); await b.setRemoteDescription(off);
        var ans = await b.createAnswer(); await b.setLocalDescription(ans); await a.setRemoteDescription(ans);
        o.pcs = [a, b];
    }
    function route(a){
        var o = out();
        if (!a._cmOut) { try { var s = o.ctx.createMediaElementSource(a); s.connect(o.an); s.connect(o.sink); a._cmOut = 1; } catch (e) { a._cmOut = -1; } }
        if (o.ctx.state === 'suspended') o.ctx.resume();
    }
    function outDb(){ if (!O) return -120; O.an.getFloatTimeDomainData(O.buf); O.hist.push(db(O.buf)); if (O.hist.length > 3) O.hist.shift(); return Math.max.apply(null, O.hist); }
    function echoGate(e, o){
        var m = opt('echo_margin_db'), d = e - o;
        if (!m || o < -80) return true;
        if (M.ern < 15) { M.erl = M.ern++ ? Math.max(M.erl, d) : d; return false; }
        if (d < M.erl + m) { M.erl += d > M.erl ? 0.3 * (d - M.erl) : -0.02; return false; }
        return true;
    }
    function pick(c, k){ return (c && c[k] !== undefined && c[k] !== null && c[k] !== '') ? Number(c[k]) : D[k]; }
    function opt(k){ return pick(S && S.cfg, k); }
    function copt(sid, k){ var b = document.querySelector('.cm-form[data-cm-sid="' + sid + '"] .cm-mic'); return pick(b && JSON.parse(b.dataset.cmVoice), k); }
    function show(t, sid){ var el = document.getElementById('cm-vad-' + (sid || (S && S.cfg.sid))); if (el) el.textContent = t; }
    function db(x){ var s = 0; for (var i = 0; i < x.length; i++) s += x[i] * x[i]; return 10 * Math.log10(s / x.length + 1e-12); }
    function frames(ms){ return Math.ceil(ms / 20); }
    function voicing(x){
        var d = Math.max(1, Math.round(M.rate / 16000)), n = Math.floor(x.length / d), y = new Float32Array(n), m = 0, i, lag, best = 0;
        for (i = 0; i < n; i++) { y[i] = x[i * d]; m += y[i]; }
        m /= n;
        for (i = 0; i < n; i++) y[i] -= m;
        var sr = M.rate / d, lo = Math.floor(sr / 400), hi = Math.min(Math.ceil(sr / 70), n - Math.floor(n / 3));
        for (lag = lo; lag <= hi; lag++) {
            var s = 0, ea = 0, eb = 0;
            for (i = 0; i + lag < n; i++) { s += y[i] * y[i + lag]; ea += y[i] * y[i]; eb += y[i + lag] * y[i + lag]; }
            var r = s / Math.sqrt(ea * eb + 1e-12);
            if (r > best) best = r;
        }
        return best;
    }
    async function mic(){
        if (M) return M;
        var stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1}});
        var ctx = new AudioContext();
        await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([WORKLET], {type: 'application/javascript'})));
        var src = ctx.createMediaStreamSource(stream), f = function(t, hz){ var b = ctx.createBiquadFilter(); b.type = t; b.frequency.value = hz; return b; };
        var aa = f('lowpass', 7000), hp = f('highpass', 300), lp = f('lowpass', 3400), merge = ctx.createChannelMerger(2), mute = ctx.createGain();
        src.connect(aa); aa.connect(merge, 0, 0);
        src.connect(hp); hp.connect(lp); lp.connect(merge, 0, 1);
        var node = new AudioWorkletNode(ctx, 'cm-frames', {numberOfInputs: 1, numberOfOutputs: 1, channelCount: 2, channelCountMode: 'explicit'});
        mute.gain.value = 0; merge.connect(node); node.connect(mute); mute.connect(ctx.destination);
        node.port.onmessage = function(e){ if (M) frame(e.data[0], e.data[1]); };
        M = {stream: stream, ctx: ctx, rate: ctx.sampleRate, cal: frames(D.calib_ms), fs: 0, fn: 0, floor: -90, erl: 0, ern: 0};
        playing.forEach(route);
        return M;
    }
    function close(){ if (!M) return; M.stream.getTracks().forEach(function(t){ t.stop(); }); M.ctx.close(); M = null; }
    function pauseAll(){ var els = Array.from(playing); els.forEach(function(a){ a.pause(); }); return els; }
    function resume(els){ (els || []).forEach(function(a){ if (a.isConnected && a.paused && !a.ended) { var p = a.play(); if (p && p.catch) p.catch(function(){}); } }); }
    function frame(raw, band){
        if (S && !document.body.contains(S.btn)) { var sid = S.cfg.sid; resume(S.paused); S = null; close(); show('', sid); return; }
        if (S && S.mode === 'hold') S.rec.push(raw);
        var e = db(band);
        if (M.cal > 0) { M.fs += e; M.fn++; M.floor = M.fs / M.fn; if (--M.cal === 0 && S && S.mode === 'call') show('listening'); return; }
        var guard = playing.size > 0 && !(S && S.state === 'speaking');
        var clear = !guard || (echoGate(e, outDb()) && opt('talkover'));
        var speech = clear && e > M.floor + opt('threshold_db') + (guard ? opt('bargein_db') : 0) && e > opt('min_db');
        var voiced = speech && voicing(band) >= opt('voicing');
        M.floor = e < M.floor ? M.floor * 0.9 + e * 0.1 : M.floor + (speech ? 0.0002 : 0.01) * (e - M.floor);
        if (!S || S.mode !== 'call') return;
        S.pre.push(raw); while (S.pre.length > frames(Math.max(opt('preroll_ms'), opt('start_ms') + 200, opt('bargein_ms') + 200))) S.pre.shift();
        if (S.state === 'listening') {
            S.above = speech ? S.above + 1 : 0; S.vrun = speech ? S.vrun + (voiced ? 1 : 0) : 0;
            if (S.above >= frames(opt(guard ? 'bargein_ms' : 'start_ms')) && S.vrun * 2 >= S.above) {
                S.paused = guard ? pauseAll() : []; S.state = 'speaking'; S.rec = S.pre.slice(); S.below = 0; S.voiced = S.vrun;
                show(S.paused.length ? 'interrupting - reply paused' : 'hearing you');
            }
        } else {
            S.rec.push(raw); S.below = speech ? 0 : S.below + 1; if (voiced) S.voiced++;
            if (S.below >= frames(opt('end_ms')) || S.rec.length * 20 >= opt('max_ms')) finish();
        }
    }
    function finish(){
        var rec = S.rec.slice(0, S.rec.length - Math.max(0, S.below - 10)), paused = S.paused, voicedMs = S.voiced * 20;
        S.rec = []; S.state = 'listening'; S.above = 0; S.vrun = 0; S.paused = [];
        if (voicedMs < opt('min_voiced_ms')) { resume(paused); show('ignored - no clear speech'); return; }
        var shell = S.btn.closest('.cm-shell'), stop = shell && shell.querySelector('.cm-working.cm-on [hx-post]');
        if (paused.length || (stop && opt('merge_running'))) {
            if (stop) stop.click();
            P = {sid: S.cfg.sid, els: paused};
        }
        send(rec);
    }
    function send(frames_){
        var n = frames_.reduce(function(a, f){ return a + f.length; }, 0);
        if (n < M.rate * 0.3) { show('too short - keep talking a little longer'); return; }
        var x = new Float32Array(n), o = 0;
        frames_.forEach(function(f){ x.set(f, o); o += f.length; });
        show(S.mode === 'call' ? 'sent - listening' : 'sent');
        if (AQ[S.cfg.sid]) AQ[S.cfg.sid].spoken = false;
        htmx.ajax('POST', '/im/in', {values: {type: S.cfg.intent, cid: S.cfg.sid, branch: S.cfg.branch, lvl: S.cfg.lvl, audio_b64: wav(x, M.rate)}, swap: 'none'});
    }
    function wav(x, rate){
        var out = 16000, len = Math.floor(x.length * out / rate), b = new DataView(new ArrayBuffer(44 + len * 2));
        var s = function(o, str){ for (var i = 0; i < str.length; i++) b.setUint8(o + i, str.charCodeAt(i)); };
        s(0, 'RIFF'); b.setUint32(4, 36 + len * 2, true); s(8, 'WAVE'); s(12, 'fmt '); b.setUint32(16, 16, true); b.setUint16(20, 1, true); b.setUint16(22, 1, true);
        b.setUint32(24, out, true); b.setUint32(28, out * 2, true); b.setUint16(32, 2, true); b.setUint16(34, 16, true); s(36, 'data'); b.setUint32(40, len * 2, true);
        for (var i = 0; i < len; i++) { var p = i * rate / out, j = Math.floor(p), t = p - j, v = (x[j] || 0) * (1 - t) + (x[j + 1] || 0) * t; b.setInt16(44 + i * 2, Math.max(-1, Math.min(1, v)) * 32767, true); }
        var bytes = new Uint8Array(b.buffer), bin = '';
        for (var m = 0; m < bytes.length; m += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(m, m + 0x8000));
        return 'data:audio/wav;base64,' + btoa(bin);
    }
    function fail(e, sid){ show(e && e.name === 'NotAllowedError' ? 'mic blocked - allow it in the browser' : 'mic unavailable (' + (e && e.name) + ') - needs https or localhost', sid); }
    async function hold(btn, ev){
        ev.preventDefault();
        if (S) return;
        var c = JSON.parse(btn.dataset.cmVoice);
        S = {cfg: c, btn: btn, mode: 'hold', rec: [], pre: [], held: true, paused: []}; btn.classList.add('active'); show('opening mic', c.sid);
        try { await mic(); } catch (e) { fail(e, c.sid); S = null; btn.classList.remove('active'); return; }
        if (!S || !S.held) { close(); return; }
        show('listening - release to send');
    }
    function release(btn){
        if (!S || S.mode !== 'hold' || !S.held) return;
        S.held = false; btn.classList.remove('active');
        if (M) send(S.rec);
        S = null; close();
    }
    function _setMicBtn(btn, on){
        if (!btn) return;
        btn.classList.toggle('active', !!on);
        btn.classList.toggle('cm-mic-off', !on);
        if (btn.id && btn.id.indexOf('cm-mic-btn-') === 0) {
            btn.innerHTML = on ? '&#x1F3A4; Mic: On' : '&#x1F507; Mic: Off';
            btn.title = on ? 'Live microphone is ON (click to turn off)' : 'Live microphone is OFF (click to turn on)';
        }
    }
    async function toggleCall(btn){
        var c = JSON.parse(btn.dataset.cmVoice);
        if (S && S.mode === 'call') { resume(S.paused); var oldBtn = S.btn; S = null; _setMicBtn(oldBtn, false); _setMicBtn(btn, false); close(); show('', c.sid); return; }
        if (S) return;
        S = {cfg: c, btn: btn, mode: 'call', state: 'listening', rec: [], pre: [], above: 0, vrun: 0, below: 0, voiced: 0, paused: []}; _setMicBtn(btn, true); show('opening mic', c.sid);
        try { await mic(); } catch (e) { fail(e, c.sid); S = null; _setMicBtn(btn, false); return; }
        if (M.cal > 0) show('stay quiet a moment - measuring the room');
    }
    function setMuted(sid, muted){ if (muted) { MUTE[sid] = 1; silence(sid); } else { delete MUTE[sid]; } try { localStorage.setItem('cmVoiceMute', JSON.stringify(MUTE)); } catch (e) {} mark(sid); }
    return {hold: hold, release: release, toggleCall: toggleCall, hush: hush, setMuted: setMuted};
})();
"""

CHAT_SCRIPT = """
function cmCopyText(text) {
    if (!text) { cmToast('Nothing to copy'); return; }
    var ok = function(){ cmToast('Copied'); }, bad = function(){ cmToast('Copy failed'); };
    if (navigator.clipboard && navigator.clipboard.writeText) { navigator.clipboard.writeText(text).then(ok).catch(function(){ if (cmCopyFallback(text)) ok(); else bad(); }); }
    else { if (cmCopyFallback(text)) ok(); else bad(); }
}
function cmCopyFallback(text) {
    var ta = document.createElement('textarea');
    ta.value = text; ta.style.position = 'fixed'; ta.style.opacity = '0';
    document.body.appendChild(ta); ta.focus(); ta.select();
    var r = false;
    try { r = document.execCommand('copy'); } catch(e) {}
    document.body.removeChild(ta);
    return r;
}
function cmCopyConversation(sid) {
    var msgs = document.getElementById('cm-msgs-' + sid);
    if (!msgs) { cmToast('Nothing to copy'); return; }
    var NL = String.fromCharCode(10);
    var parts = Array.from(msgs.querySelectorAll('.cm-msg')).map(function(m) {
        var b = m.querySelector('.cm-bubble'); if (!b) return '';
        var who = m.classList.contains('cm-me') ? 'You' : (m.classList.contains('cm-sys') ? 'System' : 'Assistant');
        return '**' + who + ':** ' + (b.dataset.raw || b.innerText);
    }).filter(Boolean);
    cmCopyText(parts.join(NL + NL));
}
function cmToast(msg) {
    var t = document.createElement('div');
    t.textContent = msg;
    t.style.cssText = 'position:fixed;bottom:1.5rem;left:50%;transform:translateX(-50%);background:var(--accent_dim);color:var(--accent);border:var(--border-thick) solid var(--accent);padding:.4rem .9rem;border-radius:var(--radius);font-size:.8rem;z-index:99999;opacity:0;transition:opacity .15s';
    document.body.appendChild(t);
    requestAnimationFrame(function(){ t.style.opacity='1'; });
    setTimeout(function(){ t.style.opacity='0'; setTimeout(function(){ t.remove(); }, 200); }, 1400);
}
(function(){
    if (window.__cmInit) return;
    window.__cmInit = true;
    document.addEventListener('input', function(e){
        var el = e.target; if(!el.classList.contains('cm-input')) return;
        el.style.height = 'auto';
        var maxH = window.innerHeight * parseFloat((el.closest('.cm-shell')||{}).dataset?.maxIn||'40') / 100;
        el.style.height = Math.min(el.scrollHeight, maxH) + 'px';
        el.style.overflowY = el.scrollHeight > maxH ? 'auto' : 'hidden';
        var sid_i = el.id.replace('cm-in-','');
        try { if (el.value) sessionStorage.setItem('cm-draft-' + sid_i, el.value); else sessionStorage.removeItem('cm-draft-' + sid_i); } catch(err) {}
        var hint = document.getElementById('cm-tok-' + sid_i);
        if(hint) hint.textContent = '~' + Math.max(1, Math.round(el.value.length/4)) + 't';
    });
    document.addEventListener('keydown', function(e) {
        if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
            var el = e.target; if(!el.classList.contains('cm-input')) return;
            e.preventDefault();
            var shell = el.closest('.cm-shell') || document;
            var btn = shell.querySelector('.cm-send');
            if (btn) btn.click();
        }
    });
    document.addEventListener('click', function(e){
        var btn = e.target.closest('[data-cm-pin]'); if(!btn) return;
        var msgs = document.getElementById('cm-msgs-'+btn.dataset.cmPin); if(!msgs) return;
        var now = msgs.dataset.pinned !== 'true';
        msgs.dataset.pinned = now?'true':'false';
        btn.classList.toggle('cm-pin-on', now);
        if(now) msgs.scrollTo({top:msgs.scrollHeight, behavior:'smooth'});
    });
    document.addEventListener('submit', function(e) {
        var form = e.target; if(!form.classList.contains('cm-form')) return;
        var sid = form.dataset.cmSid;
        var ta = document.getElementById('cm-in-' + sid);
        if (ta && !ta.value.trim()) { e.preventDefault(); return; }
        if (ta) { ta.value = ''; ta.style.height = 'auto'; }
        try { sessionStorage.removeItem('cm-draft-' + sid); } catch(err) {}
        var hint = document.getElementById('cm-tok-' + sid); if(hint) hint.textContent = '~0t';
    });
    function scrollPinned(root) {
        if (!root || !root.querySelectorAll) return;
        if (root.matches && root.matches('.cm-msgs[data-pinned="true"]')) root.scrollTop = root.scrollHeight;
        root.querySelectorAll('.cm-msgs[data-pinned="true"]').forEach(function(m){ m.scrollTop = m.scrollHeight; });
    }
    function restoreDrafts(root) {
        if (!root || !root.querySelectorAll) return;
        var list = Array.prototype.slice.call(root.querySelectorAll('textarea.cm-input[id^="cm-in-"]'));
        if (root.matches && root.matches('textarea.cm-input[id^="cm-in-"]')) list.push(root);
        list.forEach(function(ta) {
            if (ta.value) return;
            var sid_d = ta.id.replace('cm-in-', '');
            try {
                var saved = sessionStorage.getItem('cm-draft-' + sid_d);
                if (saved) {
                    ta.value = saved;
                    var hint = document.getElementById('cm-tok-' + sid_d);
                    if (hint) hint.textContent = '~' + Math.max(1, Math.round(saved.length / 4)) + 't';
                }
            } catch(err) {}
        });
    }
    document.addEventListener('DOMContentLoaded', function() { restoreDrafts(document); });
    document.body.addEventListener('htmx:afterSwap', function(evt) { scrollPinned(evt.detail.target); restoreDrafts(evt.detail.target); });
    document.body.addEventListener('htmx:oobAfterSwap', function(evt) { scrollPinned(evt.detail.target); restoreDrafts(evt.detail.target); });
})();
""" + MD_CODE_MIRROR_INIT_JS

class ChatManager:
    SCRIPT = CHAT_SCRIPT + CHAT_VOICE_JS

    def __init__(self, **kwargs):
        self.namespace = kwargs.get("namespace", "chat")
        self.base_url = kwargs.get("base_url", "").rstrip("/")
        self.scope = kwargs.get("scope", "user")
        self.view_style = kwargs.get("view_style", "bubble")
        if self.view_style not in ("bubble", "list", "compact", "log"): self.view_style = "bubble"
        self.markdown = kwargs.get("markdown", True)
        self.markdown_mode = kwargs.get("markdown_mode", "standard")
        self.show_avatars = kwargs.get("show_avatars", True)
        self.input_enabled = kwargs.get("input_enabled", True)
        self.input_max_pct = max(10, min(kwargs.get("input_max_pct", 40), 70))
        self.placeholder = kwargs.get("placeholder", "Type a message\u2026 (Ctrl+Enter to send)")
        self.allow_edit = kwargs.get("allow_edit", True)
        self.allow_delete = kwargs.get("allow_delete", True)
        self.allow_copy = kwargs.get("allow_copy", True)
        self.show_info = kwargs.get("show_info", True)
        self.collapsible = kwargs.get("collapsible", True)
        self.stream_toggle = kwargs.get("stream_toggle", True)
        self.think_toggle = kwargs.get("think_toggle", False)
        self.stop_enabled = kwargs.get("stop_enabled", True)
        self.show_export = kwargs.get("show_export", True)
        self.show_config = kwargs.get("show_config", False)
        self.codemirror_enabled = kwargs.get("codemirror_enabled", True)
        self.show_attach = kwargs.get("show_attach", False)
        self.show_pipeline = kwargs.get("show_pipeline", False)
        self.intent_prefix = kwargs.get("intent_prefix", "")
        self.action_intent_prefix = kwargs.get("action_intent_prefix", "")
        self.inrows = kwargs.get("inrows", 2)
        self.wordwrap = kwargs.get("wordwrap", True)
        self.bubble_margin = kwargs.get("bubble_margin", 8)
        self.max_bubble_width = kwargs.get("max_bubble_width", 90)
        self.avatar_size = kwargs.get("avatar_size", 50)
        self.pin_enabled = kwargs.get("pin_enabled", True)
        self.bubble_me_bg = kwargs.get("bubble_me_bg", "rgba(0, 160, 220, .18)")
        self.bubble_me_border = kwargs.get("bubble_me_border", "rgba(0, 180, 255, .4)")
        self.bubble_other_bg = kwargs.get("bubble_other_bg", "var(--glass)")
        self.bubble_other_border = kwargs.get("bubble_other_border", "var(--border)")
        self.show_model = kwargs.get("show_model", False)
        self.branch_id = kwargs.get("branch_id", "")
        self.nesting_level = kwargs.get("nesting_level", 1)
        self.IM = kwargs.get("IM", None)
        self.intent_name = kwargs.get("intent_name", "submit")
        self.voice = kwargs.get("voice", False)
        self.audio_intent = kwargs.get("audio_intent", f"{self.namespace}_audio")
        self.show_thinking_stream = kwargs.get("show_thinking_stream", True)
        self.thought_label = kwargs.get("thought_label", "Thinking")
        if self.IM is not None and kwargs.get("on_submit"): self.IM.scripts[self.intent_name] = [kwargs["on_submit"]]

    @property
    def CSS(self): return CHAT_CSS + CHAT_VOICE_CSS + f""".cm-me .cm-bubble{{background:var(--rp-bubble-me-bg, {self.bubble_me_bg});border-color:var(--rp-bubble-me-border, {self.bubble_me_border});}}.cm-other .cm-bubble{{background:var(--rp-bubble-other-bg, {self.bubble_other_bg});border-color:var(--rp-bubble-other-border, {self.bubble_other_border});}}"""

    def shell(self, sid, messages=None, user=None, header_html="", extra_footer="", sprites=None, viewer_name="", room_owner="", is_working=False, partial_content="", partial_thinking="", owns_conversation=False, stop_intent=None, voice_opts=None, think=None, think_toggle=None, stop_enabled=None, voice=None, mic=None, speaker=None, mic_on=None, speaker_on=None, mic_toggle_intent=None, speaker_toggle_intent=None, show_model=None, show_working=True):
        style_cls, no_in_cls = f"cm-s-{self.view_style}", "" if self.input_enabled else " cm-no-input"
        vname = viewer_name or (user.username if user else "")
        msgs_html = self.render_messages(messages, vname, user, sprites, room_owner, owns_conversation, show_model=show_model) if messages is not None else '<div class="cm-empty">No messages yet.</div>'
        hdr = f"""<div class="cm-header">{header_html}</div>""" if header_html else ""
        footer = self._footer_html(sid, extra_footer, voice_opts, think, think_toggle=think_toggle, voice=voice, mic=mic, speaker=speaker, mic_on=mic_on, speaker_on=speaker_on, mic_toggle_intent=mic_toggle_intent, speaker_toggle_intent=speaker_toggle_intent) if self.input_enabled or extra_footer else ""
        eff_stop = self.stop_enabled if stop_enabled is None else bool(stop_enabled)
        work_html = self.working_html(sid, stop_intent if eff_stop else None).replace(' hx-swap-oob="outerHTML"', '') if (is_working and show_working) else f"""<div id="cm-work-{sid}" class="cm-working"></div>"""
        eff_pt = partial_thinking if self.show_thinking_stream else ""
        stream_html = self.stream_content_html(sid, partial_content, eff_pt).replace(' hx-swap-oob="innerHTML"', ' class="cm-stream"') if (partial_content or eff_pt) else f"""<div id="cm-stream-{sid}" class="cm-stream"></div>"""
        return f"""<div class="cm-shell {style_cls}{no_in_cls}" data-max-in="{self.input_max_pct}"><div class="cm-shell-inner">{hdr}<div id="cm-msgs-{sid}" class="cm-msgs" data-pinned="true">{msgs_html}</div>{stream_html}{work_html}{footer}</div></div>"""

    def render_messages(self, messages, viewer_name="", user=None, sprites=None, room_owner="", owns_conversation=False, show_model=None):
        if not messages: return '<div class="cm-empty">No messages yet.</div>'
        sprites, vname, role_u, out = sprites or {}, viewer_name or (user.username if user else ""), getattr(user, "role", "user") if user else "user", ""
        for m in messages:
            if m.get("deleted"): continue
            uname = m.get("user_name", "") or m.get("persona_name", "")
            is_me = (uname == vname) if uname else (m.get("role") == "user" and bool(vname))
            can_del = is_me or room_owner == vname or role_u in ("admin", "moderator") or owns_conversation
            out += self.render_message(m, is_me=is_me, can_edit=is_me, can_delete=can_del, sprites=sprites, show_model=show_model)
        return out or '<div class="cm-empty">No messages.</div>'

    def render_message(self, msg, is_me=False, can_edit=False, can_delete=False, sprites=None, show_model=None):
        sprites, role, mid = sprites or {}, msg.get("role", "user"), msg.get("id", "")
        display = msg.get("user_name") or msg.get("persona_name") or ("AI" if role == "assistant" else "?")
        content_raw = msg.get("content", "")
        content = md_plus_transpiler(content_raw, mode=self.markdown_mode) if self.markdown else UI.escape(content_raw)
        thinking = msg.get("thinking") or msg.get("thought") or ""
        t_lbl = UI.escape(str(msg.get("thought_label") or self.thought_label))
        think_html = f"""<details class="cm-think"><summary>&#x1F4AD; {t_lbl} ({max(1, len(thinking) // 4)}t)</summary><div class="cm-think-body">{UI.escape(thinking)}</div></details>""" if (thinking and self.collapsible) else ""
        t = msg.get("timestamp", "") or msg.get("created_at", "")
        ts = (str(t)[:16].replace("T", " ") if isinstance(t, str) else t.strftime("%H:%M")) if t else ""
        info_parts, tok_count = [], f"~{len(content_raw) // 4}t" if self.show_info else ""
        eff_model = self.show_model if show_model is None else bool(show_model)
        if eff_model and msg.get("model"): info_parts.append(UI.escape(str(msg["model"])))
        if self.show_info and msg.get("prompt_tokens"): info_parts.append(f"""{msg["prompt_tokens"]}+{msg.get("response_tokens", 0)}t""")
        if msg.get("badge"): info_parts.append(UI.escape(str(msg["badge"])))
        meta_left, meta_right = UI.escape(display) if not is_me else "", " ".join(filter(None, [ts] + info_parts + ([tok_count] if tok_count else [])))
        edited = ' <span style="opacity:.5;font-size:.58rem">(edited)</span>' if msg.get("edited") else ""
        meta = f"""<div class="cm-meta">{meta_left}{" - " if meta_left and meta_right else ""}{meta_right}{edited}</div>""" if (meta_left or meta_right) else ""
        audio = msg.get("audio") or {}
        audio_html = f"""<audio class="cm-audio" controls preload="none" {"autoplay" if audio.get("autoplay") else ""} src="{UI.escape(audio["url"])}"></audio>""" if audio.get("url") else ""
        seen_html = f"""<details class="cm-think"><summary>&#x1F441; As read from the pictures</summary><div class="cm-think-body">{UI.escape(msg["seen"])}</div></details>""" if msg.get("seen") else ""
        bubble = f"""<div class="cm-bubble" id="cm-bubble-{mid}" data-raw="{UI.escape(content_raw)}">{meta}<div class="cm-content">{content}</div>{self._files_html(msg.get("files"))}{seen_html}{audio_html}{think_html}</div>"""
        acts = []
        if self.allow_copy and mid: acts.append(f"""<button class="cm-act" onclick="cmCopyText(document.getElementById('cm-bubble-{mid}').dataset.raw||'')" title="Copy markdown">&#x2398;</button>""")
        if can_edit and role != "system" and self.allow_edit and mid:
            if self.action_intent_prefix: acts.append(f"""<button class="cm-act" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{{"type": "{self.action_intent_prefix}_msg_edit_form", "id": "{mid}", "lvl":{self.nesting_level}}}' title="Edit">&#x270E;</button>""")
            elif self.base_url: acts.append(f"""<button class="cm-act" hx-get="{self.base_url}/msg/edit_form/{mid}" hx-target="#cm-msg-{mid}" hx-swap="outerHTML" title="Edit">&#x270E;</button>""")
            if role == "user" and self.action_intent_prefix: acts.append(f"""<button class="cm-act" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{{"type": "{self.action_intent_prefix}_msg_retry", "id": "{mid}", "lvl":{self.nesting_level}}}' title="Retry from here">&#x21BA;</button>""")
        if can_delete and self.allow_delete and mid:
            if self.action_intent_prefix: acts.append(f"""<button class="cm-act" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{{"type": "{self.action_intent_prefix}_msg_delete", "id": "{mid}", "lvl":{self.nesting_level}}}' hx-confirm="Delete?" title="Delete">&#x2715;</button>""")
            elif self.base_url: acts.append(f"""<button class="cm-act" hx-post="{self.base_url}/msg/delete" hx-vals='{{"id":"{mid}"}}' hx-target="#cm-msg-{mid}" hx-swap="outerHTML" hx-confirm="Delete?" title="Delete">&#x2715;</button>""")
        acts += [f"""<button class="cm-act" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{UI.escape(json.dumps(a["vals"]))}' title="{UI.escape(a.get("title", ""))}">{a.get("icon", "&#x22EF;")}</button>""" for a in msg.get("actions") or []]
        acts_html, bwrap = f"""<div class="cm-acts-side">{"".join(acts)}</div>""" if acts else "", f"""<div class="cm-bwrap">{bubble}</div>"""
        if role == "system": return f"""<div class="cm-msg cm-sys cm-full" id="cm-msg-{mid}" data-msg-id="{mid}">{bwrap}{acts_html}</div>"""
        avatar = self._avatar_html(display, sprites.get(display, "")) if self.show_avatars else ""
        return f"""<div class="cm-msg {"cm-me" if is_me else "cm-other"}" id="cm-msg-{mid}" data-msg-id="{mid}">{avatar}{bwrap}{acts_html}</div>"""

    def _files_html(self, files) -> str:
        def one(f):
            inner = f"""<img src="{UI.escape(f["url"])}" alt="{UI.escape(f["name"])}" loading="lazy" style="max-width:min(100%,16rem);max-height:12rem;border-radius:.3rem">""" if f.get("image") else f"""&#x1F4C4; {UI.escape(f["name"])}"""
            return f"""<a href="{UI.escape(f.get("full") or f["url"])}" target="_blank" rel="noopener" title="{UI.escape(f["name"])}">{inner}</a>"""
        return f"""<div class="row" style="flex-wrap:wrap;gap:.3rem">{"".join(one(f) for f in files)}</div>""" if files else ""

    def _voice_html(self, sid, voice_opts=None, mic: bool = True, speaker: bool = True, mic_on=None, speaker_on=None, mic_toggle_intent: dict = None, speaker_toggle_intent: dict = None) -> str:
        """AI-agnostic Zoom-style Chat Audio Channels:
        - Mic (my audio in): Push-to-Talk hold (`cm-mic`) + Live Open Mic toggle (`cm-call`, directly opens browser mic via cmVoice.toggleCall AND optionally fires module hook `mic_toggle_intent`).
        - Audio (speaker out): Speaker output toggle (`cm-tts` / `cm-hush`, directly controls browser audio AND optionally fires module hook `speaker_toggle_intent`)."""
        cfg = UI.escape(json.dumps({"sid": sid, "intent": self.audio_intent, "branch": self.branch_id, "lvl": self.nesting_level, **{k: v for k, v in (voice_opts or {}).items() if v not in (None, "")}}))
        parts = []
        if mic:
            # Push-to-Talk hold button (always available for quick one-off speech without leaving mic open)
            parts.append(f"""<button type="button" class="cm-qbtn cm-mic" data-cm-voice="{cfg}" onpointerdown="cmVoice.hold(this, event)" onpointerup="cmVoice.release(this)" onpointerleave="cmVoice.release(this)" onpointercancel="cmVoice.release(this)" oncontextmenu="return false" title="Hold to talk (Push-to-Talk)">&#x1F399;</button>""")
            # Live Mic toggle (like Zoom mic on/off: toggles browser audio capture directly + notifies module hook if attached)
            mic_hx = f""" hx-post="/im/in" hx-swap="none" hx-vals='{UI.escape(json.dumps(mic_toggle_intent))}'""" if mic_toggle_intent else ""
            parts.append(f"""<button type="button" id="cm-mic-btn-{sid}" class="cm-qbtn cm-call cm-mic-off" data-cm-voice="{cfg}" onclick="cmVoice.toggleCall(this)"{mic_hx} title="Live microphone is OFF (click to turn on)">&#x1F507; Mic: Off</button>""")
        if speaker:
            if speaker_toggle_intent:
                s_on = bool(speaker_on)
                sv = UI.escape(json.dumps(speaker_toggle_intent))
                parts.append(f"""<button type="button" id="cm-spk-btn-{sid}" class="cm-qbtn cm-tts{' active' if s_on else ''}" hx-post="/im/in" hx-swap="none" hx-vals='{sv}' onclick="cmVoice.setMuted('{sid}', {'true' if s_on else 'false'})" title="Toggle speaker audio out: {'ON' if s_on else 'OFF'}">{'&#x1F50A; Audio' if s_on else '&#x1F507; Audio'}</button>""")
            else:
                parts.append(f"""<button type="button" class="cm-qbtn cm-hush" data-cm-sid="{sid}" onpointerdown="cmVoice.hush(this, event)" title="Toggle speaker audio out">&#x1F50A; Audio</button>""")
        if mic or speaker:
            parts.append(f"""<span class="cm-vad" id="cm-vad-{sid}"></span>""")
        return "".join(parts)

    def _footer_html(self, sid, extra_footer="", voice_opts=None, think=None, think_toggle=None, voice=None, mic=None, speaker=None, mic_on=None, speaker_on=None, mic_toggle_intent=None, speaker_toggle_intent=None):
        opts = []
        eff_think = self.think_toggle if think_toggle is None else bool(think_toggle)
        eff_voice = self.voice if voice is None else bool(voice)
        eff_mic = eff_voice if mic is None else bool(mic)
        eff_spk = eff_voice if speaker is None else bool(speaker)
        if self.stream_toggle: opts.append('<label class="cm-opt-lbl"><input type="checkbox" name="stream" value="1" checked> Stream</label>')
        if eff_think: opts.append(f"""<label class="cm-opt-lbl" title="Let the model reason before it answers">{'<input type="hidden" name="think" value="0">' if think is not None else ""}<input type="checkbox" name="think" value="1"{" checked" if think else ""}> Think</label>""")
        opts.append('<label class="cm-opt-lbl"><input type="checkbox" name="render_md" value="1" checked> Fmt</label>')
        if self.pin_enabled: opts.append(f"""<button type="button" class="cm-qbtn cm-pin-on" data-cm-pin="{sid}" title="Pin to bottom">&#x25BC;</button>""")
        opts.append(f"""<button type="button" class="cm-qbtn" onclick="var t=document.getElementById('cm-in-{sid}');if(t)cmCopyText(t.value)" title="Copy input">&#x2398;</button>""")
        if self.show_export: opts.append(f"""<button type="button" class="cm-qbtn" onclick="cmCopyConversation('{sid}')" title="Copy conversation">&#x1F4E5;</button>""")
        if eff_mic or eff_spk: opts.append(self._voice_html(sid, voice_opts, mic=eff_mic, speaker=eff_spk, mic_on=mic_on, speaker_on=speaker_on, mic_toggle_intent=mic_toggle_intent, speaker_toggle_intent=speaker_toggle_intent))
        if extra_footer: opts.append(extra_footer)
        return f"""<div class="cm-footer"><form class="cm-form" data-cm-sid="{sid}" hx-post="/im/in" hx-include="this" hx-swap="none"><input type="hidden" name="type" value="{self.intent_name}"><input type="hidden" name="branch" value="{self.branch_id}"><input type="hidden" name="lvl" value="{self.nesting_level}"><input type="hidden" name="cid" value="{sid}"><input type="hidden" name="module_intent" value="{self.namespace}"><textarea id="cm-in-{sid}" name="content" class="cm-input" placeholder="{UI.escape(self.placeholder)}" spellcheck="true"></textarea><div class="cm-opts-row">{"".join(opts)}<span class="cm-tok-hint" id="cm-tok-{sid}">~0t</span><button type="submit" class="cm-send">Send</button></div></form></div>"""

    def working_html(self, sid, stop_intent: dict = None) -> str:
        stop_btn = f"""<button class="cm-qbtn" hx-post="/im/in" hx-target="body" hx-swap="none" hx-vals='{json.dumps(stop_intent)}' style="color:#ff4444;flex-shrink:0;font-size:.75rem" title="Stop">&#x25FC; Stop</button>""" if (stop_intent and self.stop_enabled) else ""
        return f"""<div id="cm-work-{sid}" class="cm-working cm-on" hx-swap-oob="outerHTML"><span class="spin" style="flex-shrink:0">&#x25CC;</span><span style="flex:1;font-size:.7rem">Working\u2026</span>{stop_btn}</div>"""

    def working_hide_html(self, sid) -> str: return f"""<div id="cm-work-{sid}" class="cm-working" hx-swap-oob="outerHTML"></div>"""

    def _avatar_html(self, name, sprite=""):
        if sprite: return f"""<div class="cm-avatar"><img src="{UI.escape(sprite)}" alt="{UI.escape((name or "?")[0])}"></div>"""
        return f"""<div class="cm-avatar">{UI.escape((name or "?")[0].upper())}</div>"""

    async def handle_chat_form_submission(self, request, payload: dict, imr, stop_intent: dict = None):
        """Flips on the working indicator (OOB raw, no double-wrapping) and clears the input element."""
        sid, user_input = payload.get("cid") or payload.get("branch"), payload.get("content", "").strip()
        if not user_input: return imr
        imr.raw(self.working_html(sid=sid, stop_intent=stop_intent))
        if payload.get("element_id"): await push_update(request.state.user.username, element_id=payload["element_id"], props={"value": ""}, attrs={"style": "height: auto;"})
        return imr

    def stream_content_html(self, sid: str, full_content: str, thinking: str = "") -> str:
        writing = bool(full_content.strip())
        show_t = bool(thinking and self.show_thinking_stream)
        think_html = f"""<details class="cm-stream-think"{"" if writing else " open"}><summary>{"Thought first" if writing else "Thinking ..."}</summary>{UI.escape(thinking)}</details>""" if show_t else ""
        return f"""<div id="cm-stream-{sid}" hx-swap-oob="innerHTML">{think_html}<div class="status-label">{"Writing ..." if writing else "" if thinking else "Waiting for the first words ..."}</div><div class="cm-content">{md_plus_transpiler(full_content, mode=self.markdown_mode) if self.markdown else UI.escape(full_content)}</div></div>"""

    def stream_clear_html(self, sid: str) -> str: return f"""<div id="cm-stream-{sid}" hx-swap-oob="innerHTML"></div>"""

    def append_message_html(self, sid: str, message_dict: dict, viewer_name: str = "", user=None) -> str:
        vname = viewer_name or (user.username if user else "")
        uname = message_dict.get("user_name", "") or message_dict.get("persona_name", "")
        is_me = (uname == vname) if uname else (message_dict.get("role") == "user" and bool(vname))
        return f"""<div id="cm-msgs-{sid}" hx-swap-oob="beforeend">{self.render_message(message_dict, is_me=is_me, can_edit=is_me, can_delete=True)}</div>"""

    def append_system_error_html(self, sid: str, error_msg: str) -> str: return f"""<div id="cm-msgs-{sid}" hx-swap-oob="beforeend"><div class="cm-sys-error" style="color:#ff5f5f;font-size:.8rem; padding:.2rem .4rem">Error: {UI.escape(error_msg)}</div></div>"""
