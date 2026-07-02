"""Short audio cues for record start/stop. winsound.Beep is blocking, so thread it."""

from __future__ import annotations

import sys
import threading


def _beep(freq: int, ms: int) -> None:
    if sys.platform != "win32":
        return
    import winsound

    threading.Thread(target=winsound.Beep, args=(freq, ms), daemon=True).start()


def record_start() -> None:
    _beep(880, 70)


def record_stop() -> None:
    _beep(520, 70)
