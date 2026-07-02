"""Microphone capture: buffer frames in memory while the hotkey is held."""

from __future__ import annotations

import threading
import wave
from pathlib import Path

import numpy as np
import sounddevice as sd

SAMPLE_RATE = 16_000  # what Whisper expects


class Recorder:
    """Push-to-talk recorder. start() opens the mic, stop() returns float32 mono audio."""

    def __init__(self) -> None:
        self._frames: list[np.ndarray] = []
        self._stream: sd.InputStream | None = None
        self._lock = threading.Lock()

    @property
    def recording(self) -> bool:
        return self._stream is not None

    def start(self) -> None:
        with self._lock:
            if self._stream is not None:
                return
            self._frames = []
            self._stream = sd.InputStream(
                samplerate=SAMPLE_RATE,
                channels=1,
                dtype="float32",
                callback=self._on_audio,
            )
            self._stream.start()

    def _on_audio(self, indata: np.ndarray, frames: int, time, status) -> None:
        self._frames.append(indata.copy())

    def stop(self) -> np.ndarray:
        """Close the mic and return everything captured since start()."""
        with self._lock:
            if self._stream is None:
                return np.zeros(0, dtype=np.float32)
            self._stream.stop()
            self._stream.close()
            self._stream = None
            if not self._frames:
                return np.zeros(0, dtype=np.float32)
            audio = np.concatenate(self._frames).flatten()
            self._frames = []
            return audio


def save_wav(audio: np.ndarray, path: str | Path) -> Path:
    """Write float32 audio as 16-bit PCM WAV (debug/testing helper)."""
    path = Path(path)
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())
    return path


def load_wav(path: str | Path) -> np.ndarray:
    """Read a 16-bit PCM WAV back to float32 mono (testing helper)."""
    with wave.open(str(path), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32767.0
        if wf.getnchannels() == 2:
            audio = audio.reshape(-1, 2).mean(axis=1)
    return audio
