# Echo — Local Voice & Desktop AI Assistant

Echo is a privacy-first, low-latency voice and desktop AI assistant that runs completely locally on Windows. It pairs GPU-accelerated speech recognition and local LLMs with deterministic desktop automation for instant everyday control.

## Key Features

- **GPU-Accelerated Speech Recognition**: Runs `faster-whisper` (`small`, `float16`) on CUDA with automatic CPU (`int8`) fallback and Windows `nvidia` DLL path injection.
- **Local LLM & Vision**: Powered by Ollama (`qwen3:8b` for conversational queries and `qwen2.5vl:3b` for on-demand screen inspection with `keep_alive: 0`).
- **Hybrid Regex-vs-LLM Routing**: Deterministic local commands bypass the LLM completely for `0.00s` inference latency, falling back to `qwen3:8b` only for open-ended questions.
- **WhatsApp Web Automation with Confirmation**: Reuses an already-open WhatsApp Web tab (searching contacts by phone digits or groups by name) and asks for voice confirmation before pressing Enter.
- **YouTube Auto-Play & Web Search**: Fetches and auto-plays the top matching YouTube video for `"play <query>"` or opens search results for `"search <query> on youtube"`.
- **Media, Cursor & System Controls**: `pyautogui`-driven playback (`pause`, `resume`, `play`, `mute`, `fullscreen`), scrolling, relative cursor movement, clicking, app launching, and system stats.
- **Instant Local Tools**: Zero-LLM local time checks, Open-Meteo weather lookups, persistent memory/notes, and bilingual English/Hindi support via Piper TTS.

## Tech Stack

| Component | Technology |
| --- | --- |
| Wake Word | `openWakeWord` (`hey_jarvis` ONNX) + transcript wake-word check |
| Speech-to-Text | `faster-whisper` (`small`, CUDA `float16` / CPU `int8`) |
| Local LLM & Vision | Ollama (`qwen3:8b` chat, `qwen2.5vl:3b` screen vision) |
| Text-to-Speech | `piper-tts` (`en_US-lessac-medium`, `hi_IN-rohan-medium`) |
| Desktop Automation | `pyautogui`, `pygetwindow`, `pyperclip`, `mss`, `webbrowser` |
| UI | `tkinter` (`jarvis_ui.py`) with live `YOU:` / `ECHO:` sync & barge-in |

## Latency Benchmarks (8GB RTX 3050)

| Stage | Observed Latency | Notes |
| --- | --- | --- |
| Whisper STT (CUDA `float16`) | `~0.35s` | vs `~0.68s` on CPU (`int8`) |
| Piper TTS Synthesis | `~0.17–0.33s` | Local ONNX voice models |
| Local Tool Routing | `0.00s` LLM | Time, media, cursor, WhatsApp, YouTube, weather |

## Setup & Installation

1. **Create and activate a virtual environment**:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

2. **Install Python dependencies and CUDA runtime libraries**:
   ```powershell
   pip install -r requirements.txt
   pip install nvidia-cublas-cu12 nvidia-cudnn-cu12 pygetwindow mss
   ```

3. **Pull Ollama models**:
   ```powershell
   ollama pull qwen3:8b
   ollama pull qwen2.5vl:3b
   ```

4. **Initialize local memory and contacts**:
   ```powershell
   Copy-Item memory.example.json memory.json
   ```
   Edit `memory.json` to add your own `items` and `contacts` phone numbers.

5. **Run Echo**:
   ```powershell
   python jarvis_ui.py
   ```

## Example Voice Commands

| Category | Example Phrase | Action |
| --- | --- | --- |
| Time | `"What time is it?"` | Replies instantly using local system time |
| Weather | `"What's the weather in Delhi?"` | Fetches live forecast via Open-Meteo |
| YouTube Play | `"Play blinding lights on youtube"` | Resolves top video ID and opens with `autoplay=1` |
| YouTube Search | `"Search python tutorials on youtube"` | Opens YouTube search results in browser |
| WhatsApp | `"Send message to mom saying I'm home"` | Drafts message in WhatsApp Web and asks for confirmation |
| WhatsApp Confirm | `"Yes"` / `"Send it"` / `"Cancel"` | Presses Enter in focused WhatsApp window or cancels |
| Screen Vision | `"Check my screen"` | Captures primary monitor, analyzes with `qwen2.5vl:3b`, deletes temp PNG |
| Media | `"Pause"`, `"Fullscreen"`, `"Scroll down"` | Sends `space`, `f`, or `scroll(-500)` |
| Cursor | `"Move my cursor right"`, `"Click"` | Moves cursor by `150px` or clicks at current position |
| Gaming Mode | `"Gaming mode on"` / `"Gaming mode off"` | Unloads Ollama from VRAM and pauses listening |
