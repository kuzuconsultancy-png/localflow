"""Inject text at the cursor of the focused app: clipboard + Ctrl+V via SendInput.

Always clipboard-paste — never per-character KEYEVENTF_UNICODE typing (slow,
and some apps drop characters). Previous clipboard text is saved and restored.
"""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

import pyperclip

# --- Win32 SendInput plumbing -------------------------------------------------

INPUT_KEYBOARD = 1
KEYEVENTF_KEYUP = 0x0002
VK_CONTROL = 0x11
VK_V = 0x56

ULONG_PTR = ctypes.POINTER(ctypes.c_ulong)


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class MOUSEINPUT(ctypes.Structure):
    # not used, but the union must contain it: sizeof(INPUT) is 40 on x64 and
    # SendInput rejects any other cbSize with ERROR_INVALID_PARAMETER
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUT_UNION)]


def _key_event(vk: int, up: bool = False) -> INPUT:
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.u.ki = KEYBDINPUT(vk, 0, KEYEVENTF_KEYUP if up else 0, 0, None)
    return inp


def _send_ctrl_v() -> None:
    events = (INPUT * 4)(
        _key_event(VK_CONTROL),
        _key_event(VK_V),
        _key_event(VK_V, up=True),
        _key_event(VK_CONTROL, up=True),
    )
    sent = ctypes.windll.user32.SendInput(4, events, ctypes.sizeof(INPUT))
    if sent != 4:
        raise OSError(f"SendInput injected {sent}/4 events (error {ctypes.get_last_error()})")


# --- public API ----------------------------------------------------------------

def inject_text(text: str, restore_clipboard: bool = True) -> None:
    """Paste `text` into the focused app via clipboard + Ctrl+V."""
    if not text:
        return
    previous = None
    if restore_clipboard:
        try:
            previous = pyperclip.paste()
        except pyperclip.PyperclipException:
            previous = None
    pyperclip.copy(text)
    time.sleep(0.05)  # let the clipboard settle before the paste keystroke
    _send_ctrl_v()
    if restore_clipboard and previous is not None:
        time.sleep(0.2)  # give the target app time to read the clipboard
        try:
            pyperclip.copy(previous)
        except pyperclip.PyperclipException:
            pass
