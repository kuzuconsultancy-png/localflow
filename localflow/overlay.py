"""Small on-screen popup that confirms a hotkey press started recording.

Tkinter must own a single thread for all its widgets, so the overlay runs
its own thread with its own mainloop. Other threads never touch Tk directly:
they drop ('show'/'hide'/'stop') messages on a queue that the Tk thread
drains on a timer.

The window is borderless, always-on-top, and — critically — marked
WS_EX_NOACTIVATE on Windows so it can never steal keyboard focus from the
field the dictation is about to be pasted into. If tkinter is unavailable
the overlay degrades to a no-op and the rest of the app is unaffected.
"""

from __future__ import annotations

import queue
import sys
import threading


class Overlay:
    def __init__(self) -> None:
        self._q: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    # -- public API (safe to call from any thread) --------------------------
    def show(self, text: str, color: str) -> None:
        self._q.put(("show", text, color))

    def hide(self) -> None:
        self._q.put(("hide",))

    def stop(self) -> None:
        self._q.put(("stop",))

    # -- Tk thread ----------------------------------------------------------
    def _run(self) -> None:
        try:
            import tkinter as tk

            root = tk.Tk()
            root.withdraw()  # hide the implicit root window; we only use the pill
            win = tk.Toplevel(root)
            win.overrideredirect(True)  # borderless, no taskbar entry
            win.attributes("-topmost", True)
            try:
                win.attributes("-alpha", 0.92)
            except tk.TclError:
                pass

            frame = tk.Frame(win, bg="#1e1e1e", padx=14, pady=8)
            frame.pack()
            self._dot = tk.Label(frame, text="●", fg="#e03c3c", bg="#1e1e1e",
                                 font=("Segoe UI", 12))
            self._dot.pack(side="left")
            self._label = tk.Label(frame, text="", fg="#f0f0f0", bg="#1e1e1e",
                                   font=("Segoe UI", 11))
            self._label.pack(side="left", padx=(8, 0))

            win.withdraw()
            self._no_activate(win)
            self._root, self._win = root, win
            self._after_id = root.after(50, self._poll)
            root.mainloop()
            # mainloop exited via quit() in _poll; destroy and drop every Tk
            # reference here, on the thread that owns them, so nothing is
            # finalized on the main thread (that triggers Tcl_AsyncDelete).
            root.destroy()
            self._root = self._win = self._dot = self._label = None
        except Exception as exc:  # no display / Tk unavailable — degrade to no-op
            print(f"[localflow] overlay disabled: {exc}")

    def _no_activate(self, win) -> None:
        """Stop the pill from ever taking keyboard focus (Windows only)."""
        if sys.platform != "win32":
            return
        try:
            import ctypes

            GWL_EXSTYLE = -20
            WS_EX_NOACTIVATE = 0x08000000
            WS_EX_TOOLWINDOW = 0x00000080
            user32 = ctypes.windll.user32
            hwnd = user32.GetParent(win.winfo_id()) or win.winfo_id()
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE,
                                  style | WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW)
        except Exception:
            pass  # best-effort; the popup still works, it just might grab focus

    def _position(self) -> None:
        win = self._win
        win.update_idletasks()
        x = (win.winfo_screenwidth() - win.winfo_width()) // 2
        y = win.winfo_screenheight() - win.winfo_height() - 120  # above the taskbar
        win.geometry(f"+{x}+{y}")

    def _poll(self) -> None:
        try:
            while True:
                msg = self._q.get_nowait()
                if msg[0] == "show":
                    _, text, color = msg
                    self._dot.config(fg=color)
                    self._label.config(text=text)
                    self._win.deiconify()
                    self._position()
                elif msg[0] == "hide":
                    self._win.withdraw()
                elif msg[0] == "stop":
                    self._root.after_cancel(self._after_id)
                    self._root.quit()  # break mainloop; _run destroys the root
                    return
        except queue.Empty:
            pass
        self._after_id = self._root.after(50, self._poll)
