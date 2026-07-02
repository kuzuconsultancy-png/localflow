"""Speech-to-text via faster-whisper (CTranslate2), fully local."""

from __future__ import annotations

import numpy as np

from localflow.config import Config


def resolve_device(device: str) -> tuple[str, str]:
    """Return (device, compute_type): CUDA float16 when available, else CPU int8."""
    if device == "cpu":
        return "cpu", "int8"
    if device == "cuda":
        return "cuda", "float16"
    # auto
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except Exception:
        pass
    return "cpu", "int8"


class Transcriber:
    """Wraps a warm faster-whisper model; loads once at startup."""

    def __init__(self, cfg: Config) -> None:
        from faster_whisper import WhisperModel  # heavy import, keep local

        device, compute_type = resolve_device(cfg.device)
        print(f"[localflow] loading whisper model {cfg.whisper_model!r} on {device} ({compute_type})...")
        self.model = WhisperModel(cfg.whisper_model, device=device, compute_type=compute_type)
        # ".en" models are English-only; multilingual models honor cfg.language ("" = auto)
        self.language = "en" if cfg.whisper_model.endswith(".en") else (cfg.language or None)
        print("[localflow] whisper ready")

    def transcribe(self, audio: np.ndarray) -> str:
        """float32 mono 16kHz audio → raw transcript ('' when VAD finds no speech)."""
        if len(audio) < 1600:  # <0.1s — nothing to do
            return ""
        segments, _info = self.model.transcribe(
            audio,
            language=self.language,
            beam_size=1,  # latency over marginal accuracy
            vad_filter=True,  # Silero VAD: silence never becomes hallucinated text
            condition_on_previous_text=False,
        )
        return " ".join(seg.text.strip() for seg in segments).strip()
