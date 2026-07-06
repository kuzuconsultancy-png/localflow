"""Append-only dictation history, stored locally as plain text.

One line per dictation, timestamped, in `history.txt` next to the app. The
file never leaves the machine (same privacy stance as everything else here);
delete it to clear the history, or set `save_history = false` to stop writing.
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

HISTORY_PATH = Path("history.txt")


def append(text: str, path: Path = HISTORY_PATH) -> None:
    """Append one dictation with a timestamp. Best-effort; never raises."""
    if not text:
        return
    try:
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with path.open("a", encoding="utf-8") as f:
            f.write(f"[{stamp}] {text}\n")
    except Exception as exc:
        print(f"[localflow] could not write history: {exc}")


def open_file(path: Path = HISTORY_PATH) -> None:
    """Open the history file in the OS default text viewer (Notepad on Windows)."""
    try:
        if not path.exists():
            path.write_text("", encoding="utf-8")
        if sys.platform == "win32":
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception as exc:
        print(f"[localflow] could not open history: {exc}")
