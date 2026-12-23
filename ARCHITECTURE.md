# Architecture

## Voice Pipeline

```text
Mic (16kHz PCM)
  │
  ▼
Whisper CUDA (faster-whisper small, float16)
  │
  ▼
Wake Word & Active Window (openWakeWord + 15s follow-up timer)
  │
  ▼
Hybrid Router (handle_local_command)
  ├──► Local Tool (0.00s LLM: time, weather, YouTube, WhatsApp, media, cursor, screen)
  └──► Ollama (qwen3:8b conversational fallback)
  │
  ▼
TTS + UI Sync (emit_status before speak() + Piper TTS + barge-in listener)
```

1. **Audio Capture**: `sounddevice.InputStream` reads `1280`-sample chunks at `16kHz`. `openWakeWord` (`hey_jarvis`) or RMS speech energy triggers `record_audio()` with silence-grace termination.
2. **Transcription**: On Windows, `nvidia\cublas\bin` and `nvidia\cudnn\bin` inside `venv\Lib\site-packages` are registered via `os.add_dll_directory()` and `PATH` before importing `faster_whisper`. `load_whisper_model()` loads `small` on `cuda` (`float16`), falling back to `cpu` (`int8`) only on error.
3. **Wake Word & Follow-Up Window**: If triggered without the wake word outside the active window, `has_echo_wake_word()` verifies `"echo"` in the transcript (logging ignored transcripts). `conversation_active_until = time.time() + 15.0` resets right when a wake word is heard and right after TTS `speak()` finishes so slow LLM responses do not eat the follow-up window.
4. **Hybrid Router**: `handle_local_command()` matches deterministic commands first (`0.00s` LLM latency). Anything unmatched routes to `ask_ollama()` (`qwen3:8b`).
5. **TTS & UI Sync**: `process_command()` emits `YOU: <text>` immediately after transcription and `ECHO: <reply>` immediately before `speak()`, syncing `jarvis_ui.py` text with Piper audio playback while `_listen_for_barge_in()` monitors for `"stop"` / `"cancel"`.

## VRAM & Safety Decisions

- **Vision Model Unloading (`keep_alive: 0`)**: `check_screen()` captures the primary monitor via `mss` to a temporary PNG, queries `qwen2.5vl:3b` with `"keep_alive": 0` so Ollama immediately frees VRAM for `qwen3:8b` and Whisper on an 8GB GPU, and removes the temporary PNG in a `finally:` block.
- **Cursor Failsafe (`pyautogui.FAILSAFE = True`)**: Keeps PyAutoGUI's corner failsafe enabled so moving the mouse to a screen corner aborts any automated input immediately.
- **WhatsApp Send Confirmation (`pending_whatsapp`)**: `draft_whatsapp()` never presses Enter automatically. It activates an existing WhatsApp Web window (searching contacts by stripped phone digits or groups by name), pastes the message, and waits for an explicit `"yes"`, `"send"`, or `"send it"` confirmation before re-focusing the WhatsApp window and pressing Enter.
