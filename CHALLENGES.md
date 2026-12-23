# Engineering Challenges, Optimizations & Solutions

## Overview & Highlights (What Works Great)

- **Fully Local on 8GB VRAM**: Runs end-to-end voice recognition, local LLM inference, TTS, and desktop automation on an 8GB RTX 3050 with zero paid API costs.
- **Hybrid Routing Architecture**: Deterministic regex and local tools handle time, weather, YouTube, media, cursor actions, and WhatsApp drafting at `0.00s` LLM latency, falling back to Ollama (`qwen3:8b`) only for open-ended conversation.
- **Privacy-First & Safe Automation**: `memory.json` is gitignored (with `memory.example.json` provided), `pyautogui.FAILSAFE = True` acts as an immediate corner kill-switch, and WhatsApp requires explicit `"yes"` / `"send"` confirmation before pressing Enter.
- **Synced Dark-Mode UI**: `jarvis_ui.py` emits and displays `YOU:` and `ECHO:` text right as transcription finishes and right before TTS playback begins.

## Latency & VRAM Optimizations (Before vs. After)

| Component | Before | After | Impact |
| --- | --- | --- | --- |
| Whisper Transcription (`small`) | CPU `int8` (~`0.68s–0.70s`) | GPU CUDA `float16` (~`0.35s–0.47s`) | ~2x faster STT |
| Ollama Inference (`qwen3:8b`) | Cold-start (~`24.06s`) | Warm (~`6.53s`) + `keep_alive: 0` on model swaps | Prevents 8GB VRAM overflow |
| Local Tool Shortcuts | Routed through LLM | `0.00s` LLM latency (time, weather, YouTube, media, cursor, WhatsApp) | Instant execution |
| Piper TTS Playback | — | `~0.17s–0.33s` | Consistent low-latency speech |

## Problems Encountered & How We Solved Them

- **Follow-up window expiring during slow LLM turns**: Reset the 15-second `conversation_active_until` timer right after TTS `speak()` finishes (as well as when a wake word is heard) instead of letting Ollama inference time consume the active window.
- **VRAM collision with local vision (`qwen2.5vl:3b` 500 error)**: Testing confirmed `qwen2.5vl:3b` returned `200 OK` standalone once `qwen3:8b` was unloaded (`ollama stop qwen3:8b`), so on-demand vision uses `keep_alive: 0` and was intentionally parked as optional to keep the 8GB RTX 3050 dedicated to fast voice + `qwen3:8b`.
- **WhatsApp Web duplicate tabs & missed Enter presses**: Upgraded `draft_whatsapp()` to focus the already-open WhatsApp Web Chrome window via `pygetwindow`, focus and clear the search bar (`ctrl+alt+/` then `ctrl+a` + `backspace`), search saved contacts by stripped phone digits (falling back to spoken names for groups), and re-focus Chrome before pressing Enter on confirmation.
- **Rigid regex causing commands to fall through to Ollama**: Loosened regex patterns in `handle_local_command()` for natural WhatsApp phrasings (e.g., `"send message to <name> on whatsapp saying <msg>"`, group names) and cursor controls (allowing optional `"my"` / `"the"`, plus `"please"` / `"here"` on clicks).
- **YouTube opening search results instead of playing**: Added `play_youtube()` to resolve the first `videoId` and open `watch?v=<id>&autoplay=1` for `"play <query>"`, while keeping `"search <query> on youtube"` on the search results page.
- **`memory.json` schema mismatch**: Restructured `memory.json` handling into a consistent `{"items": [...], "contacts": {...}}` JSON object so saved memories and contact numbers load reliably.
