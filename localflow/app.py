"""LocalFlow orchestrator: hotkey → record → transcribe → (pipeline grows per phase)."""

from __future__ import annotations

import argparse
import sys
import threading

from pynput import keyboard

from localflow import history
from localflow import sounds
from localflow.audio import SAMPLE_RATE, Recorder, save_wav
from localflow.cleanup import clean
from localflow.config import Config, load_config
from localflow.inject import inject_text
from localflow.overlay import Overlay
from localflow.stt import Transcriber
from localflow.tray import Tray

_LISTENING = ("Listening…", "#e03c3c")
_TRANSCRIBING = ("Transcribing…", "#eba028")


def _keyset(*names: str) -> set:
    """Build a set of the pynput Keys that exist on this platform."""
    return {getattr(keyboard.Key, n) for n in names if hasattr(keyboard.Key, n)}


# A modifier name in the config maps to every left/right/generic variant that
# pynput might report for it, so "alt" matches whichever Alt the OS delivers.
MODIFIER_ALIASES = {
    "ctrl": _keyset("ctrl", "ctrl_l", "ctrl_r"),
    "alt": _keyset("alt", "alt_l", "alt_r", "alt_gr"),
    "shift": _keyset("shift", "shift_l", "shift_r"),
    "cmd": _keyset("cmd", "cmd_l", "cmd_r"),
    "win": _keyset("cmd", "cmd_l", "cmd_r"),
}


def resolve_hotkey(name: str) -> keyboard.Key | keyboard.KeyCode:
    """Map a single config token like 'ctrl_r' or 'f9' or 'j' to a pynput key."""
    special = getattr(keyboard.Key, name, None)
    if special is not None:
        return special
    if len(name) == 1:
        return keyboard.KeyCode.from_char(name)
    raise ValueError(f"unknown hotkey {name!r} — use a pynput key name or single character")


class Hotkey:
    """A push-to-talk binding: a trigger key plus zero or more held modifiers.

    Config syntax is 'alt+w', 'ctrl+alt+w', or a bare 'ctrl_r' / 'f9' / 'j'.
    Recording runs while the trigger and every modifier are down together, and
    stops the moment any of them is released.
    """

    def __init__(self, spec: str) -> None:
        parts = [p.strip().lower() for p in spec.split("+") if p.strip()]
        if not parts:
            raise ValueError(f"empty hotkey {spec!r}")
        *mods, trigger = parts
        for m in mods:
            if m not in MODIFIER_ALIASES:
                raise ValueError(f"unknown modifier {m!r} in hotkey {spec!r}")
        self.spec = spec
        self.mods = mods
        self.trigger = resolve_hotkey(trigger)
        # Alt+letter on Windows can deliver a vk-only KeyCode (char=None); for
        # A-Z/0-9 the vk equals the uppercase ASCII code, so match on that too.
        self.trigger_vk = ord(trigger.upper()) if len(trigger) == 1 and trigger.isalnum() else None
        self._held: set[str] = set()

    def track(self, key, pressed: bool) -> None:
        """Update which required modifiers are currently down."""
        for name in self.mods:
            if key in MODIFIER_ALIASES[name]:
                self._held.add(name) if pressed else self._held.discard(name)

    def is_trigger(self, key) -> bool:
        if key == self.trigger:
            return True
        return self.trigger_vk is not None and getattr(key, "vk", None) == self.trigger_vk

    def is_required_mod(self, key) -> bool:
        return any(key in MODIFIER_ALIASES[name] for name in self.mods)

    def mods_held(self) -> bool:
        return all(name in self._held for name in self.mods)


class App:
    def __init__(self, cfg: Config, capture_test: bool = False) -> None:
        self.cfg = cfg
        self.capture_test = capture_test
        self.recorder = Recorder()
        self.hotkey = Hotkey(cfg.hotkey)
        self.quit_hotkey = Hotkey(cfg.quit_hotkey) if cfg.quit_hotkey else None
        self.listener: keyboard.Listener | None = None
        self.overlay = Overlay() if cfg.overlay and not capture_test else None
        self.transcriber = None if capture_test else Transcriber(cfg)
        self.tray = None if capture_test else Tray(
            on_quit=self.stop,
            get_cleanup=lambda: self.cfg.cleanup_enabled,
            toggle_cleanup=lambda: setattr(self.cfg, "cleanup_enabled", not self.cfg.cleanup_enabled),
            open_history=history.open_file,
        )

    # -- hotkey handling ----------------------------------------------------
    def _on_press(self, key) -> None:
        self.hotkey.track(key, True)
        if self.quit_hotkey is not None:
            self.quit_hotkey.track(key, True)
            if self.quit_hotkey.is_trigger(key) and self.quit_hotkey.mods_held():
                print("[localflow] quit hotkey — exiting")
                self.stop()
                return
        # key-repeat fires on_press continuously while held; only act once
        if self.hotkey.is_trigger(key) and self.hotkey.mods_held() and not self.recorder.recording:
            try:
                self.recorder.start()
            except Exception as exc:
                msg = f"microphone unavailable: {exc}"
                print(f"[localflow] {msg}")
                if self.tray:
                    self.tray.notify(msg)
                return
            if self.cfg.start_sound:
                sounds.record_start()
            if self.tray:
                self.tray.set_state("listening")
            if self.overlay:
                self.overlay.show(*_LISTENING)
            print("[localflow] recording... (release to stop)")

    def _on_release(self, key) -> None:
        # releasing the trigger OR any held modifier ends the utterance
        ends = self.hotkey.is_trigger(key) or self.hotkey.is_required_mod(key)
        self.hotkey.track(key, False)
        if self.quit_hotkey is not None:
            self.quit_hotkey.track(key, False)
        if ends and self.recorder.recording:
            audio = self.recorder.stop()
            if self.cfg.start_sound:
                sounds.record_stop()
            # process off the listener thread so the hotkey stays responsive
            threading.Thread(target=self._handle_audio, args=(audio,), daemon=True).start()

    # -- pipeline -----------------------------------------------------------
    def _handle_audio(self, audio) -> None:
        seconds = len(audio) / SAMPLE_RATE
        print(f"[localflow] captured {seconds:.1f}s of audio")
        if self.capture_test:
            path = save_wav(audio, "debug_capture.wav")
            print(f"[localflow] wrote {path.resolve()}")
            self.stop()
            return
        if self.tray:
            self.tray.set_state("transcribing")
        if self.overlay:
            self.overlay.show(*_TRANSCRIBING)
        try:
            transcript = self.transcriber.transcribe(audio)
            if not transcript:
                print("[localflow] no speech detected")
                return
            print(f"[localflow] transcript: {transcript}")
            cleaned = clean(transcript, self.cfg)
            if cleaned != transcript:
                print(f"[localflow] cleaned:    {cleaned}")
            # hide before pasting so the popup can't be the focused window
            if self.overlay:
                self.overlay.hide()
            inject_text(cleaned, restore_clipboard=self.cfg.restore_clipboard)
            print("[localflow] injected at cursor")
            if self.cfg.save_history:
                history.append(cleaned)
        finally:
            if self.tray:
                self.tray.set_state("idle")
            if self.overlay:
                self.overlay.hide()

    # -- lifecycle ----------------------------------------------------------
    def run(self) -> None:
        mode = "capture test — speak once" if self.capture_test else "running"
        quit_hint = f"{self.cfg.quit_hotkey} to quit" if self.cfg.quit_hotkey else "quit from the tray icon"
        print(f"[localflow] {mode}. Hold {self.cfg.hotkey} to dictate, {quit_hint}.")
        if self.tray:
            self.tray.start()
        self.listener = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
        self.listener.start()
        self.listener.join()

    def stop(self) -> None:
        if self.listener is not None:
            self.listener.stop()
        if self.tray:
            self.tray.stop()
        if self.overlay:
            self.overlay.stop()


def main() -> None:
    parser = argparse.ArgumentParser(prog="localflow", description="Fully local push-to-talk dictation.")
    parser.add_argument("--capture-test", action="store_true",
                        help="record one utterance to debug_capture.wav and exit (no transcription)")
    args = parser.parse_args()

    cfg = load_config()
    try:
        App(cfg, capture_test=args.capture_test).run()
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
