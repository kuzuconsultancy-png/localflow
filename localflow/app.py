"""LocalFlow orchestrator: hotkey → record → transcribe → (pipeline grows per phase)."""

from __future__ import annotations

import argparse
import sys
import threading

from pynput import keyboard

from localflow.audio import SAMPLE_RATE, Recorder, save_wav
from localflow.cleanup import clean
from localflow.config import Config, load_config
from localflow.inject import inject_text
from localflow.stt import Transcriber


def resolve_hotkey(name: str) -> keyboard.Key | keyboard.KeyCode:
    """Map a config string like 'ctrl_r' or 'f9' or 'j' to a pynput key."""
    special = getattr(keyboard.Key, name, None)
    if special is not None:
        return special
    if len(name) == 1:
        return keyboard.KeyCode.from_char(name)
    raise ValueError(f"unknown hotkey {name!r} — use a pynput key name or single character")


class App:
    def __init__(self, cfg: Config, capture_test: bool = False) -> None:
        self.cfg = cfg
        self.capture_test = capture_test
        self.recorder = Recorder()
        self.hotkey = resolve_hotkey(cfg.hotkey)
        self.listener: keyboard.Listener | None = None
        self.transcriber = None if capture_test else Transcriber(cfg)

    # -- hotkey handling ----------------------------------------------------
    def _on_press(self, key) -> None:
        # key-repeat fires on_press continuously while held; only act once
        if key == self.hotkey and not self.recorder.recording:
            self.recorder.start()
            print("[localflow] recording... (release to stop)")

    def _on_release(self, key) -> None:
        if key == self.hotkey and self.recorder.recording:
            audio = self.recorder.stop()
            # process off the listener thread so the hotkey stays responsive
            threading.Thread(target=self._handle_audio, args=(audio,), daemon=True).start()
        elif key == keyboard.Key.esc:
            print("[localflow] esc — exiting")
            self.stop()

    # -- pipeline -----------------------------------------------------------
    def _handle_audio(self, audio) -> None:
        seconds = len(audio) / SAMPLE_RATE
        print(f"[localflow] captured {seconds:.1f}s of audio")
        if self.capture_test:
            path = save_wav(audio, "debug_capture.wav")
            print(f"[localflow] wrote {path.resolve()}")
            self.stop()
            return
        transcript = self.transcriber.transcribe(audio)
        if not transcript:
            print("[localflow] no speech detected")
            return
        print(f"[localflow] transcript: {transcript}")
        cleaned = clean(transcript, self.cfg)
        if cleaned != transcript:
            print(f"[localflow] cleaned:    {cleaned}")
        inject_text(cleaned, restore_clipboard=self.cfg.restore_clipboard)
        print("[localflow] injected at cursor")

    # -- lifecycle ----------------------------------------------------------
    def run(self) -> None:
        mode = "capture test — speak once" if self.capture_test else "running"
        print(f"[localflow] {mode}. Hold {self.cfg.hotkey} to dictate, Esc to quit.")
        self.listener = keyboard.Listener(on_press=self._on_press, on_release=self._on_release)
        self.listener.start()
        self.listener.join()

    def stop(self) -> None:
        if self.listener is not None:
            self.listener.stop()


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
