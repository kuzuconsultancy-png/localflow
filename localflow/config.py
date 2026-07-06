"""Config loading for LocalFlow.

Reads config.toml from the current working directory; writes one with
commented defaults on first run so behavior is always config-driven.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG_PATH = Path("config.toml")

DEFAULT_TOML = """\
# LocalFlow configuration — edit and restart to apply.

# Push-to-talk key, held while speaking. pynput key names:
# "ctrl_r", "alt_r", "f9", "scroll_lock", ... or a single character.
# Combine a modifier with a key using "+": "alt+w", "ctrl+alt+w", "shift+space".
# Modifiers: ctrl / alt / shift / win. Recording runs while all keys are held.
hotkey = "ctrl_r"

# Optional shortcut to quit (same syntax as `hotkey`, e.g. "ctrl+alt+q").
# Empty = no quit key; quit from the tray icon instead (right-click → Quit).
# A bare key like Esc is easy to hit by accident and would silently close the
# app, so there is no keyboard quit unless you set one here.
quit_hotkey = ""

# faster-whisper model: tiny.en / base.en / small.en / medium.en / large-v3
# ".en" models are English-only. For Dutch use a multilingual one (e.g. "base")
# and set language = "nl" (or "" for auto-detect).
whisper_model = "base.en"
language = "en"

# "auto" picks CUDA when available, else CPU. Or force "cpu" / "cuda".
device = "auto"

# Ollama cleanup pass (strip fillers, fix punctuation). Fully local.
# qwen2.5:1.5b measured ~3s warm on CPU here; bigger models are noticeably
# slower (phi4-mini ~38s) without better filler-stripping.
ollama_url = "http://localhost:11434"
ollama_model = "qwen2.5:1.5b"
cleanup_enabled = true

# Transcripts under this many words skip Ollama (regex cleanup only) for speed.
word_threshold = 10

# Restore previous clipboard contents ~200ms after pasting the dictation.
restore_clipboard = true

# Short beep on record start/stop.
start_sound = true

# Small on-screen "Listening…" / "Transcribing…" popup while dictating.
overlay = true

# Log each dictation to a local history.txt (open it from the tray menu).
# Stays on your machine; delete history.txt to clear it, or set false to stop.
save_history = true
"""


@dataclass
class Config:
    hotkey: str = "ctrl_r"
    quit_hotkey: str = ""
    whisper_model: str = "base.en"
    language: str = "en"
    device: str = "auto"
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "qwen2.5:1.5b"
    cleanup_enabled: bool = True
    word_threshold: int = 10
    restore_clipboard: bool = True
    start_sound: bool = True
    overlay: bool = True
    save_history: bool = True


def load_config(path: Path = CONFIG_PATH) -> Config:
    """Load config.toml, creating it with defaults on first run."""
    if not path.exists():
        path.write_text(DEFAULT_TOML, encoding="utf-8")
        print(f"[localflow] wrote default config to {path.resolve()}")
    with path.open("rb") as f:
        data = tomllib.load(f)
    known = {k: v for k, v in data.items() if k in Config.__dataclass_fields__}
    unknown = set(data) - set(known)
    if unknown:
        print(f"[localflow] ignoring unknown config keys: {', '.join(sorted(unknown))}")
    return Config(**known)
