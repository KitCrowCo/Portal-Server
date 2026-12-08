# file_server.py
import sqlite3
import pathlib
import threading
import time
import json
import os
import warnings
from typing import Dict, Any, Optional, Set

# --- Thread-Safe Global State ---
WORKSPACE_LOCK = threading.Lock()
WORKSPACE_REGISTRY: Dict[str, Dict[str, Any]] = {}
DIRTY_PATHS: Set[str] = set()

DATA_DIR = pathlib.Path("./data/_portal")
DB_FILE = DATA_DIR / "workspace.db"

LAST_SYNC_TIME: float = 0.0
_SERVICE_INITIALIZED = False
_INIT_LOCK = threading.Lock()
_GLOBAL_OBSERVER = None
_GLOBAL_WATCHDOG = None
SNAPSHOT_FILE = DATA_DIR / "file_structure.json"

class FileWatchdog:
    """Handles full startup crawls, real-time path state mutations, and manual sync hooks."""
    def __init__(self, root_path: str, watch_path=None, debounce_delay: float = 2.0):
        self.root = pathlib.Path(root_path).resolve()
        self.watch_path = watch_path
        self.debounce_delay = debounce_delay
        self.skip_dirs = frozenset({".git", "__pycache__", "node_modules", ".trash", ".fms_trash", ".thumbs", ".muninn", ".venv", "venv"})
        self.skip_suffixes = frozenset({".bak", ".pyc", ".pyo", ".db-wal", ".db-shm", ".tmp", ".part"})
        _default_skip = "data/books,data/fms,data/old,data/_media,data/_portal,data/_core,data/_tools/aviary/runs,data/_tools/aviary/code_index,data/_tools/git_manager,data/tools_library/dist"
        self.unwatched = tuple((self.root / x.strip()).as_posix() for x in os.getenv("FILE_WATCH_SKIP", _default_skip).split(",") if x.strip())   # bulk/operational folders skipped from crawl and live watches (.env FILE_WATCH_SKIP, comma-separated, relative to the root)
        self._watches: dict = {}   # folder -> its watch (one per folder, not one recursive watch: skipped folders then never reach the kernel's event queue)
        self._timer: Optional[threading.Timer] = None
        self._timer_lock = threading.Lock()
        self._init_db()

    def _init_db(self):
        """Initialize the SQLite schema."""
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        # Timeout for thread safety
        with sqlite3.connect(DB_FILE, timeout=15.0) as conn:
            conn.execute("""CREATE TABLE IF NOT EXISTS registry (path TEXT PRIMARY KEY, parent TEXT, type TEXT, data TEXT)""")
            conn.commit()

    def _schedule_db_sync(self):
        """Debounce the database write operations."""
        with self._timer_lock:
            if self._timer is not None: self._timer.cancel()
            self._timer = threading.Timer(self.debounce_delay, self._process_batch_sync)
            self._timer.daemon = True
            self._timer.start()

    def _process_batch_sync(self):
        """Batch update only changed items (dirty paths) to SQLite."""
        global DIRTY_PATHS
        with WORKSPACE_LOCK:
            paths_to_sync = list(DIRTY_PATHS)
            DIRTY_PATHS.clear()
        if not paths_to_sync: return

        with sqlite3.connect(DB_FILE, timeout=15.0) as conn:
            cursor = conn.cursor()
            for path in paths_to_sync:
                # Check if it exists in memory (update) or was deleted
                with WORKSPACE_LOCK:
                    node_data = WORKSPACE_REGISTRY.get(path)
                if node_data:
                    parent = str(pathlib.Path(path).parent)
                    cursor.execute("REPLACE INTO registry (path, parent, type, data) VALUES (?, ?, ?, ?)", (path, parent, node_data['type'], json.dumps(node_data)))
                else:
                    cursor.execute("DELETE FROM registry WHERE path = ?", (path,))
            conn.commit()

    def initial_baseline_crawl(self):
        """Full scan of the filesystem and update both memory and DB."""
        global WORKSPACE_REGISTRY
        new_registry = {}

        # Build in-memory registry
        abs_root = self.root.as_posix()
        new_registry[abs_root] = {"type": "folder", "name": self.root.name, "child_files_count": 0, "direct_children": []}

        for root, dirs, files in os.walk(self.root):
            current_dir = pathlib.Path(root).resolve()
            abs_dir = current_dir.as_posix()
            if any(abs_dir == u or abs_dir.startswith(u + "/") for u in self.unwatched):
                dirs[:] = []
                continue
            dirs[:] = [d for d in dirs if d not in self.skip_dirs and not d.startswith(".") and not any(f"{abs_dir}/{d}" == u for u in self.unwatched)]

            if abs_dir not in new_registry: new_registry[abs_dir] = {"type": "folder", "name": current_dir.name, "child_files_count": 0, "direct_children": []}

            if current_dir != self.root:
                parent_abs = current_dir.parent.as_posix()
                if parent_abs in new_registry and abs_dir not in new_registry[parent_abs]["direct_children"]: new_registry[parent_abs]["direct_children"].append(abs_dir)

            for f in files:
                if f.startswith(".") and f != ".env": continue
                file_path = current_dir / f
                if file_path.suffix.lower() in self.skip_suffixes: continue

                abs_file = file_path.as_posix()
                try: size = file_path.stat().st_size
                except (ValueError, FileNotFoundError): continue

                new_registry[abs_file] = {"type": "file", "name": f, "size": size, "suffix": file_path.suffix.lower()}
                new_registry[abs_dir]["direct_children"].append(abs_file)

        # Directory file counts: each file adds one to every folder above it (one pass; counting per folder over the whole registry grows with folders x files)
        for k, v in new_registry.items():
            if v["type"] == "file": _bump_ancestors(new_registry, k, 1, dirty=False)

        # Atomic swap in memory; the database copy is written after the lock is released, so tree reads are not held up by it
        with WORKSPACE_LOCK: WORKSPACE_REGISTRY = new_registry
        with sqlite3.connect(DB_FILE, timeout=15.0) as conn:
            conn.execute("DELETE FROM registry")
            conn.executemany("INSERT INTO registry (path, parent, type, data) VALUES (?, ?, ?, ?)", [(p, str(pathlib.Path(p).parent), v['type'], json.dumps(v)) for p, v in new_registry.items()])
            conn.commit()

    def kept(self, d: str) -> bool:
        """Whether a folder is watched live: not a skipped name (.git, venvs, hidden ...), not under an unwatched folder."""
        return not any(part in self.skip_dirs or part.startswith(".") for part in pathlib.Path(d).relative_to(self.root).parts) and not any(d == u or d.startswith(u + "/") for u in self.unwatched)

    def watch_tree(self, observer, handler, top: str):
        """One watch on top and on every kept folder below it. Called at start and for each folder that appears (made or moved in), so the kernel only queues events of folders the tree shows."""
        for d, dirs, _ in os.walk(top):
            if not self.kept(d): dirs[:] = []
            else:
                dirs[:] = [x for x in dirs if self.kept(os.path.join(d, x))]
                if d not in self._watches: self._watches[d] = observer.schedule(handler, d, recursive=False)

    def unwatch_tree(self, observer, top: str):
        """Drops the watches of a folder that is gone and of everything below it, so a folder made again at the same place is watched anew."""
        for d in [d for d in self._watches if d == top or d.startswith(top + "/")]: observer.unschedule(self._watches.pop(d))

    def patch_node(self, absolute_path: str, event_type: str):
        """Update memory and queue for database sync. For a genuinely new path, this also links it into its parent's direct_children list - without this, a newly created file exists in the registry as an orphaned node and never appears in any tree render of its parent, since tree rendering walks direct_children rather than scanning the whole registry."""
        file_path = pathlib.Path(absolute_path).resolve()
        if file_path.suffix.lower() in self.skip_suffixes: return
        if any(part in self.skip_dirs or (part.startswith(".") and part != ".env") for part in file_path.parts): return
        abs_path = file_path.as_posix()
        if any(abs_path == u or abs_path.startswith(u + "/") for u in self.unwatched): return
        parent_abs = file_path.parent.as_posix()
        with WORKSPACE_LOCK:
            if event_type == "deleted":
                if abs_path in WORKSPACE_REGISTRY:
                    gone = WORKSPACE_REGISTRY.pop(abs_path)
                    DIRTY_PATHS.add(abs_path)
                    if gone["type"] == "folder":   # its contents go with it, and leave the counts of the folders above
                        sub = [k for k in WORKSPACE_REGISTRY if k.startswith(abs_path + "/")]
                        for k in sub: DIRTY_PATHS.add(k)
                        _bump_ancestors(WORKSPACE_REGISTRY, abs_path, -sum(1 for k in sub if WORKSPACE_REGISTRY.pop(k)["type"] == "file"))
                    else: _bump_ancestors(WORKSPACE_REGISTRY, abs_path, -1)
                    parent_node = WORKSPACE_REGISTRY.get(parent_abs)
                    if parent_node and abs_path in parent_node.get("direct_children", []):
                        parent_node["direct_children"].remove(abs_path)
                        DIRTY_PATHS.add(parent_abs)
            else:
                try:
                    stat = file_path.stat()
                    is_dir = file_path.is_dir()
                    is_new = abs_path not in WORKSPACE_REGISTRY
                    new_node = {"type": "folder" if is_dir else "file", "name": file_path.name, "size": stat.st_size if not is_dir else 0}
                    if not is_dir: new_node["suffix"] = file_path.suffix.lower()
                    if is_dir: new_node.update(direct_children=WORKSPACE_REGISTRY.get(abs_path, {}).get("direct_children", []), child_files_count=WORKSPACE_REGISTRY.get(abs_path, {}).get("child_files_count", 0))
                    WORKSPACE_REGISTRY[abs_path] = new_node
                    DIRTY_PATHS.add(abs_path)
                    if is_new:
                        parent_node = WORKSPACE_REGISTRY.get(parent_abs)
                        if parent_node is not None:
                            parent_node.setdefault("direct_children", [])
                            if abs_path not in parent_node["direct_children"]: parent_node["direct_children"].append(abs_path)
                            if not is_dir: _bump_ancestors(WORKSPACE_REGISTRY, abs_path, 1)   # one step per folder above (a full recount per new file made large uploads crawl)
                            DIRTY_PATHS.add(parent_abs)
                except (FileNotFoundError, PermissionError):
                    return
        self._schedule_db_sync()

def _bump_ancestors(registry: dict, abs_path: str, delta: int, dirty: bool = True):
    """Adds delta to child_files_count of every registered folder above abs_path (dirty: queue them for the database copy - the crawl writes everything itself)."""
    p = abs_path.rsplit("/", 1)[0]
    while p and p in registry:
        registry[p]["child_files_count"] = registry[p].get("child_files_count", 0) + delta
        if dirty: DIRTY_PATHS.add(p)
        p = p.rsplit("/", 1)[0]

# --- External Hooks ---

def notify_manual_mutation(absolute_paths: list[str], event_type: str = "modified"):
    """Hook for FileManager to manually push state changes immediately, bypassing watchdog delays."""
    global _GLOBAL_WATCHDOG
    if not _GLOBAL_WATCHDOG: return
    for path in absolute_paths:
        _GLOBAL_WATCHDOG.patch_node(path, event_type)

def get_watchdog(): return _GLOBAL_WATCHDOG

def start_workspace_service(root_path: str = None):
    global _SERVICE_INITIALIZED, _GLOBAL_WATCHDOG, _GLOBAL_OBSERVER
    from watchdog.observers import Observer
    from watchdog.events import FileSystemEventHandler

    class DynamicTreeHandler(FileSystemEventHandler):
        def __init__(self, scanner: FileWatchdog, observer): self.scanner, self.observer = scanner, observer
        def on_created(self, event):
            if event.is_directory: self.scanner.watch_tree(self.observer, self, event.src_path)
            self.scanner.patch_node(event.src_path, "created")
        def on_modified(self, event): self.scanner.patch_node(event.src_path, "modified")
        def on_deleted(self, event):
            if event.is_directory: self.scanner.unwatch_tree(self.observer, event.src_path)
            self.scanner.patch_node(event.src_path, "deleted")
        def on_moved(self, event):
            if event.is_directory:
                self.scanner.unwatch_tree(self.observer, event.src_path)
                self.scanner.watch_tree(self.observer, self, event.dest_path)
            self.scanner.patch_node(event.src_path, "deleted")
            self.scanner.patch_node(event.dest_path, "created")

    # watchdog 7 warns each time a recursive watch re-registers a folder it already watches (a new folder whose subfolders were seen first). The watch is reused and keeps working; the warning prints the whole watch table, once per new folder.
    warnings.filterwarnings("ignore", message="Callback with id .* already exists for watch", category=RuntimeWarning)
    with _INIT_LOCK:
        if _SERVICE_INITIALIZED: return _GLOBAL_OBSERVER
        _SERVICE_INITIALIZED = True  # claimed immediately - the crawl below runs outside the lock so concurrent reads see a partial/empty registry instead of blocking, never a duplicate crawl
        root = root_path or os.getenv("APP_ROOT", "/app")
        _GLOBAL_WATCHDOG = FileWatchdog(root_path=root)

    _GLOBAL_WATCHDOG.initial_baseline_crawl()

    if os.path.exists(root):
        observer = Observer()
        _GLOBAL_WATCHDOG.watch_tree(observer, DynamicTreeHandler(_GLOBAL_WATCHDOG, observer), _GLOBAL_WATCHDOG.root.as_posix())
        observer.start()
        with _INIT_LOCK: _GLOBAL_OBSERVER = observer
    return _GLOBAL_OBSERVER

class FileStructure:
    @staticmethod
    def get_synchronous_slice(abs_path: str) -> list:
        """Looks up absolute path against flat registry entirely in-memory."""
        if not _SERVICE_INITIALIZED: start_workspace_service()
        if not abs_path: return []

        target_path = pathlib.Path(abs_path).resolve().as_posix()
        results = []

        parent_node = WORKSPACE_REGISTRY.get(target_path)
        if not parent_node or parent_node.get("type") != "folder": return []

        for child_key in parent_node.get("direct_children", []):
            child_node = WORKSPACE_REGISTRY.get(child_key)
            if child_node: results.append((child_key, child_node))

        results.sort(key=lambda x: (x[1].get("type") != "folder", x[1].get("name", "").lower()))
        return results

    @staticmethod
    def _normalize_path(user_provided_path: str) -> str:
        """Translates a user-provided path into the absolute key format used in the registry."""
        # An absolute path is used as it is (resolved, as the crawl stores keys); a relative one ('notes.md', 'Folder/page.md') is taken below the shared area data/_common of APP_ROOT
        if pathlib.Path(user_provided_path).is_absolute(): return pathlib.Path(user_provided_path).resolve().as_posix()
        return (pathlib.Path(os.getenv("APP_ROOT", "/app")) / "data" / "_common" / user_provided_path).resolve().as_posix()

    @staticmethod
    def get_node(abs_path: str) -> Optional[dict]:
        """Safely fetch a specific node from memory without touching the disk."""
        if not _SERVICE_INITIALIZED: start_workspace_service()
        return WORKSPACE_REGISTRY.get(FileStructure._normalize_path(abs_path))
