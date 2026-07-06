"""System tray icon: idle / listening / transcribing states + quit and cleanup toggle."""

from __future__ import annotations

from typing import Callable

import pystray
from PIL import Image, ImageDraw

_STATE_COLORS = {
    "idle": (120, 120, 120),
    "listening": (220, 60, 60),
    "transcribing": (235, 160, 40),
}


def _dot(color: tuple[int, int, int]) -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse((8, 8, 56, 56), fill=color + (255,))
    return img


class Tray:
    def __init__(
        self,
        on_quit: Callable[[], None],
        get_cleanup: Callable[[], bool],
        toggle_cleanup: Callable[[], None],
        open_history: Callable[[], None],
    ) -> None:
        self._images = {state: _dot(color) for state, color in _STATE_COLORS.items()}
        self._state = "idle"
        menu = pystray.Menu(
            pystray.MenuItem(lambda item: f"LocalFlow — {self._state}", None, enabled=False),
            pystray.MenuItem(
                "LLM cleanup",
                lambda icon, item: toggle_cleanup(),
                checked=lambda item: get_cleanup(),
            ),
            pystray.MenuItem("Open history", lambda icon, item: open_history()),
            pystray.MenuItem("Quit", lambda icon, item: on_quit()),
        )
        self._icon = pystray.Icon("localflow", self._images["idle"], "LocalFlow", menu)

    def start(self) -> None:
        self._icon.run_detached()

    def stop(self) -> None:
        self._icon.stop()

    def set_state(self, state: str) -> None:
        self._state = state
        self._icon.icon = self._images[state]
        self._icon.title = f"LocalFlow — {state}"

    def notify(self, message: str) -> None:
        try:
            self._icon.notify(message, "LocalFlow")
        except Exception:
            pass  # notifications are best-effort
