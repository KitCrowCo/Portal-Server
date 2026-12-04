"""ui/text.py - text sanitization, tagged model text, file text extraction, and atomic JSON writes."""
import re, os, json
from pathlib import Path
import openpyxl, pypdf

# --- Text Sanitization ---
# Rules live in data/sanitize_rules.txt (hot-reloaded per call; comments and literal/regex rules).

SANITIZE_RULES_PATH = Path("./data/sanitize_rules.txt")
_FS_UNSAFE = re.compile(r'[\x00-\x1f<>:"/\\|?*\x7f]')

def _ensure_sanitize_rules():
    if SANITIZE_RULES_PATH.exists(): return
    SANITIZE_RULES_PATH.parent.mkdir(parents=True, exist_ok=True)
    seed = ("""# Sanitization rules for clean_text(). One rule per line.
#   literal:<bad>=><good>   - exact substring replace
#   regex:<pattern>=><repl> - re.sub, Python regex syntax (\1 backrefs ok)
# '#' lines and blanks ignored. Edit freely - no restart needed.\n\n""" +
            f"""literal:{chr(0x256c)}{chr(0x00f4)}{chr(0x00a2)}{chr(0x00f4)}=>&#x2713;\n""" +
            f"""literal:{chr(0x256c)}{chr(0x00f4)}{chr(0x00e7)}{chr(0x00ac)}=>&#x2026;\n""" +
            f"""literal:{chr(0x256c)}{chr(0x00f4)}{chr(0x00d1)}{chr(0x0393)}{chr(0x00ce)}{chr(0x00d3)}=>&#x21A9;\n""")
    SANITIZE_RULES_PATH.write_text(seed, encoding="utf-8")

def _load_sanitize_rules() -> list[tuple[str, str, str]]:
    _ensure_sanitize_rules()
    rules = []
    for line in SANITIZE_RULES_PATH.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=>" not in line: continue
        kind, _, rest = line.partition(":")
        pattern, _, repl = rest.partition("=>")
        if kind in ("literal", "regex"): rules.append((kind, pattern, repl))
    return rules

def clean_text(text: str) -> str:
    """Repairs known corrupted/double-encoded sequences via data/sanitize_rules.txt. Safe no-op on clean text."""
    for kind, pattern, repl in _load_sanitize_rules(): text = text.replace(pattern, repl) if kind == "literal" else re.sub(pattern, repl, text)
    return text

clean_mojibake = clean_text

def sanitize_filename(name: str, default: str = "untitled") -> str:
    """Strips characters unsafe across Windows/Linux filesystems and URLs, preserving the extension and non-Latin characters."""
    name = clean_text(name).strip()
    stem, ext = (name.rpartition(".")[0], name.rpartition(".")[2]) if "." in name[1:] else (name, "")
    stem = _FS_UNSAFE.sub("_", stem).strip(" .") or default
    return f"{stem}.{ext}" if ext else stem

def _safe(s: str) -> str: return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")

# --- Document Text Extraction ---

def extract_file_text(path: Path, max_excel_rows: int = 500) -> str:
    """Best-effort plain-text extraction for common document formats (.txt, .md, .csv, .xlsx, .xls, .pdf)."""
    ext = path.suffix.lower()
    try:
        if ext in (".txt", ".md", ".csv"): return path.read_text(encoding="utf-8", errors="ignore")
        if ext in (".xlsx", ".xls"):
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            rows = []
            for ws in wb.worksheets:
                rows.append(f"Sheet: {ws.title}")
                for row in ws.iter_rows(values_only=True, max_row=max_excel_rows): rows.append(",".join(str(c or "") for c in row))
            return "\n".join(rows)
        if ext == ".pdf":
            reader = pypdf.PdfReader(str(path))
            return "\n\n".join(pg.extract_text() or "" for pg in reader.pages)
    except Exception as e: return f"[extraction error: {e}]"
    return ""

# --- Tagged Text ---
# Reads <lang code="xx">...</lang> and whitelisted action tags (e.g. <remember>...</remember>) during streaming or whole-text parsing.

_TAG_RE = re.compile(r"""<(/?)([A-Za-z][\w-]*)((?:\s+[\w-]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s"'>/]+))*)\s*(/?)>""")
_TAG_ATTR_RE = re.compile(r"""([\w-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s"'>/]+))""")
_TAG_PARTIAL_RE = re.compile(r"""</?(?:[A-Za-z][\w-]*(?:\s[^<>]*)?)?""")

def tag_at(text: str, names) -> tuple:
    """(tag, length) when text starts with a tag in names. (None, 0) = partial tag still arriving; (None, -1) = ordinary '<'."""
    m = _TAG_RE.match(text)
    if not m: return (None, 0) if len(text) < 200 and _TAG_PARTIAL_RE.fullmatch(text) else (None, -1)
    name = m.group(2).lower()
    if name not in names: return None, -1
    tag = {"name": name, "close": m.group(1) == "/", "attrs": {k: a or b or c for k, a, b, c in _TAG_ATTR_RE.findall(m.group(3))}, "body": ""}
    if tag["close"] or m.group(4) or name == "lang": return tag, m.end()
    j = text.lower().find(f"</{name}>", m.end())
    if j < 0: return None, 0
    return {**tag, "body": text[m.end():j].strip()}, j + len(name) + 3

def parse_tagged(text: str, action_names) -> dict:
    """Whole-text reading: {"runs": [(lang, text), ...], "actions": [{name, attrs, body}], "plain": text without known tags}."""
    names, runs, actions, lang, cur, plain, rest = {str(n).lower() for n in action_names} | {"lang"}, [], [], "", "", "", str(text)
    while rest:
        i = rest.find("<")
        if i < 0: cur += rest; break
        cur, rest = cur + rest[:i], rest[i:]
        tag, n = tag_at(rest, names)
        if n == 0: break
        if n < 0: cur, rest = cur + "<", rest[1:]; continue
        rest = rest[n:]
        if tag["name"] == "lang":
            if cur.strip(): runs.append((lang, cur.strip()))
            plain, cur, lang = plain + cur, "", "" if tag["close"] else str(tag["attrs"].get("code", "")).lower()
        elif not tag["close"]: actions.append({k: tag[k] for k in ("name", "attrs", "body")})
    if cur.strip(): runs.append((lang, cur.strip()))
    return {"runs": runs, "actions": actions, "plain": re.sub(r"[ \t]{2,}", " ", plain + cur).strip()}

# --- Atomic JSON Writes ---

def write_json_atomic(path, data, indent=2):
    """Writes JSON to a sibling .tmp file, fsyncs, and atomically replaces the target."""
    p = Path(path); tmp = p.with_name(f"{p.name}.tmp")
    with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, indent=indent); f.flush(); os.fsync(f.fileno())
    os.replace(tmp, p)
