# LocalFlow

Fully local push-to-talk dictation for Windows — a WhisperFlow clone where **nothing leaves your machine**.

Hold a hotkey anywhere in Windows → speak → release → your words appear at the cursor, cleaned up (fillers stripped, punctuation fixed). Speech-to-text runs locally via faster-whisper; the cleanup pass runs locally via Ollama. The only network traffic is `localhost`.

## Install (from zero)

1. **Python 3.11+** — check with `python --version`.
2. **Dependencies:**
   ```
   pip install -r requirements.txt
   ```
3. **Ollama** (for the LLM cleanup pass — optional but recommended):
   ```
   winget install Ollama.Ollama
   ollama pull qwen2.5:1.5b
   ```
   Without Ollama the app still works; cleanup falls back to a lighter regex pass.
4. **First run** downloads the Whisper model (`base.en`, ~74 MB) to `~/.cache/huggingface`.

## Run

```
run.bat            (or: python -m localflow)
```

- Hold **right Ctrl** (configurable), speak, release. The cleaned text pastes into whatever app has focus.
- A small **"Listening…"** popup (bottom-center) confirms recording; it flips to **"Transcribing…"**, then vanishes. Disable with `overlay = false`.
- Tray icon shows state: grey = idle, red = listening, orange = transcribing. Right-click to toggle LLM cleanup, **open your dictation history**, or quit.
- **Quit** from the tray icon (right-click → Quit). For a keyboard quit, set `quit_hotkey` (e.g. `ctrl+alt+q`); there is no quit key by default, so a stray Esc can't close the app.
- Mic check without transcription: `python -m localflow --capture-test` records one utterance to `debug_capture.wav`.

## Auto-start at login

Double-click **`install-autostart.bat`** once. It drops a shortcut in your Windows Startup folder so LocalFlow launches **silently** (no console window, via `pythonw`) every time you log in — you never have to run `run.bat` yourself again. To undo, press `Win+R`, type `shell:startup`, and delete `LocalFlow.lnk`.

## Config

`config.toml` is created next to the app on first run:

| Key | Default | Meaning |
|---|---|---|
| `hotkey` | `ctrl_r` | Push-to-talk key: pynput name, single character, or a modifier combo like `alt+w` / `ctrl+alt+w` |
| `quit_hotkey` | `""` | Optional quit shortcut (same syntax as `hotkey`); empty = quit only from the tray icon |
| `whisper_model` | `base.en` | `tiny.en`/`base.en`/`small.en`/`medium.en`/`large-v3`. `.en` = English-only; for Dutch use a multilingual model (e.g. `base`) + `language = "nl"` |
| `language` | `en` | Ignored by `.en` models; `""` = auto-detect on multilingual models |
| `device` | `auto` | CUDA float16 when available, else CPU int8 |
| `ollama_model` | `qwen2.5:1.5b` | Cleanup model. Measured on this CPU: qwen2.5:1.5b ~3 s warm; phi4-mini ~38 s and rewrites wording — not recommended |
| `cleanup_enabled` | `true` | LLM cleanup on/off (also toggleable from the tray) |
| `word_threshold` | `10` | Transcripts under this many words skip the LLM (regex cleanup, near-instant) |
| `restore_clipboard` | `true` | Restore previous clipboard text ~200 ms after pasting |
| `start_sound` | `true` | Beep cues on record start/stop |
| `overlay` | `true` | Small on-screen "Listening…"/"Transcribing…" popup while dictating |
| `save_history` | `true` | Log each dictation to a local `history.txt` (open it from the tray menu) |

## How it works

```
hold hotkey ── sounddevice records 16 kHz mono ── release
  └→ faster-whisper (Silero VAD gates silence) → raw transcript
      └→ <10 words: regex cleanup (instant)
         ≥10 words: Ollama qwen2.5:1.5b strips fillers, fixes punctuation
             (falls back to regex if Ollama is down, refuses, or mangles the text)
          └→ clipboard + Ctrl+V via Win32 SendInput → text at cursor
              └→ previous clipboard restored
```

Measured on this machine (CPU-only): 7.4 s of speech transcribes in ~2.8 s; warm cleanup adds ~3 s for longer dictations, ~0 s for short ones.

## Privacy notes

- No cloud calls — audio, transcript, and cleanup never leave the machine. Verify with any network monitor: only `localhost:11434` traffic (Ollama).
- Injection briefly uses the clipboard; previous **text** contents are restored (images/files on the clipboard can't be preserved and are lost).
- The mic is only open while the hotkey is held.
- With `save_history = true`, dictations are logged in plaintext to `history.txt` on your machine (never uploaded). Delete the file to clear it, or set `save_history = false` to keep no record.

## Manual test checklist

Automated coverage: `python -m tests.test_pipeline` (fixture WAV → STT → cleanup, asserts fillers are stripped). What still needs a human — mic + focus:

- [ ] `python -m localflow --capture-test` → speak → `debug_capture.wav` plays back your voice
- [ ] Notepad focused: hold right Ctrl, say "um testing one two three", release → clean text appears
- [ ] Browser address/search field: same — text lands in the field
- [ ] VS Code editor: same — text lands at the cursor
- [ ] Copy something first → dictate → Ctrl+V afterwards pastes the *original* clipboard again
- [ ] Hold the hotkey in silence → release → nothing is injected (VAD)
- [ ] Quit Ollama → dictate ≥10 words → regex-cleaned text still appears (fallback)

## Troubleshooting

- **Nothing pastes** — some elevated/admin windows reject synthetic input from non-elevated apps; try a normal window.
- **Slow first cleanup** — the Ollama model cold-loads into RAM (can take 30–60 s once); it stays warm for 30 min after each use.
- **Wrong words** — bump `whisper_model` to `small.en` (slower, more accurate).
- **Hotkey clashes** — set `hotkey = "f9"` (tap-hold F9) or any pynput key name.
