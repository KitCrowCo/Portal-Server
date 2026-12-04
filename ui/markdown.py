"""ui/markdown.py - Markdown+ transpiler (standard/extended/portal), Graphviz SVG, KaTeX math stashing, zero-JS tabsets, reverse HTML->MD transpiler, and PortalEditor."""
import re, json
from pathlib import Path
from ..style import UI, STYLE_GROUPS
from .text import clean_text

# Standard emoji shortcode table (Unicode escape sequences)
_EMOJI = {
    "joy": "\U0001F602",
    "smile": "\U0001F604",
    "thumbsup": "\U0001F44D",
    "thumbsdown": "\U0001F44E",
    "heart": "\U00002764",
    "fire": "\U0001F525",
    "check": "\U00002705",
    "x": "\U0000274C",
    "warn": "\U000026A0",
    "info": "\U00002139",
    "star": "\U00002B50",
    "rocket": "\U0001F680",
    "bug": "\U0001F41B",
    "wrench": "\U0001F527",
    "lock": "\U0001F512",
    "unlock": "\U0001F513",
    "eyes": "\U0001F440",
    "wave": "\U0001F44B",
    "clap": "\U0001F44F",
    "100": "\U0001F4AF",
    "thinking": "\U0001F914",
    "tada": "\U0001F389",
    "zap": "\U000026A1",
    "memo": "\U0001F4DD",
}

_TABSET_OPEN = re.compile(r'^(#{1,6})[ \t]+(.*?)[ \t]+\{\.tabset\}[ \t]*$')
_TABSET_END = re.compile(r'^\{end\.tabset\}[ \t]*$')
_HEADER = re.compile(r'^(#{1,6})[ \t]')

def _extract_tabsets(lines: list[str]) -> tuple[list[str], list[dict]]:
    """Single pass, stack-based. Returns (lines_with_tabset_bodies_removed, tabset_records). Closes on {end.tabset}, header <= own level, or EOF."""
    stack, records, out = [], [], []
    for i, line in enumerate(lines):
        end_m = _TABSET_END.match(line)
        open_m = _TABSET_OPEN.match(line)
        hdr_m = _HEADER.match(line) and not open_m
        while stack and (end_m or (hdr_m and len(hdr_m.group(1)) <= stack[-1]["level"])):
            top = stack.pop()
            records.append({**top, "end": i, "body": lines[top["start"] + 1:i]})
            if end_m: break
        if end_m: continue
        if open_m:
            stack.append({"level": len(open_m.group(1)), "title": open_m.group(2).strip(), "start": i})
            continue
        out.append(line)
    while stack:
        top = stack.pop()
        records.append({**top, "end": len(lines), "body": lines[top["start"] + 1:]})
    return out, records

MD_BLOCK_CSS = """
.graphviz-wrapper{background:transparent;max-width:100%;overflow:auto;}
.graphviz-wrapper svg{max-width:100%;height:auto;display:block;}
.graphviz-dot-source{display:none;}
.graphviz-copy-dot{right:2.6rem !important;}
.graphviz-copy-btn,.graphviz-copy-dot{position:absolute; top:.2rem; right:.2rem; z-index:5; background:var(--bg_panel); border:var(--border-thick) solid var(--border); color:var(--text_muted); border-radius:.3rem; padding:.1rem .3rem; cursor:pointer; font-size:.7rem;}
.graphviz-copy-btn:hover,.graphviz-copy-dot:hover{color:var(--accent); border-color:var(--accent);}
.md-details{border:var(--border-thick) solid var(--border);border-radius:var(--radius);margin:.5rem 0;overflow:hidden;}
.md-details summary{cursor:pointer;padding:.4rem .6rem;font-weight:600;list-style:none;user-select:none;}
.md-details summary::-webkit-details-marker{display:none;}
.md-details summary::before { content: '\\25B6'; display: inline-block; width: 1.2em; font-size:0.8em; transition: transform 0.2s ease; }
.md-details[open] summary::before { transform: rotate(90deg); }
.md-details-body{padding:.4rem .8rem .6rem;border-top:var(--border-thick) solid var(--border);}
.md-task-done{text-decoration:line-through; opacity:.55;}
h1 { border-bottom: calc(var(--border-thick) * 2) solid var(--border); padding-bottom: 0.3rem; margin-bottom: 0.8rem; }
h2 { border-bottom: calc(var(--border-thick) * 1.5) solid var(--border); padding-bottom: 0.3rem; margin-bottom: 0.8rem; }
h3 { border-bottom: var(--border-thick) solid var(--border); padding-bottom: 0.3rem; margin-bottom: 0.8rem; }
.code-block-wrap{position:relative;}
.code-block{position:relative;white-space:pre-wrap;word-break:break-word;overflow-wrap:anywhere;}
.code-block code,.cm-readonly-block{white-space:inherit;}
.code-block.nowrap{white-space:pre;overflow-x:auto;}
.code-copy-btn{position:absolute; top:.2rem; right:.2rem; z-index:5; background:var(--bg_panel); border:var(--border-thick) solid var(--border); color:var(--text_muted); border-radius:.3rem; padding:.1rem .3rem; cursor:pointer; font-size:.7rem;}
.code-copy-btn:hover{color:var(--accent); border-color:var(--accent);}
.code-wrap-btn{position:absolute; top:.2rem; right:1.8rem; z-index:5; background:var(--bg_panel); border:var(--border-thick) solid var(--border); color:var(--text_muted); border-radius:.3rem; padding:.1rem .3rem; cursor:pointer; font-size:.7rem;}
input[type="checkbox"]:checked + span { text-decoration: line-through; opacity: 0.55; transition: opacity 0.2s; }

.md-tabset { display: flex; flex-wrap: wrap; border: var(--border-thick) solid var(--border); border-radius: var(--radius); margin: 1rem 0; background: var(--bg_panel); }
.md-tabset input[type="radio"] { display: none; }
.md-tabset .md-tab-btn { order: 1; padding: 0.6rem 1.2rem; cursor: pointer; color: var(--text_muted); font-weight: 600; white-space: nowrap; transition: color 0.2s, border-color 0.2s; border-bottom: calc(var(--border-thick) * 2) solid transparent; user-select: none; }
.md-tabset .md-tab-btn:hover { color: var(--text); }
.md-tabset input[type="radio"]:checked + .md-tab-btn { color: var(--accent); border-bottom-color: var(--accent); background: var(--bg); }
.md-tabset .md-tab-pane { order: 2; width: 100%; display: none; padding: 1rem; background: var(--bg); border-top: var(--border-thick) solid var(--border); }
.md-tabset input[type="radio"]:checked + .md-tab-btn + .md-tab-pane { display: block; }
"""

CODE_MIRROR_THEME_CSS = """
.CodeMirror{background:var(--bg);color:var(--text);font-family:var(--font-mono);}
.CodeMirror-gutters{background:var(--bg_panel);border-right:var(--border-thick) solid var(--border);}
.CodeMirror-cursor{border-left:var(--border-thick) solid var(--accent);}
.CodeMirror-selected{background:var(--accent_dim);}
.cm-s-default .cm-keyword{color:var(--accent);}
.cm-s-default .cm-comment{color:var(--text_muted);font-style:italic;}
.cm-s-default .cm-string{color:#7ecbca;}
.cm-s-default .cm-number{color:#b5cea8;}
.cm-s-default .cm-def,.cm-s-default .cm-variable-2{color:#9cdcfe;}
"""

MD_CODE_MIRROR_INIT_JS = """
(function(){
    function initBlocks(root){
        (root||document).querySelectorAll('textarea.cm-readonly-block').forEach(function(ta){
            if(ta.cm) return;
            ta.cm = CodeMirror.fromTextArea(ta, {lineNumbers:true, readOnly:true, mode:ta.dataset.mode||'text', theme:'default'});
        });
    }
    document.addEventListener('htmx:afterSwap', function(e){ initBlocks(e.detail.target); });
    initBlocks();
})();
"""

MD_LIVE_EDIT_INIT_JS = """
(function(){
    if (window.__mdLiveEdit) { window.__mdLiveEdit(); return; }
    function initLiveEdit(){
        document.querySelectorAll('.editor-shell[id]').forEach(function(shell){
            var did = shell.id.slice('editor-shell-'.length);
            var ta = shell.querySelector('#doc-textarea-'+did);
            if (!ta || ta.cm) return;
            var cm = CodeMirror.fromTextArea(ta, {lineNumbers:false, lineWrapping:!ta.classList.contains('unwrapped'), mode:'text/plain', theme:'default'});
            ta.cm = cm;
            cm.getWrapperElement().classList.add('cm-live-edit');
            MD_LIVE.attach(cm);
            cm.on('change', function(){
                if (ta.dataset.live !== '0') MD_LIVE.attach(cm);
                ta.dataset.dirty = '1';
                document.getElementById('editor-dirty-'+did).style.display = 'inline';
            });
            cm.on('blur', function(){
                if (ta.dataset.dirty !== '1') return;
                cm.save();
                htmx.trigger(ta, 'blursave');
                ta.dataset.dirty = '0';
            });
        });
    }
    window.__mdLiveEdit = initLiveEdit;
    document.addEventListener('htmx:afterSettle', function(){ initLiveEdit(); });
    document.addEventListener('im:tab-flush', function(){
        document.querySelectorAll('textarea[id^="doc-textarea-"]').forEach(function(ta){
            if (ta.cm && ta.dataset.dirty === '1') { ta.cm.save(); htmx.trigger(ta, 'blursave'); ta.dataset.dirty = '0'; }
        });
    });
})();
"""

MD_LIVE_OVERLAY_JS = r"""
window.MD_LIVE = window.MD_LIVE || (() => {
    const SPANS = [['**', 'md-strong'], ['__', 'md-strong'], ['*', 'md-em'], ['_', 'md-em'], ['`', 'md-code']];
    function closes(stream, m) { const rest = stream.string.slice(stream.pos + m.length); return rest.length > 0 && rest[0] !== ' ' && rest.indexOf(m) > 0; }
    function wordEdge(stream) { return stream.pos === 0 || /\W/.test(stream.string[stream.pos - 1]); }
    function overlay() {
        return {
            startState: function() { return { fence: false, close: '', cls: '', head: '' }; },
            token: function(stream, st) {
                if (stream.sol()) { st.close = ''; st.cls = ''; st.head = ''; }
                if (stream.sol() && stream.match('```')) { stream.skipToEnd(); st.fence = !st.fence; return 'md-marker md-code'; }
                if (st.fence) { stream.skipToEnd(); return 'md-code'; }
                if (stream.sol() && stream.match(/^#{1,6}(?=\s)/)) { st.head = ' md-heading md-h' + stream.current().length; return 'md-marker' + st.head; }
                if (st.close) {
                    if (stream.match(st.close)) { st.close = ''; st.cls = ''; return 'md-marker' + st.head; }
                    while (!stream.eol() && !stream.match(st.close, false)) stream.next();
                    return st.cls + st.head;
                }
                for (const [m, cls] of SPANS) {
                    if (stream.match(m, false) && (m[0] !== '_' || wordEdge(stream)) && closes(stream, m)) { stream.match(m); st.close = m; st.cls = cls; return 'md-marker' + st.head; }
                }
                if (stream.match(/^\[[^\]]+\]\([^)]*\)/)) return 'md-link' + st.head;
                stream.next();
                return st.head ? st.head.trim() : null;
            }
        };
    }
    function define() { if (!CodeMirror.modes['md-live']) CodeMirror.defineMode('md-live', function(config, spec) { return CodeMirror.overlayMode(CodeMirror.getMode(config, spec.backdrop || 'text/plain'), overlay()); }); }
    const _base = new WeakMap();
    function attach(cm) { if (_base.has(cm)) return; define(); const m = cm.getOption('mode') || 'text/plain'; _base.set(cm, m); cm.setOption('mode', {name: 'md-live', backdrop: m}); }
    function detach(cm) { if (!_base.has(cm)) return; cm.setOption('mode', _base.get(cm)); _base.delete(cm); }
    return { attach, detach };
})();
"""

MD_LIVE_CSS = """
.cm-md-marker{opacity:.4;}
.cm-md-heading{font-weight:700;}
.cm-md-hr{opacity:.5; letter-spacing:.2em;}
.cm-md-h1{font-size:1.7em;}
.cm-md-h2{font-size:1.4em;}
.cm-md-h3{font-size:1.2em;}
.cm-md-h4{font-size:1.1em;}
.cm-md-h5{font-size:1.02em;}
.cm-md-h6{font-size:1em;opacity:.85;}
.cm-md-strong{font-weight:700;}
.cm-md-em{font-style:italic;}
.cm-md-code{font-family:var(--font-mono); background:var(--surface); border-radius:.2rem;padding:0 .15rem;}
.cm-md-link{color:var(--accent); text-decoration:underline;}
"""

MD_LIVE_EDIT_CSS = """
.editor-main-container .cm-live-edit.CodeMirror { font-family: var(--font-main) !important; font-size: calc(var(--font-size, 1rem) * var(--editor-zoom, 1)) !important; flex: 1; width: 100%; height: 100% !important; }
.cm-live-edit .CodeMirror-line, .cm-live-edit .CodeMirror-lines { font-family: var(--font-main) !important; }
.cm-live-edit .CodeMirror-scroll { min-height: 100%; }
"""

# --- List & Graphviz Rendering ---

def _render_list_blocks(text: str, task_interactive: bool, task_counter: list) -> str:
    """Indentation-stack nested list renderer for bullets, numbered lists, and interactive checkboxes."""
    lines = text.split("\n")
    item_re = re.compile(r'^(\s*)(?:([-*+])|(\d+)\.)\s+(?:\[([ xX])\]\s+)?(.*)$')
    out, i = [], 0
    while i < len(lines):
        if not item_re.match(lines[i]):
            out.append(lines[i]); i += 1
            continue
        stack, block = [], []
        while i < len(lines):
            m = item_re.match(lines[i])
            if not m: break
            indent, num, task, content = len(m.group(1)), m.group(3), m.group(4), m.group(5)
            tag = "ol" if num else "ul"
            start = f" start={num}" if num else ""
            while stack and indent < stack[-1][0]: block.append(f"</{stack.pop()[1]}>")
            if not stack or indent > stack[-1][0]:
                stack.append((indent, tag)); block.append(f"""<{tag}{start} style="padding-left:1.5rem; margin:.4rem 0;">""")
            elif stack[-1][1] != tag:
                block.append(f"</{stack[-1][1]}>"); stack[-1] = (indent, tag); block.append(f"""<{tag}{start} style="padding-left:1.5rem; margin:.4rem 0;">""")
            if task is not None:
                checked = task.lower() == 'x'; idx = task_counter[0]; task_counter[0] += 1
                cls = ' class="md-task-done"' if checked else ""
                attrs = f"""data-task-idx="{idx}" onclick="this.dispatchEvent(new CustomEvent('md-task-toggle',{{bubbles:true,detail:{{idx:{idx}}}}}))" style='margin-right:.4rem;cursor:pointer;'""" if task_interactive else 'disabled style="margin-right:.4rem;"'
                del_btn = f"""<span onclick="event.stopPropagation();this.dispatchEvent(new CustomEvent('md-task-delete',{{bubbles:true,detail:{{idx:{idx}}}}}))" style="margin-left:.4rem;opacity:.4;cursor:pointer;font-size:.8em" title="Delete item">&#x2715;</span>""" if task_interactive else ""
                block.append(f"""<li style="list-style:none;"><input type="checkbox" {"checked " if checked else ""}{attrs}><span{cls}>{content}</span>{del_btn}</li>""")
            else:
                block.append(f"<li>{content}</li>")
            i += 1
        while stack: block.append(f"</{stack.pop()[1]}>")
        out.append("\n".join(block))
    return "\n".join(out)

def render_graphviz_block(dot_src: str, theme: dict = None) -> str:
    """Renders one DOT source string to a theme-tinted, size-constrained inline SVG with SVG/DOT copy buttons."""
    try:
        import graphviz
        text_color, muted_color = (theme or {}).get("text", "#ced4da"), (theme or {}).get("text_muted", "#6c757d")
        inject = f"""graph [bgcolor="transparent" fontcolor="{text_color}"]; node [fontcolor="{text_color}" color="{muted_color}"]; edge [color="{muted_color}" fontcolor="{muted_color}"]; """
        injected = re.sub(r'(di)?graph(\s+\w*)?\s*\{', lambda m: f"{m.group(0)}{inject}", dot_src, count=1)
        svg = graphviz.Source(injected).pipe(format="svg").decode("utf-8")
        escaped_dot = UI.escape(dot_src)
        return f"""<div class="graphviz-wrapper"><div style="position:relative;">{svg}<textarea class="graphviz-dot-source" aria-hidden="true">{escaped_dot}</textarea><button type="button" class="graphviz-copy-btn" onclick="navigator.clipboard.writeText(this.closest('.graphviz-wrapper').querySelector('svg').outerHTML)" title="Copy the picture as SVG">SVG</button><button type="button" class="graphviz-copy-dot" onclick="navigator.clipboard.writeText(this.closest('.graphviz-wrapper').querySelector('.graphviz-dot-source').value)" title="Copy the DOT source">DOT</button></div></div>"""
    except Exception:
        return f"""<pre class="code-block"><code class="lang-dot">{UI.escape(dot_src)}</code></pre>"""

# --- Markdown+ Forward Transpiler ---

def md_plus_transpiler(text: str, mode: str = "extended", fix_mojibake: bool = True, code_mirror: bool = False, task_interactive: bool = False, loose_breaks: bool = True, doc_id: str = "", enable_graphviz: bool = True, enable_latex: bool = True, theme: dict = None, **kwargs) -> str:
    """Markdown+ transpiler supporting standard (CommonMark subset), extended (portal layouts + inline HTML), and portal (interactive widgets) modes."""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if fix_mojibake: text = clean_text(text)

    _code_blocks: list[str] = []
    def _stash_block(html_str): _code_blocks.append(html_str); return f"\x00CODE{len(_code_blocks)-1}\x00"

    _DETAILS_OPEN = re.compile(r'^:::details[ \t]*(.*)$')
    _DETAILS_CLOSE = re.compile(r'^:::[ \t]*$')

    def _extract_details(lines: list) -> list:
        out, stack = [], []
        for line in lines:
            om, cm_ = _DETAILS_OPEN.match(line), _DETAILS_CLOSE.match(line)
            if om and not cm_:
                stack.append({"title": om.group(1).strip() or "Details", "body": []})
                continue
            if cm_ and stack:
                block = stack.pop()
                rendered = md_plus_transpiler("\n".join(block["body"]), mode=mode, fix_mojibake=False, code_mirror=code_mirror, loose_breaks=loose_breaks, enable_graphviz=enable_graphviz, enable_latex=enable_latex, theme=theme, **kwargs)
                token = _stash_block(f"""<details class="md-details"><summary>{UI.escape(block["title"])}</summary><div class="md-details-body">{rendered}</div></details>""")
                (stack[-1]["body"] if stack else out).append(token)
                continue
            (stack[-1]["body"] if stack else out).append(line)
        for leftover in stack: out.extend([f":::details {leftover['title']}"] + leftover["body"])
        return out

    text = "\n".join(_extract_details(text.split("\n")))

    # Server-side Tabset Compiler (Zero JS, deepest level first)
    tabset_counter = [0]
    doc_prefix = doc_id if doc_id else "static"
    _tabset_end_re = re.compile(r'^\{end\.tabset\}[ \t]*\n?', re.M)
    for level in range(5, 0, -1):
        hashes = '#' * level
        marker_re = re.compile(rf'^{hashes}[ \t]+(.*?)[ \t]+\{{\.tabset\}}[ \t]*$\n?', re.M)
        boundary_re = re.compile(rf'^(?:#{{1,{level}}}[ \t]|\{{end\.tabset\}}[ \t]*$)', re.M)
        out, pos = [], 0
        for m in marker_re.finditer(text):
            if m.start() < pos: continue
            out.append(text[pos:m.start()])
            body_start = m.end()
            b = boundary_re.search(text, body_start)
            body_end = b.start() if b else len(text)
            inner_content = text[body_start:body_end]
            child_hashes = '#' * (level + 1)
            parts = re.split(rf'^{child_hashes}[ \t]+(.+)$', inner_content, flags=re.M)
            if len(parts) < 3:
                out.append(f"{hashes} {m.group(1).strip()}\n")
                out.append(inner_content)
                pos = b.end() if (b and _tabset_end_re.match(text, b.start())) else body_end
                continue
            t_idx = tabset_counter[0]; tabset_counter[0] += 1
            html_parts = ['<div class="md-tabset">']
            for child_idx, i in enumerate(range(1, len(parts), 2)):
                title_str, body_str = parts[i].strip(), parts[i + 1]
                rendered_body = md_plus_transpiler(body_str, mode=mode, fix_mojibake=False, code_mirror=code_mirror, loose_breaks=loose_breaks, enable_graphviz=enable_graphviz, enable_latex=enable_latex, theme=theme, **kwargs)
                tab_id, group_name = f"tab-{doc_prefix}-{t_idx}-{child_idx}", f"tabset-{doc_prefix}-{t_idx}"
                clean_title = re.sub(r'\{[#\.][\w-]+\}', '', title_str).strip()
                html_parts.append(f"""<input type="radio" id="{tab_id}" name="{group_name}"{" checked" if child_idx == 0 else ""}>""")
                html_parts.append(f"""<label class="md-tab-btn" for="{tab_id}">{clean_title}</label>""")
                html_parts.append(f"""<div class="md-tab-pane">{rendered_body}</div>""")
            html_parts.append('</div>')
            out.append(_stash_block("\n".join(html_parts)))
            pos = b.end() if (b and _tabset_end_re.match(text, b.start())) else body_end
        out.append(text[pos:])
        text = "".join(out)

    if enable_graphviz: text = re.sub(r'```dot\n(.*?)\n```', lambda m: _stash_block(render_graphviz_block(m.group(1), theme)), text, flags=re.S)

    def _stash_fenced(m):
        lang, code = m.group(1).strip(), m.group(2)
        copy_btn = """<button type="button" class="code-copy-btn" onclick="navigator.clipboard.writeText(this.closest('.code-block,.code-block-wrap').querySelector('code,textarea').textContent||this.closest('.code-block,.code-block-wrap').querySelector('code,textarea').value||'')" title="Copy code">&#x2398;</button>"""
        wrap_btn = """<button type="button" class="code-wrap-btn" onclick="this.closest('.code-block').classList.toggle('nowrap')" title="Toggle word wrap">&#x21AA;</button>"""
        if code_mirror and lang:
            block = f"""<div class="code-block-wrap">{copy_btn}<textarea class="cm-readonly-block" data-mode="{lang}" readonly>{UI.escape(code)}</textarea></div>"""
        else:
            label = f"""<span style="font-size:.65rem;color:var(--text_muted);padding:.2rem .5rem;">{lang}</span>""" if lang else ""
            block = f"""<pre class="code-block">{copy_btn}{wrap_btn}{label}<code class="lang-{lang}">{UI.escape(code)}</code></pre>"""
        return _stash_block(block)
    if enable_latex: text = re.sub(r'```(?:math|latex|tex)\n(.*?)```', lambda m: _stash_block(f"""<div class="md-math" data-display="1">{UI.escape(m.group(1).strip())}</div>"""), text, flags=re.S)
    text = re.sub(r'```(\w*)\n(.*?)```', _stash_fenced, text, flags=re.S)

    def _stash_inline(m): return _stash_block(f"""<code class="inline-code">{UI.escape(m.group(1))}</code>""")
    text = re.sub(r'`([^`\n]+)`', _stash_inline, text)

    _latex_blocks: list[str] = []
    def _stash_latex(m, display):
        _latex_blocks.append(f"""<span class="md-math" data-display="{int(display)}"{' style="display:block"' if display else ""}>{UI.escape(m.group(1).strip())}</span>""")
        return f"\x00LATEX{len(_latex_blocks)-1}\x00"
    if enable_latex:
        text = re.sub(r'\$\$(.+?)\$\$', lambda m: _stash_latex(m, True), text, flags=re.S)
        text = re.sub(r'\\\[(.+?)\\\]', lambda m: _stash_latex(m, True), text, flags=re.S)
        text = re.sub(r'\\\((.+?)\\\)', lambda m: _stash_latex(m, False), text, flags=re.S)
        text = re.sub(r'(?<![\$\w])\$(?=\S)([^\$\n]+?)(?<=\S)\$(?![\$\w])', lambda m: _stash_latex(m, False), text)

    _escapes: list[str] = []
    def _stash_escape(m):
        _escapes.append(UI.escape(m.group(1)))
        return f"\x00ESC{len(_escapes)-1}\x00"
    text = re.sub(r'\\([\\`*_{}\[\]()#+\-.!~^=|])', _stash_escape, text)

    _decorators: list[tuple[str, list[str]]] = []
    def _stash_decorator(m):
        _decorators.append((m.group(1), [c.lstrip(".") for c in m.group(2).split()]))
        return f"\x00DECOR{len(_decorators)-1}\x00"
    text = re.sub(r'<!--\s*\{([a-zA-Z][\w-]*)\s*:\s*((?:\.[\w-]+\s*)+)\}\s*-->', _stash_decorator, text)

    if kwargs.get("post_escape_fn"): text = kwargs.get("post_escape_fn")(text)

    _html_tags: list[str] = []
    if mode == "standard":
        text = UI.escape(text)
    else:
        def _stash_html(m):
            _html_tags.append(m.group(0))
            return f"\x00HTML{len(_html_tags)-1}\x00"
        text = re.sub(r'<([a-zA-Z][a-zA-Z0-9]*)\b[^>]*>.*?</\1>', _stash_html, text, flags=re.S)
        text = re.sub(r'<[a-zA-Z][^>]*/?>', _stash_html, text)
        text = re.sub(r'</[a-zA-Z]+>', _stash_html, text)
        parts = re.split(r'(\x00HTML\d+\x00)', text)
        text = "".join(UI.escape(p) if not p.startswith('\x00HTML') else p for p in parts)

    if mode in ("extended", "portal"):
        def _apply_style_group(m): return f"""style='{STYLE_GROUPS.get(m.group(1), "")}'"""
        text = re.sub(r'\(\(@(.*?)\)\)', _apply_style_group, text)
        text = re.sub(r'\(\(glass\)\)', '<div class="glass" style="padding:1.5rem; margin-bottom:1rem;">', text)
        text = re.sub(r'\(\(row\)\)', '<div style="display:flex; gap:1rem; flex-wrap:wrap; align-items:center;">', text)
        text = re.sub(r'\(\(col\)\)', '<div style="display:flex; flex-direction:column; gap:0.5rem;">', text)
        text = re.sub(r'\(\(grid:\s*(\d+)\)\)', r'<div style="display:grid; grid-template-columns:repeat(\1,1fr); gap:1rem;">', text)
        text = re.sub(r'\(\(\)\)', '</div>', text)

    for n in range(6, 0, -1):
        hashes = '#' * n
        text = re.sub(rf'^{hashes}\s+(.+)$', rf'<h{n}>\1</h{n}>', text, flags=re.M)

    def _blockquote_run(m):
        inner = re.sub(r'^&gt;\s?', '', m.group(0), flags=re.M)
        return f"""<blockquote style="border-left:.3rem solid var(--accent); padding:.3rem .8rem; margin:.5rem 0; color:var(--text_muted);">{inner}</blockquote>"""
    text = re.sub(r'(?:^&gt;.*$\n?)+', _blockquote_run, text, flags=re.M)
    text = re.sub(r'^(?:---|\*\*\*|___)\s*$', r'<hr style="border:0; border-top:0.15rem solid var(--text_muted); opacity:.6; margin:1rem 0;">', text, flags=re.M)

    def _gfm_table(m):
        raw = m.group(0).strip()
        lines = [l.strip() for l in raw.splitlines() if l.strip()]
        if len(lines) < 2: return raw
        headers = [c.strip() for c in lines[0].strip('|').split('|')]
        rows = [[c.strip() for c in line.strip('|').split('|')] for line in lines[2:]]
        th = "".join(f"""<th style="padding:.32rem .6rem; border-bottom:var(--border-thick) solid var(--border); text-align:left;">{h}</th>""" for h in headers)
        tbody = "".join("<tr>" + "".join(f"""<td style="padding:.28rem .6rem; border-bottom:var(--border-thick) solid var(--border);">{c}</td>""" for c in row) + "</tr>" for row in rows)
        return f"""<div style="overflow-x:auto;"><table style="width:100%; border-collapse:collapse; font-size:.85rem;"><thead><tr>{th}</tr></thead><tbody>{tbody}</tbody></table></div>"""
    text = re.sub(r'(?:^\|.+\|.*$\n?){2,}', _gfm_table, text, flags=re.M)

    footnotes: dict[str, str] = {}
    def _collect_footnote(m):
        footnotes[m.group(1)] = m.group(2).strip()
        return ""
    text = re.sub(r'^\[\^([\w-]+)\]:\s*(.+)$', _collect_footnote, text, flags=re.M)
    fn_counter = [0]
    def _footnote_ref(m):
        key = m.group(1); fn_counter[0] += 1
        return f"""<sup><a id="fnref-{key}" href="#fn-{key}" title="{UI.escape(footnotes.get(key, key))}" style="color:var(--accent);">[{fn_counter[0]}]</a></sup>"""
    text = re.sub(r'\[\^([\w-]+)\]', _footnote_ref, text)
    text = re.sub(r'^([^\n:][^\n]*)\n:\s+(.+)$', r'<dl><dt style="font-weight:600;">\1</dt><dd style="margin-left:1.5rem;color:var(--text_muted);">\2</dd></dl>', text, flags=re.M)

    _task_idx = [0]
    text = _render_list_blocks(text, task_interactive, _task_idx)
    text = re.sub(r'\*\*\*(.*?)\*\*\*', r'<strong><em>\1</em></strong>', text)
    text = re.sub(r'\*\*(.*?)\*\*', r'<strong>\1</strong>', text)
    text = re.sub(r'__(.*?)__', r'<strong>\1</strong>', text)
    text = re.sub(r'\*([^\*\n]+?)\*', r'<em>\1</em>', text)
    text = re.sub(r'_([^_\n]+?)_', r'<em>\1</em>', text)
    text = re.sub(r'~~(.*?)~~', r'<del>\1</del>', text)
    text = re.sub(r'==(.*?)==', r'<mark style="background:var(--accent_dim);color:var(--accent);padding:0 .15rem;border-radius:0.2rem;">\1</mark>', text)
    text = re.sub(r'\{color\((\d{1,3}),\s*(\d{1,3}),\s*(\d{1,3})(?:,\s*([\d.]+))?\)\}(.*?)\{\\color\}', lambda m: f"""<span style="color:rgba({m.group(1)},{m.group(2)},{m.group(3)},{m.group(4) or "1"})">{m.group(5)}</span>""", text)
    text = re.sub(r'\^([^\^\n]+?)\^', r'<sup>\1</sup>', text)
    text = re.sub(r'(?<!~)~([^~\n]+?)~(?!~)', r'<sub>\1</sub>', text)
    text = re.sub(r'!\[([^\]]*)\]\(([^)]+)\)', r'<img src="\2" alt="\1" style="max-width:100%;border-radius:var(--radius);">', text)
    text = re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'<a href="\2" style="color:var(--accent);">\1</a>', text)

    text = re.sub(r':([a-z0-9_]+):', lambda m: _EMOJI.get(m.group(1), m.group(0)), text)
    text = text.replace(':check:', '&#9989;').replace(':warn:', '&#9888;')

    if mode == "portal":
        text = re.sub(r'\[\[Pick:\s*(.*?)\s*\|\s*(.*?)\]\]', lambda m: UI.dropdown(m.group(1), m.group(2)), text)
        text = re.sub(r'\[\[Input:\s*(.*?)\s*\|\s*(.*?)\]\]', lambda m: UI.text_input(m.group(1), m.group(2)), text)
        def _btn(m):
            p = [x.strip() for x in m.group(1).split('|')]
            return UI.button(p[0], p[1] if len(p) > 1 else "#", p[2] if len(p) > 2 else "#content")
        text = re.sub(r'\[\[Action:\s*(.*?)\]\]', _btn, text)
        text = re.sub(r'\[\[Plot:\s*(.*?)\s*\|\s*(.*?)\]\]', lambda m: UI.plot(m.group(1), m.group(2)), text)
        text = re.sub(r'\[\[Chat:\s*(.*?)\]\]', lambda m: f"""<div id="chat-window" hx-get="/api/chat/{m.group(1)}" hx-trigger="every 2s" class="glass" style="height:40rem;overflow-y:auto;padding:1rem;display:flex;flex-direction:column-reverse;gap:.5rem;">Loading...</div>""", text)

    _BLOCK_TAGS = re.compile(r'^<(?:h[1-6]|ul|ol|li|dl|dt|dd|table|blockquote|pre|hr|div|p)', re.I)
    _CODE_TOKEN = re.compile(r'^\x00CODE\d+\x00$')
    sep_pattern = r'\n+' if loose_breaks else r'\n{2,}'
    out_parts = []
    for para in re.split(sep_pattern, text):
        para = para.strip()
        if not para: continue
        if _BLOCK_TAGS.match(para) or para.startswith('\x00HTML') or _CODE_TOKEN.match(para):
            out_parts.append(para)
        else:
            inner = para if loose_breaks else para.replace('\n', '<br>\n')
            out_parts.append(f"""<p style="margin:.4rem 0;">{inner}</p>""")
    text = "\n".join(out_parts)

    if footnotes:
        items = "".join(f"""<li id="fn-{k}" style="font-size:.8rem;color:var(--text_muted);">{v} <a href="#fnref-{k}" style="color:var(--accent);">&#x21A9;</a></li>""" for k, v in footnotes.items())
        text += f"""<hr style="margin-top:1.5rem;border-color:var(--border);"><ol style="padding-left:1.5rem;">{items}</ol>"""

    if mode != "standard":
        for i, tag in enumerate(_html_tags): text = text.replace(f"\x00HTML{i}\x00", tag)
    for i, block in enumerate(_code_blocks): text = text.replace(f"\x00CODE{i}\x00", block)
    for i, lx in enumerate(_latex_blocks): text = text.replace(f"\x00LATEX{i}\x00", lx)
    for i, esc in enumerate(_escapes): text = text.replace(f"\x00ESC{i}\x00", esc)

    for idx, (tag, classes) in enumerate(_decorators):
        token = f"\x00DECOR{idx}\x00"
        tpos = text.find(token)
        if tpos == -1: continue
        last_match = None
        for om in re.finditer(rf'(<{tag}\b)([^>]*)(>)', text, 0, tpos): last_match = om
        if last_match:
            cls_str = " ".join(classes)
            attrs = last_match.group(2)
            attrs = re.sub(r'class="([^"]*)"', lambda cm: f"""class="{cm.group(1)} {cls_str}" """, attrs, count=1) if 'class="' in attrs else f""" class="{cls_str}"{attrs}"""
            text = text[:last_match.start()] + last_match.group(1) + attrs + last_match.group(3) + text[last_match.end():]
            tpos = text.find(token)
        text = text[:tpos] + text[tpos + len(token):]
    return re.sub(r'<p[^>]*>\s*</p>', '', text)

# --- HTML -> Markdown Reverse Transpiler ---

def html_to_md(html: str, mode: str = "extended", **kwargs) -> str:
    """Convert HTML back to Markdown + optional portal extensions."""
    t = html
    for n in range(6, 0, -1): t = re.sub(rf'<h{n}(?:\s+id="([\w-]+)")?[^>]*>(.*?)</h{n}>', lambda m, _n=n: f'{"#"*_n} {m.group(2)}' + (f' {{#{m.group(1)}}}' if m.group(1) else ''), t, flags=re.S | re.I)
    t = re.sub(r'<blockquote[^>]*>(.*?)</blockquote>', lambda m: "\n".join(f"> {line}" for line in m.group(1).splitlines()), t, flags=re.S | re.I)
    t = re.sub(r'<hr[^>]*/?>', '---', t, flags=re.I)
    t = re.sub(r'<pre[^>]*>(?:<span[^>]*>[^<]*</span>)?<code(?:\s+class="lang-(\w+)")?[^>]*>(.*?)</code></pre>', lambda m: f'```{m.group(1) or ""}\n{m.group(2)}\n```', t, flags=re.S | re.I)
    t = re.sub(r'<code[^>]*>(.*?)</code>', r'`\1`', t, flags=re.S | re.I)

    def _table_to_md(m):
        raw = m.group(0)
        ths = re.findall(r'<th[^>]*>(.*?)</th>', raw, re.S | re.I)
        rows = re.findall(r'<tr>(.*?)</tr>', raw, re.S | re.I)
        if not ths: return raw
        header, sep = '| ' + ' | '.join(ths) + ' |', '| ' + ' | '.join(['---'] * len(ths)) + ' |'
        body_rows = ['| ' + ' | '.join(cells) + ' |' for row in rows[1:] if (cells := re.findall(r'<td[^>]*>(.*?)</td>', row, re.S | re.I))]
        return '\n'.join([header, sep] + body_rows)
    t = re.sub(r'<table[^>]*>.*?</table>', _table_to_md, t, flags=re.S | re.I)

    t = re.sub(r'<li[^>]*><input[^>]+checked[^>]*/>(.*?)</li>', r'- [x] \1', t, flags=re.S | re.I)
    t = re.sub(r'<li[^>]*><input[^>]+/>(.*?)</li>', r'- [ ] \1', t, flags=re.S | re.I)
    t = re.sub(r'<ul[^>]*>(.*?)</ul>', lambda m: m.group(1), t, flags=re.S | re.I)
    t = re.sub(r'<ol[^>]*>(.*?)</ol>', lambda m: m.group(1), t, flags=re.S | re.I)
    t = re.sub(r'<li[^>]*>(.*?)</li>', r'- \1', t, flags=re.S | re.I)
    t = re.sub(r'<dl[^>]*>.*?<dt[^>]*>(.*?)</dt>.*?<dd[^>]*>(.*?)</dd>.*?</dl>', r'\1\n: \2', t, flags=re.S | re.I)
    t = re.sub(r'<blockquote[^>]*>(.*?)</blockquote>', lambda m: "\n".join(f"> {l}" for l in m.group(1).strip().splitlines()), t, flags=re.S | re.I)
    t = re.sub(r'<p[^>]*>(.*?)</p>', r'\1\n', t, flags=re.S | re.I)
    t = re.sub(r'<br\s*/?>', '\n', t, flags=re.I)

    t = re.sub(r'<strong><em>(.*?)</em></strong>', r'***\1***', t, flags=re.S | re.I)
    t = re.sub(r'<strong>(.*?)</strong>', r'**\1**', t, flags=re.S | re.I)
    t = re.sub(r'<em>(.*?)</em>', r'*\1*', t, flags=re.S | re.I)
    t = re.sub(r'<del>(.*?)</del>', r'~~\1~~', t, flags=re.S | re.I)
    t = re.sub(r'<mark[^>]*>(.*?)</mark>', r'==\1==', t, flags=re.S | re.I)
    t = re.sub(r'<sup>(.*?)</sup>', r'^\1^', t, flags=re.S | re.I)
    t = re.sub(r'<sub>(.*?)</sub>', r'~\1~', t, flags=re.S | re.I)
    t = re.sub(r'<img[^>]+src="([^"]+)"[^>]+alt="([^"]*)"[^>]*/?>', r'![\2](\1)', t, flags=re.I)
    t = re.sub(r'<a(?:\s+id="[^"]*")?\s+href="([^"]+)"[^>]*>(.*?)</a>', r'[\2](\1)', t, flags=re.S | re.I)
    t = re.sub(r'<sup><a[^>]+href="#fn-([\w-]+)"[^>]*>\[\d+\]</a></sup>', r'[^\1]', t, flags=re.I)

    if mode in ("extended", "portal"):
        t = re.sub(r'<div class="glass"[^>]*>', '((glass))', t, flags=re.I)
        t = re.sub(r'<div style="display:flex[^"]*gap[^"]*flex-wrap[^"]*">', '((row))', t, flags=re.I)
        t = re.sub(r'<div style="display:flex[^"]*flex-direction:column[^"]*">', '((col))', t, flags=re.I)
        t = re.sub(r'<div style="display:grid[^"]*repeat\((\d+)[^"]*">', r'((grid: \1))', t, flags=re.I)
        t = re.sub(r'</div>\s*(?=\(\(|\[\[|#|\*|$)', '(())\n', t, flags=re.M)

    if mode == "portal":
        t = re.sub(r'<select[^>]+name="([^"]+)"[^>]*>(.*?)</select>', lambda m: f'[[Pick: {m.group(1)} | ' + ', '.join(re.findall(r'<option[^>]*>([^<]+)</option>', m.group(2))) + ']]', t, flags=re.S | re.I)
        t = re.sub(r'<input[^>]+type="(?:text|number)"[^>]+name="([^"]+)"[^>]+placeholder="([^"]*)"[^>]*/?>', r'[[Input: \1 | \2]]', t, flags=re.I)
        t = re.sub(r'<button[^>]+hx-get="([^"]+)"[^>]+hx-target="([^"]+)"[^>]*>(.*?)</button>', r'[[Action: \3 | \1 | \2]]', t, flags=re.S | re.I)

    t = re.sub(r'</?(?:div|span|section|article|header|footer|main|nav|aside|figure|figcaption)(?:\s[^>]*)?>', '', t, flags=re.I)
    t = t.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"').replace('&#39;', "'")
    return re.sub(r'\n{3,}', '\n\n', t).strip()

# --- Portal Text/Markdown Editor ---

PORTAL_EDITOR_JS = """
function peInsert(did, before, after, placeholder) {
    var ta = document.getElementById('doc-textarea-'+did); if (!ta) return;
    var s = ta.selectionStart, e = ta.selectionEnd;
    var sel = ta.value.slice(s,e) || placeholder;
    var text = before + sel + after;
    ta.value = ta.value.slice(0,s) + text + ta.value.slice(e);
    ta.selectionStart = s + before.length; ta.selectionEnd = s + before.length + sel.length;
    ta.focus(); ta.dispatchEvent(new Event('input', {bubbles:true})); ta.dispatchEvent(new KeyboardEvent('keyup', {bubbles:true}));
}
function peKeydown(e, did) {
    if ((e.ctrlKey||e.metaKey) && e.key === 's') { e.preventDefault(); var b=document.getElementById('editor-save-btn-'+did); if(b) b.click(); return; }
    if (e.key === 'Tab') {
        e.preventDefault();
        var ta = document.getElementById('doc-textarea-'+did);
        if (e.shiftKey) peOutdent(did);
        else if (ta && ta.selectionStart === ta.selectionEnd) peIndentLine(did);
        else peIndentSelection(did);
        return;
    }
    peAutoIndent(e, did);
}
function peIndentSelection(did) {
    var ta = document.getElementById('doc-textarea-'+did); if (!ta) return;
    var s = ta.selectionStart, en = ta.selectionEnd;
    ta.value = ta.value.slice(0,s) + '    ' + ta.value.slice(en);
    ta.selectionStart = ta.selectionEnd = s + 4;
    ta.dispatchEvent(new Event('input', {bubbles:true})); ta.dispatchEvent(new KeyboardEvent('keyup', {bubbles:true}));
}
function peIndentLine(did) {
    var ta = document.getElementById('doc-textarea-'+did); if (!ta) return;
    var s = ta.selectionStart, lineStart = ta.value.lastIndexOf('\\n', s-1) + 1;
    ta.value = ta.value.slice(0, lineStart) + '    ' + ta.value.slice(lineStart);
    ta.selectionStart = ta.selectionEnd = s + 4;
    ta.dispatchEvent(new Event('input', {bubbles:true})); ta.dispatchEvent(new KeyboardEvent('keyup', {bubbles:true}));
}
function peOutdent(did) {
    var ta = document.getElementById('doc-textarea-'+did); if (!ta) return;
    var s = ta.selectionStart, lineStart = ta.value.lastIndexOf('\\n', s-1) + 1;
    var line = ta.value.slice(lineStart);
    var m = line.match(/^( {1,4}|\\t)/);
    if (!m) return;
    var cut = m[0].length;
    ta.value = ta.value.slice(0, lineStart) + ta.value.slice(lineStart + cut);
    ta.selectionStart = ta.selectionEnd = Math.max(lineStart, s - cut);
    ta.dispatchEvent(new Event('input', {bubbles:true})); ta.dispatchEvent(new KeyboardEvent('keyup', {bubbles:true}));
}
function peAutoIndent(e, did) {
    if (e.key !== 'Enter') return;
    var ta = e.target, pos = ta.selectionStart;
    var lineStart = ta.value.lastIndexOf('\\n', pos-1) + 1;
    var line = ta.value.slice(lineStart, pos);
    var m = line.match(/^(\\s*)([-*]\\s\\[[ x]\\]\\s|[-*]\\s|\\d+\\.\\s)/);
    if (!m) return;
    e.preventDefault();
    var indent = m[1], marker = m[2];
    if (/^\\d+\\.\\s/.test(marker)) marker = (parseInt(marker)+1) + '. ';
    else if (/\\[[ x]\\]/.test(marker)) marker = marker.replace('[x]','[ ]');
    var insert = '\\n' + indent + marker;
    ta.value = ta.value.slice(0,pos) + insert + ta.value.slice(pos);
    ta.selectionStart = ta.selectionEnd = pos + insert.length;
    ta.dispatchEvent(new Event('input', {bubbles:true})); ta.dispatchEvent(new KeyboardEvent('keyup', {bubbles:true}));
}
function peDownload(did, filename) {
    var ta = document.getElementById('doc-textarea-'+did);
    var content = ta ? ta.value : ((document.getElementById('editor-preview-'+did)||{}).innerText || '');
    var blob = new Blob([content], {type:'text/plain'});
    var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = filename || 'document.txt'; a.click();
    URL.revokeObjectURL(a.href);
}
function pePrint(did) {
    var prev = document.getElementById('editor-preview-'+did);
    var titleEl = document.getElementById('doc-title-'+did);
    var docTitle = titleEl ? titleEl.value : 'Document';
    var html = prev ? prev.innerHTML : ((document.getElementById('doc-textarea-'+did)||{}).value || '');
    var w = window.open('', '_blank');
    var titleNode = w.document.createElement('title');
    titleNode.textContent = docTitle;
    w.document.head.appendChild(titleNode);
    w.document.body.innerHTML = html;
    w.focus();
    w.print();
}
window.addEventListener('beforeunload', function(e) {
    if (document.querySelector('.editor-dirty-dot[style*="inline"]')) { e.preventDefault(); e.returnValue = ''; }
});
""" + MD_LIVE_OVERLAY_JS + MD_LIVE_EDIT_INIT_JS

class PortalEditor:
    CSS = """
    .editor-shell{display:flex; flex-direction:column; height:100%; width:100%; max-width:70rem; margin:0 auto; overflow:hidden; position:relative; background:var(--surface); box-sizing:border-box; transition: max-width 0.2s ease;}
    .editor-shell.wide-layout{max-width:140rem;}
    .editor-toolbar{display:flex; align-items:center; gap:0.5rem; padding:0.4rem 0.6rem; border-bottom:var(--border-thick) solid var(--border); background:var(--bg_panel); backdrop-filter:blur(var(--blur)); -webkit-backdrop-filter:blur(var(--blur)); flex-shrink:0; overflow-x:auto; scrollbar-width:none;}
    .editor-toolbar::-webkit-scrollbar{display:none;}
    .toolbar-group{display:flex; align-items:center; gap:0.3rem; flex-shrink:0;}
    .doc-title-input{flex:1; min-width:8rem; background:transparent; border:none; border-bottom:var(--border-thick) solid transparent; color:var(--text); padding:0.2rem 0.4rem; font-family:var(--font-main); font-size:1rem; font-weight:600; outline:none;}
    .doc-title-input:focus{border-bottom-color:var(--accent);}
    .editor-dirty-dot{color:#ffaa44;font-size:.7rem;flex-shrink:0;}
    .editor-content-wrapper{flex:1; min-height:0; display:flex; flex-direction:column; overflow:hidden; background:var(--bg);}
    .editor-main-container{display:flex; flex:1; min-height:0; overflow:hidden; width:100%;}
    .doc-textarea{flex:1; width:100%; height:100%; background:var(--bg); color:var(--text); border:none; padding:1.2rem; font-family:var(--font-main); line-height:1.7; resize:none; outline:none; box-sizing:border-box; overflow-y:auto;}
    .doc-textarea.wrapped{white-space:pre-wrap; word-break:break-word;}
    .doc-textarea.unwrapped{white-space:pre; overflow-x:auto;}
    .editor-scroll-area{flex:1; overflow-y:auto; padding:1.2rem; min-height:0; background:var(--bg); color:var(--text);}
    .editor-info-popup{position:absolute; right:0.6rem; top:3rem; z-index:200; max-width:20rem;}
    .editor-bottombar{border-top:var(--border-thick) solid var(--border); padding:.3rem .5rem; gap:.3rem; flex-wrap:wrap; align-items:center; background:var(--bg_panel); flex-shrink:0;}
    .search-input-field{background:var(--surface); color:var(--text); border:var(--border-thick) solid var(--border); border-radius:calc(var(--radius)/2); padding:0.3rem 0.5rem; font-family:inherit; outline:none;}
    .search-input-field:focus{border-color:var(--accent);}
    """ + MD_BLOCK_CSS + CODE_MIRROR_THEME_CSS + MD_LIVE_CSS + MD_LIVE_EDIT_CSS

    def __init__(self, base_url: str, autosave_delay: str = "2000ms", enable_ai: bool = False, enable_graphviz: bool = True, IM = None, intent_prefix: str = "portal", nesting_level: int = 1, file_manager = None, get_tab = None, theme: dict = None, render_kwargs_fn = None):
        self.base_url, self.autosave_delay, self.enable_ai, self.enable_graphviz = base_url.rstrip("/"), autosave_delay, enable_ai, enable_graphviz
        self.IM, self.intent_prefix, self.nesting_level, self.fm, self.get_tab = IM, intent_prefix, nesting_level, file_manager, get_tab
        self.theme, self.render_kwargs_fn = theme or {}, render_kwargs_fn or (lambda: {})
        if self.IM:
            p = self.intent_prefix
            for k, fn in (("save", self._im_save), ("settings", self._im_settings), ("preview", self._im_preview), ("rename", self._im_rename), ("search_form", self._im_search_form), ("search_action", self._im_search_action), ("info", self._im_info), ("clean", self._im_clean), ("toggle_task", self._im_toggle_task), ("delete_task", self._im_delete_task)):
                self.IM.scripts[f"{p}_{k}"] = [fn]

    def _settings(self, doc: dict, settings = None) -> dict:
        s = {**(doc.get("settings") or {}), **(settings or {})}
        _to_bool = lambda v: v.lower() in ("true", "1", "on") if isinstance(v, str) else bool(v)
        return {"view": str(s.get("view", "edit")), "font": str(s.get("font", "Bitter")), "wrap": _to_bool(s.get("wrap", True)), "zoom": max(0.6, min(float(s.get("zoom", 1.0)), 2.0)), "border": _to_bool(s.get("border", False)), "interactive": _to_bool(s.get("interactive", True)), "live": _to_bool(s.get("live", True))}

    def _get_action_url(self, action_name: str, did: str) -> tuple[str, str]:
        if self.IM: return "/im/in", f"""hx-vals='{{"type":"{self.intent_prefix}_{action_name}", "branch":"{did}", "lvl":{self.nesting_level}}}'"""
        return f"{self.base_url}/doc/{action_name}/{did}", ""

    def _action_payload(self, did: str, action: str) -> str: return json.dumps({"type": f"{self.intent_prefix}_{action}", "branch": did, "lvl": self.nesting_level}) if self.IM else "{}"

    def _settings_btn(self, did: str, icon: str, title: str, patch: dict, active: bool = False) -> str:
        url, vals = self._get_action_url("settings", did)
        extra = "".join(f', "{k}":{json.dumps(v)}' for k, v in patch.items())
        vals = vals.replace('}', f'{extra}}}') if self.IM else f"hx-vals='{json.dumps(patch)}'"
        return f"""<button type="button" class="btn-icon {"active" if active else ""}" title="{title}" hx-post="{url}" {vals} hx-include="#doc-textarea-{did}" hx-target="#editor-shell-{did}" hx-swap="outerHTML">{icon}</button>"""

    def render_shell(self, doc: dict, settings = None, include_css: bool = True) -> str:
        did, s = doc["id"], self._settings(doc, settings)
        style_tag = f"<style>{self.CSS}</style>" if include_css else ""
        layout_class = "wide-layout" if s["view"] == "split" else ""
        border_style = f"""--editor-zoom:{s["zoom"]};{"border:var(--border-thick) solid var(--border);" if s["border"] else ""}"""
        payload = self._action_payload(did, "toggle_task")
        del_payload = self._action_payload(did, "delete_task")
        toggle_url, _ = self._get_action_url("toggle_task", did)
        del_url, _ = self._get_action_url("delete_task", did)
        listener_js = f"""<script>(function(){{var el=document.getElementById('editor-shell-{did}');if(el&&!el.dataset.mdTaskBound){{el.dataset.mdTaskBound='1';el.addEventListener('md-task-toggle',function(e){{var v=Object.assign({{}},{payload},{{idx:e.detail.idx}});htmx.ajax('POST','{toggle_url}',{{target:'#editor-preview-{did}',swap:'innerHTML',values:v}});}});el.addEventListener('md-task-delete',function(e){{var v=Object.assign({{}},{del_payload},{{idx:e.detail.idx}});htmx.ajax('POST','{del_url}',{{target:'#editor-preview-{did}',swap:'innerHTML',values:v}});}});}}}})();</script>"""
        return f"""{style_tag}<div id="editor-shell-{did}" class="editor-shell {layout_class}" style="{border_style}">{self.toolbar_html(doc, s)}<div id="editor-info-popup-{did}" class="editor-info-popup"></div><div id="editor-help-{did}" class="editor-info-popup" style="display:none">{self.help_html()}</div><div id="editor-search-{did}" style="flex-shrink:0;"></div><div class="editor-content-wrapper">{self.content_html(doc, s)}</div>{self.bottom_bar_html(did, s)}</div>{listener_js}"""

    def toolbar_html(self, doc: dict, settings: dict) -> str:
        did, view, font, wrap, zoom, border = doc["id"], settings["view"], settings["font"], settings["wrap"], settings["zoom"], settings["border"]
        path = doc.get("path", "")
        mismatch = bool(path) and Path(path).stem != doc.get("title", "").strip()
        title_style = "border-bottom-color:#ffaa44;" if mismatch else ""
        title_hint = f"Title differs from filename: {Path(path).name}" if mismatch else ""
        def _tbtn(v, label):
            url, vals = self._get_action_url("settings", did)
            vals = vals.replace('}', f', "view":"{v}"}}') if self.IM else f"""hx-vals='{{"view":"{v}"}}'"""
            return f"""<button class="ui-btn {"active" if v == view else ""}" style="padding:0.3rem 0.6rem; font-size:0.85rem;" hx-post="{url}" {vals} hx-include="#doc-textarea-{did}" hx-target="#editor-shell-{did}" hx-swap="outerHTML">{label}</button>"""
        url_rename, vals_rename = self._get_action_url("rename", did)
        url_search, vals_search = self._get_action_url("search_form", did)
        url_info, vals_info = self._get_action_url("info", did)
        url_save, vals_save = self._get_action_url("save", did)
        url_clean, vals_clean = self._get_action_url("clean", did)
        ai_btn = ""
        if self.enable_ai:
            url_ai, vals_ai = self._get_action_url("apply_ai", did)
            ai_btn = f"""<button class="btn-icon" title="Apply last AI response" hx-post="{url_ai}" {vals_ai} hx-target="#editor-shell-{did}" hx-swap="outerHTML">AI&#x27F3;</button>"""
        save_btn = f"""<button id="editor-save-btn-{did}" class="btn-icon" title="Force save now (Ctrl+S)" hx-post="{url_save}" {vals_save} hx-include="#doc-textarea-{did}" hx-target="#editor-autosave-{did}" hx-swap="innerHTML" hx-on::before-request="var ta=document.getElementById('doc-textarea-{did}');if(ta&&ta.cm)ta.cm.save()" hx-on::after-request="var ok=event.detail.successful;this.innerHTML=ok?'&#x2713;':'&#x26A0;';this.title=ok?'Saved':'Save failed - see the server log';if(ok)document.getElementById('editor-dirty-{did}').style.display='none';var b=this;setTimeout(function(){{b.innerHTML='&#x1F4BE;';b.title='Force save now (Ctrl+S)'}},1500)">&#x1F4BE;</button>"""
        clean_btn = f"""<button class="btn-icon" title="Strip corrupted/double-encoded characters from source" hx-post="{url_clean}" {vals_clean} hx-include="#doc-textarea-{did}" hx-target="#editor-clean-sink-{did}" hx-swap="innerHTML">&#x1F9F9;</button>"""
        bottombar_toggle = f"""<button type="button" class="btn-icon" title="Quick-insert toolbar / interactive view" onclick="var b=document.getElementById('editor-bottombar-{did}');b.style.display=b.style.display==='none'?'flex':'none'">&#x2295;</button>"""
        help_btn = f"""<button type="button" class="btn-icon" title="What do these icons do?" onclick="var h=document.getElementById('editor-help-{did}');h.style.display=h.style.display==='none'?'block':'none'">?</button>"""
        dl_name = UI.escape(Path(path).name or (doc.get("title", "document") + ".md"))
        download_btn = f"""<button type="button" class="btn-icon" title="Download" onclick="peDownload('{did}','{dl_name}')">&#x2B07;</button>"""
        print_btn = f"""<button type="button" class="btn-icon" title="Print" onclick="pePrint('{did}')">&#x1F5A8;</button>"""
        return f"""<div class="editor-toolbar">
                       <input id="doc-title-{did}" type="text" value="{UI.escape(doc.get("title",""))}" name="value" hx-post="{url_rename}" {vals_rename} hx-trigger="change" hx-target="#doc-title-{did}" hx-swap="outerHTML" hx-include="this" class="doc-title-input" style="{title_style}" title="{title_hint}">
                       <span id="editor-dirty-{did}" class="editor-dirty-dot" style="display:none" title="Unsaved changes">&#x25CF;</span>
                       <div class="toolbar-group">{_tbtn("edit","Edit")}{_tbtn("preview","Preview")}{_tbtn("split","Split")}</div>
                       <div class="toolbar-group">
                           {self._settings_btn(did, "&#x2212;", "Zoom out", {"zoom": round(zoom - 0.1, 2)})}
                           <span style="font-size:.68rem;color:var(--text_muted);min-width:2.4rem;text-align:center">{round(zoom * 100)}%</span>
                           {self._settings_btn(did, "&#x2b;", "Zoom in", {"zoom": round(zoom + 0.1, 2)})}
                           {self._settings_btn(did, "&#x21AA;", "Toggle word wrap", {"wrap": not wrap}, active=wrap)}
                           {self._settings_btn(did, "Aa" if font == "mono" else "Tt", "Toggle font style", {"font": "prose" if font == "mono" else "mono"})}
                           {self._settings_btn(did, "&#x25A2;", "Toggle boundary border", {"border": not border}, active=border)}
                           {self._settings_btn(did, "&#x270E;", "Toggle live formatting in the editor", {"live": not settings["live"]}, active=settings["live"])}
                           <button class="btn-icon" title="Search within document" hx-post="{url_search}" {vals_search} hx-target="#editor-search-{did}" hx-swap="innerHTML">&#x1F50D;</button>
                           <button class="btn-icon" title="Document statistics (press again to close)" hx-post="{url_info}" {vals_info} hx-target="#editor-info-popup-{did}" hx-swap="innerHTML" hx-on::before-request="var p=document.getElementById('editor-info-popup-{did}');if(p.innerHTML.trim()){{p.innerHTML='';event.preventDefault();}}">&#x2139;</button>
                           {clean_btn}{save_btn}{download_btn}{print_btn}{bottombar_toggle}{help_btn}{ai_btn}
                       </div>
                       <span id="editor-clean-sink-{did}" style="display:none"></span>
                   </div>"""

    def quick_insert_bar_html(self, did: str) -> str:
        btns = [("B", "**", "**", "bold", "font-weight:700"), ("I", "*", "*", "italic", "font-style:italic"), ("H", "# ", "", "Heading", ""), ("Link", "[", "](url)", "label", ""), ("Code", "`", "`", "code", ""), ("[ ]", "- [ ] ", "", "task", ""), ("Quote", "> ", "", "quote", ""), ("Table", "| col | col |\n|---|---|\n| ", "| |", "", ""), ("DOT", "```dot\ndigraph G {\n  A -> B;\n}\n```", "", "", "")]
        html_ = "".join(f"""<button type="button" class="btn-icon" style="font-size:.7rem;{st}" title="Insert {UI.escape(lbl)}" onclick="peInsert('{did}',{json.dumps(b)},{json.dumps(a)},{json.dumps(ph)})">{lbl}</button>""" for lbl, b, a, ph, st in btns)
        return html_ + f"""<button type="button" class="btn-icon" style="font-size:.7rem" title="Indent" onclick="peIndentLine('{did}')">&#x21E5;</button><button type="button" class="btn-icon" style="font-size:.7rem" title="Outdent" onclick="peOutdent('{did}')">&#x21E4;</button>"""

    def bottom_bar_html(self, did: str, settings: dict) -> str:
        view = settings["view"]
        interactive_btn = self._settings_btn(did, "&#x1F517;", "Toggle clickable checkboxes in preview", {"interactive": not settings.get("interactive", False)}, active=settings.get("interactive", False)) if view != "edit" else ""
        quick = self.quick_insert_bar_html(did) if view != "preview" else ""
        return f"""<div id="editor-bottombar-{did}" class="editor-bottombar" style="display:none;">{interactive_btn}{quick}</div>"""

    def help_html(self) -> str:
        items = [("&#x1F4BE;", "Save now"), ("&#x1F9F9;", "Clean corrupted characters"), ("&#x2B07;", "Download"), ("&#x1F5A8;", "Print"), ("&#x2212;/&#x2b;", "Zoom"), ("&#x21AA;", "Word wrap"), ("Aa/Tt", "Font style"), ("&#x25A2;", "Boundary border"), ("&#x1F50D;", "Search"), ("&#x2139;", "Document info"), ("&#x2295;", "Quick-insert / interactive toolbar"), ("&#x1F517;", "Clickable checkboxes (view mode)"), ("&#x21E5;/&#x21E4;", "Indent / outdent current line"), ("&#x270E;", "Live formatting in the editor")]
        rows = "".join(f"""<div style="display:flex;gap:.5rem;padding:.15rem 0"><span style="min-width:2.2rem">{i}</span><span style="color:var(--text_muted)">{UI.escape(l)}</span></div>""" for i, l in items)
        return f"""<div class="glass" style="padding:.6rem .8rem;font-size:.75rem"><div style="font-weight:600;margin-bottom:.3rem">Toolbar Icons</div>{rows}<button type="button" class="ui-btn" style="width:100%;margin-top:.5rem;justify-content:center" onclick="this.closest('.editor-info-popup').style.display='none'">Close</button></div>"""

    def render_preview(self, content: str, zoom: float = 1.0, **kwargs) -> str:
        kwargs.setdefault("code_mirror", True)
        kwargs.setdefault("enable_graphviz", self.enable_graphviz)
        kwargs.setdefault("theme", self.theme)
        return self._wrap_zoom(md_plus_transpiler(content, **kwargs), zoom)

    def _wrap_zoom(self, html_: str, zoom: float) -> str:
        return html_ if not zoom or abs(zoom - 1.0) < 0.001 else f"""<div style="transform:scale({zoom});transform-origin:top left;width:{100/zoom:.4f}%;">{html_}</div>"""

    def content_html(self, doc: dict, settings: dict) -> str:
        did = doc["id"]
        view, font, wrap, zoom = settings.get("view", "edit"), settings["font"], settings["wrap"], settings.get("zoom", 1)
        content_val, wrap_class = UI.escape(doc.get("content", "")), "wrapped" if wrap else "unwrapped"
        font_size = f"font-size:calc(0.95rem * {zoom})"
        url_save, vals_save = self._get_action_url("save", did)
        dirty_js, clean_js = f"document.getElementById('editor-dirty-{did}').style.display='inline'", f"document.getElementById('editor-dirty-{did}').style.display='none'"
        textarea = f"""<textarea id="doc-textarea-{did}" name="content" class="doc-textarea {wrap_class}" style="{font_size}" data-live="{1 if settings["live"] else 0}" oninput="{dirty_js}" onkeydown="peKeydown(event,'{did}')" hx-post="{url_save}" {vals_save} hx-trigger="keyup changed delay:{self.autosave_delay}, blursave" hx-target="#editor-autosave-{did}" hx-swap="innerHTML" hx-include="this" hx-on::after-request="{clean_js}">{content_val}</textarea><span id="editor-autosave-{did}" style="display:none"></span>"""
        rendered_preview = self.render_preview(doc.get("content", ""), zoom=zoom, task_interactive=settings.get("interactive", False), doc_id=did, path=doc.get("path", ""), **self.render_kwargs_fn())
        if self.IM:
            preview = f"""<div id="editor-preview-{did}" class="editor-scroll-area font-{font}">{rendered_preview}</div>"""
        else:
            url_prev, vals_prev = self._get_action_url("preview", did)
            preview = f"""<div id="editor-preview-{did}" class="editor-scroll-area font-{font}" hx-post="{url_prev}" {vals_prev} hx-trigger="keyup changed delay:{self.autosave_delay} from:#doc-textarea-{did}" hx-target="this" hx-swap="innerHTML" hx-include="#doc-textarea-{did}">{rendered_preview}</div>"""
        if view == "preview": return f"""<div class="editor-main-container">{preview}</div>"""
        if view == "split": return f"""<div class="editor-main-container" style="flex-direction:row;"><div style="flex:1; display:flex; min-width:0; border-right:var(--border-thick) solid var(--border);">{textarea}</div><div style="flex:1; display:flex; min-width:0;">{preview}</div></div>"""
        return f"""<div class="editor-main-container">{textarea}</div>"""

    def info_html(self, doc: dict) -> str:
        c = doc.get("content", ""); lines = c.count("\n") + 1; sz = len(c.encode("utf-8"))
        size_str = f"{sz/1024:.1f} KB" if sz > 1024 else f"{sz} B"
        return f"""<div class="glass" style="padding:0.6rem 0.8rem; font-size:0.75rem;"><div style="color:var(--text_muted); font-size:0.65rem; text-transform:uppercase; margin-bottom:0.3rem; font-weight:700;">Info</div><div style="display:grid; grid-template-columns:auto 1fr; gap:0.2rem 0.75rem;"><span style="color:var(--text_muted)">Words</span><span>{len(c.split()):,}</span><span style="color:var(--text_muted)">Lines</span><span>{lines:,}</span><span style="color:var(--text_muted)">~Tokens</span><span>~{max(1, len(c) // 4):,}</span><span style="color:var(--text_muted)">Size</span><span>{size_str}</span><span style="color:var(--text_muted)">Saved</span><span>{doc.get("modified", "")[:16].replace("T"," ") or "unsaved"}</span></div><button type="button" class="ui-btn" style="width:100%; margin-top:0.5rem; padding:0.2rem; font-size:0.7rem; justify-content:center;" onclick="this.closest('.editor-info-popup').innerHTML=''">Close</button></div>"""

    def search_form_html(self, did: str) -> str:
        url_search, vals_search = self._get_action_url("search_action", did)
        return f"""<form style="display:flex; align-items:center; gap:0.4rem; padding:0.4rem 0.8rem; border-bottom:var(--border-thick) solid var(--border); background:var(--surface);" hx-post="{url_search}" {vals_search} hx-target="#editor-search-results-{did}" hx-swap="innerHTML"><input type="text" name="query" placeholder="Search document..." class="search-input-field" style="flex:1; font-size:0.85rem;" autofocus><label style="display:flex; align-items:center; gap:0.2rem; font-size:0.75rem; white-space:nowrap; flex-shrink:0; color:var(--text_muted);"><input type="checkbox" name="regex" value="1"> Regex</label><button type="submit" class="btn-icon" style="font-size:0.85rem">&#x1F50D;</button><button type="button" class="btn-icon" onclick="document.getElementById('editor-search-{did}').innerHTML=''">&#x2715;</button></form><div id="editor-search-results-{did}" style="max-height:12rem; overflow-y:auto; background:var(--bg);"></div>"""

    def search_results_html(self, doc: dict, query: str, use_regex: bool = False) -> str:
        content = doc.get("content", "")
        if not query: return '<div style="font-size:0.75rem; color:var(--text_muted); padding:0.4rem 0.8rem">Enter a search term</div>'
        try: matches = list(re.finditer(query if use_regex else re.escape(query), content, 0 if use_regex else re.IGNORECASE))
        except Exception as e: return f"""<div style="font-size:0.75rem; color:#ff5f5f; padding:0.4rem 0.8rem">Regex error: {UI.escape(str(e))}</div>"""
        if not matches: return f"""<div style="font-size:0.75rem; color:var(--text_muted); padding:0.4rem 0.8rem">No matches for &ldquo;{UI.escape(query)}&rdquo;</div>"""
        rows = ""
        for m in matches[:50]:
            start, end = max(0, m.start() - 55), min(len(content), m.end() + 55)
            pre, hit, post, line = UI.escape(content[start:m.start()]), UI.escape(m.group()), UI.escape(content[m.end():end]), content[:m.start()].count("\n") + 1
            rows += f"""<div style="padding:0.3rem 0.8rem; border-bottom:var(--border-thick) solid var(--border); font-size:0.75rem; font-family:var(--font-mono); white-space:nowrap; overflow:hidden; text-overflow:ellipsis;"><span style="color:var(--text_muted)">L{line}: </span>{pre}<mark style="background:var(--accent_dim); color:var(--accent); padding:0.05rem 0.15rem; border-radius:0.2rem;">{hit}</mark>{post}</div>"""
        count = f'{len(matches)} match{"es" if len(matches) != 1 else ""}' + (" (first 50 shown)" if len(matches) > 50 else "")
        return f"""<div style="padding:0.3rem 0.8rem; font-size:0.8rem; color:var(--text_muted); background:var(--bg_panel); border-bottom:var(--border-thick) solid var(--border); font-weight:600;">{count}</div>{rows}"""

    async def _get_doc_from_state(self, request, payload) -> dict:
        did = payload.get("branch", "default")
        if self.fm and self.get_tab:
            tab = await self.get_tab(request, did)
            if tab and tab.get("path"):
                try: content = self.fm.read(tab["path"])
                except Exception: content = payload.get("content", "")
                return {"id": did, "title": tab.get("label", "Untitled"), "content": content, "settings": tab.get("settings", {}), "path": tab["path"]}
        return {"id": did, "title": payload.get("title", "Untitled"), "content": payload.get("content", ""), "settings": payload.get("settings", {})}

    async def _im_save(self, request, payload, imr):
        did, content = payload.get("branch", "default"), payload.get("content", "")
        if self.fm and self.get_tab:
            tab = await self.get_tab(request, did)
            if tab and tab.get("path"):
                try:
                    self.fm.write(tab["path"], content)
                    s = tab.get("settings", {})
                    rendered = self.render_preview(content, zoom=s.get("zoom", 1.0), task_interactive=s.get("interactive", False), doc_id=did, path=tab["path"], **self.render_kwargs_fn())
                    imr.oob(rendered, f"editor-preview-{did}")
                    return imr.raw('<span style="color:var(--accent);font-size:.7rem">&#x2713;</span>')
                except Exception as e:
                    return imr.raw(f"""<span style="color:#ff5f5f;font-size:.7rem">&#x26A0; {UI.escape(str(e))}</span>""")
        return imr.raw("")

    async def _im_clean(self, request, payload, imr):
        did, before = payload.get("branch", "default"), payload.get("content", "")
        cleaned = clean_text(before)
        changed = sum(a != b for a, b in zip(before, cleaned)) + abs(len(before) - len(cleaned))
        msg = f"&#x2713; Cleaned - {changed} character(s) changed, saved." if changed else "Nothing to clean - no corrupted characters found."
        imr.oob(f"""<div class="glass" style="padding:.5rem .8rem;font-size:.75rem">{msg}<button type="button" class="ui-btn" style="width:100%;margin-top:.4rem;justify-content:center;font-size:.7rem" onclick="this.closest('.editor-info-popup').innerHTML=''">Close</button></div>""", f"editor-info-popup-{did}")
        if not changed: return imr.raw("")
        return imr.raw(f"""<script>(function(){{var ta=document.getElementById("doc-textarea-{did}");if(!ta)return;var v={json.dumps(cleaned)};if(ta.cm)ta.cm.setValue(v);else ta.value=v;htmx.trigger(ta,"blursave");}})();</script>""")

    async def _im_settings(self, request, payload, imr):
        doc = await self._get_doc_from_state(request, payload)
        current_settings = doc.get("settings", {})
        for k in ("view", "wrap", "font", "zoom", "border", "interactive", "live"):
            if k in payload: current_settings[k] = payload[k]
        doc["settings"] = current_settings
        if "content" in payload and self.fm and self.get_tab:
            tab = await self.get_tab(request, payload.get("branch", "default"))
            if tab and tab.get("path"):
                try: self.fm.write(tab["path"], payload["content"]); doc["content"] = payload["content"]
                except Exception: pass
        return imr.raw(self.render_shell(doc, include_css=False))

    async def _im_preview(self, request, payload, imr):
        doc = await self._get_doc_from_state(request, payload)
        return imr.raw(self.render_preview(payload.get("content", ""), zoom=doc.get("settings", {}).get("zoom", 1.0), path=doc.get("path", ""), **self.render_kwargs_fn()))

    async def _im_rename(self, request, payload, imr): return imr.raw(f"""<input id="doc-title-{payload.get("branch")}" type="text" value="{UI.escape(payload.get("value", "Untitled"))}" name="value" class="doc-title-input">""")
    async def _im_search_form(self, request, payload, imr): return imr.raw(self.search_form_html(payload.get("branch")))
    async def _im_search_action(self, request, payload, imr): return imr.raw(self.search_results_html(await self._get_doc_from_state(request, payload), payload.get("query", ""), str(payload.get("regex", "")).lower() in ("true", "1", "on")))
    async def _im_info(self, request, payload, imr): return imr.raw(self.info_html(await self._get_doc_from_state(request, payload)))

    @staticmethod
    def _flip_task(content: str, idx: int) -> str:
        counter = [0]
        def _flip(m):
            i = counter[0]; counter[0] += 1
            return f"""{m.group(1)}[{"x" if m.group(2).strip() == "" else " "}]{m.group(3)}""" if i == idx else m.group(0)
        return re.sub(r'^(\s*(?:[-*+]|\d+\.)\s+)\[([ xX])\](.*)$', _flip, content, flags=re.M)

    @staticmethod
    def _delete_task(content: str, idx: int) -> str:
        counter, pat, out = [0], re.compile(r'^\s*(?:[-*+]|\d+\.)\s+\[([ xX])\]\s+.*$'), []
        for line in content.split("\n"):
            if pat.match(line):
                i = counter[0]; counter[0] += 1
                if i == idx: continue
            out.append(line)
        return "\n".join(out)

    async def _im_delete_task(self, request, payload, imr):
        doc = await self._get_doc_from_state(request, payload)
        new_content = self._delete_task(doc.get("content", ""), int(payload.get("idx", -1)))
        if self.fm and self.get_tab:
            tab = await self.get_tab(request, doc["id"])
            if tab and tab.get("path"): self.fm.write(tab["path"], new_content)
        return imr.raw(self.render_preview(new_content, zoom=doc.get("settings", {}).get("zoom", 1.0), task_interactive=True, doc_id=doc["id"], path=doc.get("path", ""), **self.render_kwargs_fn()))

    async def _im_toggle_task(self, request, payload, imr):
        doc = await self._get_doc_from_state(request, payload)
        new_content = self._flip_task(doc.get("content", ""), int(payload.get("idx", -1)))
        if self.fm and self.get_tab:
            tab = await self.get_tab(request, doc["id"])
            if tab and tab.get("path"): self.fm.write(tab["path"], new_content)
        return imr.raw(self.render_preview(new_content, zoom=doc.get("settings", {}).get("zoom", 1.0), task_interactive=True, doc_id=doc["id"], path=doc.get("path", ""), **self.render_kwargs_fn()))
