"""built_ins.py - Core reusable UI and utility facade.
Split by concept under core_files/ui/ so each subsystem fits cleanly in one view without breaking any module import:
  ui/text.py      - sanitization (clean_text, sanitize_filename), tagged text, document extraction, atomic JSON
  ui/markdown.py  - md_plus_transpiler, html_to_md, Graphviz SVG, KaTeX stashing, zero-JS tabsets, PortalEditor
  ui/chat.py      - TabManager, tab_bar_from_state, ChatManager (+ voice/barge-in), toolbar toggle
  ui/settings.py  - SettingField, SettingsGroup, SettingsPanel, DataBundle, PromptBlockLibrary
  ui/files.py     - FileManager, folder/items pickers, upload/move modals, ImageGallery, ShadowStore
"""
from .charts import Charts
from .ui.text import (
    SANITIZE_RULES_PATH, _FS_UNSAFE, _TAG_RE, _TAG_ATTR_RE, _TAG_PARTIAL_RE,
    _ensure_sanitize_rules, _load_sanitize_rules, clean_text, clean_mojibake,
    sanitize_filename, _safe, extract_file_text, tag_at, parse_tagged, write_json_atomic,
)
from .ui.markdown import (
    _EMOJI, _TABSET_OPEN, _TABSET_END, _HEADER, _extract_tabsets,
    MD_BLOCK_CSS, CODE_MIRROR_THEME_CSS, MD_CODE_MIRROR_INIT_JS,
    MD_LIVE_EDIT_INIT_JS, MD_LIVE_OVERLAY_JS, MD_LIVE_CSS, MD_LIVE_EDIT_CSS,
    _render_list_blocks, render_graphviz_block, md_plus_transpiler, html_to_md,
    PORTAL_EDITOR_JS, PortalEditor,
)
from .ui.chat import (
    _intent_toggle_toolbar, tab_bar_from_state, TabManager,
    CHAT_CSS, CHAT_VOICE_CSS, CHAT_VOICE_JS, CHAT_SCRIPT, ChatManager,
)
from .ui.settings import (
    as_name_list, SettingField, SettingsError, SettingsGroup, SettingsPanel,
    DATA_BUNDLE_CSS, DATA_BUNDLE_JS, DataBundle,
    PromptBlockLibrary, prompt_block_picker_html, PROMPT_BLOCK_JS,
)
from .ui.files import (
    THUMB_MAX_SIDE, IMAGE_SUFFIXES, FileManager, _modal_target,
    new_item_modal_html, move_modal_html, ensure_thumb_cached, thumb_data_uri,
    _parse_targets, _KEY_ROLE_REGISTRY, register_key_role, _dispatch_key_by_role,
    ensure_key_dispatch, IMAGE_GALLERY_JS, ImageGallery, ShadowStore, shadow_review_html,
)

__all__ = [
    "Charts", "SANITIZE_RULES_PATH", "clean_text", "clean_mojibake", "sanitize_filename",
    "extract_file_text", "tag_at", "parse_tagged", "write_json_atomic",
    "MD_BLOCK_CSS", "CODE_MIRROR_THEME_CSS", "MD_CODE_MIRROR_INIT_JS",
    "MD_LIVE_EDIT_INIT_JS", "MD_LIVE_OVERLAY_JS", "MD_LIVE_CSS", "MD_LIVE_EDIT_CSS",
    "render_graphviz_block", "md_plus_transpiler", "html_to_md", "PORTAL_EDITOR_JS", "PortalEditor",
    "tab_bar_from_state", "TabManager", "CHAT_CSS", "CHAT_VOICE_CSS", "CHAT_VOICE_JS", "CHAT_SCRIPT", "ChatManager",
    "as_name_list", "SettingField", "SettingsError", "SettingsGroup", "SettingsPanel",
    "DATA_BUNDLE_CSS", "DATA_BUNDLE_JS", "DataBundle",
    "PromptBlockLibrary", "prompt_block_picker_html", "PROMPT_BLOCK_JS",
    "THUMB_MAX_SIDE", "IMAGE_SUFFIXES", "FileManager", "new_item_modal_html", "move_modal_html",
    "ensure_thumb_cached", "thumb_data_uri", "register_key_role", "ensure_key_dispatch",
    "IMAGE_GALLERY_JS", "ImageGallery", "ShadowStore", "shadow_review_html",
]
