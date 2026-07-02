"""Transcript cleanup: local Ollama LLM pass, with a regex fast path.

Short utterances (< word_threshold) and any Ollama failure fall back to
regex_clean — the app must never crash or stall because the LLM is down.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request

from localflow.config import Config

SYSTEM_PROMPT = (
    "You clean up dictated text. Return ONLY the cleaned dictation — no "
    "preamble, no quotes, no explanation.\n"
    "Rules:\n"
    "- Remove filler words only: um, uh, erm, like, you know.\n"
    "- Fix casing and punctuation.\n"
    "- Keep EVERY sentence, in the same order, with the speaker's own words. "
    "Never drop, add, summarize, reorder, or answer.\n"
    "- Output one paragraph. No line breaks, no lists.\n"
    "Example input: 'um so i think we should uh ship the release tomorrow'\n"
    "Example output: 'So I think we should ship the release tomorrow.'"
)

_FILLER_RE = re.compile(r"\b(?:um+|uh+|erm+|hmm+)\b[,.]?\s*", re.IGNORECASE)

# refusal/meta-speak from small models; reject when it appears in the cleanup
# but not in what the user actually said
_REFUSAL_MARKERS = (
    "i'm sorry", "i am sorry", "i cannot", "i can't", "as an ai",
    "please provide", "your input", "the cleaned dictation",
)


def regex_clean(text: str) -> str:
    """Light local cleanup: drop standalone fillers, fix first cap + trailing period."""
    text = _FILLER_RE.sub("", text).strip()
    text = re.sub(r"\s{2,}", " ", text)
    text = re.sub(r"^[,.\s]+", "", text)  # fillers at the start leave stray punctuation
    if not text:
        return ""
    text = text[0].upper() + text[1:]
    if text[-1] not in ".!?":
        text += "."
    return text


def ollama_clean(text: str, cfg: Config) -> str:
    """Cleanup via local Ollama. Raises on failure — callers use clean() instead."""
    payload = json.dumps({
        "model": cfg.ollama_model,
        "system": SYSTEM_PROMPT,
        "prompt": text,
        "stream": False,
        "keep_alive": "30m",  # keep the model warm between dictations
        "options": {"temperature": 0.1},
    }).encode()
    req = urllib.request.Request(
        f"{cfg.ollama_url}/api/generate",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    # generous timeout: first call after idle loads the model into RAM
    with urllib.request.urlopen(req, timeout=60) as resp:
        body = json.load(resp)
    cleaned = (body.get("response") or "").strip().strip('"').strip()
    return cleaned


def clean(text: str, cfg: Config) -> str:
    """Main entry: fast path for short utterances, Ollama otherwise, never raises."""
    if not text:
        return ""
    if not cfg.cleanup_enabled or len(text.split()) < cfg.word_threshold:
        return regex_clean(text)
    try:
        cleaned = ollama_clean(text, cfg)
        # a cleanup pass that empties, balloons, or shrinks the text dropped content
        words_in, words_out = len(regex_clean(text).split()), len(cleaned.split())
        plausible = cleaned and len(cleaned) < len(text) * 3 and words_out >= words_in * 0.6
        refused = any(m in cleaned.lower() and m not in text.lower() for m in _REFUSAL_MARKERS)
        if plausible and not refused:
            return cleaned
        print("[localflow] ollama returned implausible cleanup — using regex fallback")
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
        print(f"[localflow] ollama unreachable ({exc.__class__.__name__}) — using regex fallback")
    return regex_clean(text)
