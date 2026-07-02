"""End-to-end pipeline test: fixture WAV → STT → cleanup.

Run from the repo root:  python -m tests.test_pipeline
No pytest needed; exits non-zero on failure. Requires the fixture at
tests/fixtures/hello.wav (Windows TTS speaking a known filler-laden sentence).
"""

from __future__ import annotations

import re
import sys
import time

from localflow.audio import load_wav
from localflow.cleanup import clean, regex_clean
from localflow.config import Config
from localflow.stt import Transcriber

FIXTURE = "tests/fixtures/hello.wav"
# what the TTS fixture says (fillers included on purpose)
EXPECTED_WORDS = ("local", "flow", "test", "quick", "brown", "fox", "lazy", "dog")
FILLER_RE = re.compile(r"\b(?:um+|uh+)\b", re.IGNORECASE)


def main() -> int:
    cfg = Config()  # defaults; does not read/write config.toml
    failures: list[str] = []

    audio = load_wav(FIXTURE)
    assert len(audio) > 16_000, "fixture too short — regenerate it"
    print(f"fixture: {len(audio) / 16_000:.1f}s")

    transcriber = Transcriber(cfg)  # model load happens here, not timed below
    t0 = time.time()
    transcript = transcriber.transcribe(audio)
    print(f"transcript ({time.time() - t0:.1f}s): {transcript!r}")
    if not transcript:
        failures.append("empty transcript")
    for word in EXPECTED_WORDS:
        if word not in transcript.lower():
            failures.append(f"transcript missing {word!r}")

    t0 = time.time()
    cleaned = clean(transcript, cfg)
    print(f"cleaned ({time.time() - t0:.1f}s): {cleaned!r}")
    if not cleaned:
        failures.append("empty cleaned output")
    if FILLER_RE.search(cleaned):
        failures.append("fillers survived cleanup")

    # regex path must also strip fillers (this is the no-Ollama fallback)
    fallback = regex_clean(transcript)
    if FILLER_RE.search(fallback):
        failures.append("fillers survived regex_clean")

    if failures:
        print("\nFAIL:")
        for f in failures:
            print(f"  - {f}")
        return 1
    # ASCII only: the Windows console is cp1252 and chokes on arrows
    print("\nPASS: capture -> transcribe -> clean pipeline verified")
    return 0


if __name__ == "__main__":
    sys.exit(main())
