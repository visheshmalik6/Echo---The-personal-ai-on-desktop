import base64
import ctypes
from datetime import datetime
import difflib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import wave
import webbrowser
import mss
import mss.tools
import numpy as np
import psutil
import pyautogui
pyautogui.FAILSAFE = True
import pygame
import pyperclip
import requests
import sounddevice as sd
if os.name == "nt":
    _site_packages = os.path.join(sys.prefix, "Lib", "site-packages")
    for _rel_dir in (os.path.join("nvidia", "cublas", "bin"), os.path.join("nvidia", "cudnn", "bin")):
        _dll_dir = os.path.join(_site_packages, _rel_dir)
        if os.path.isdir(_dll_dir):
            if hasattr(os, "add_dll_directory"):
                os.add_dll_directory(_dll_dir)
            os.environ["PATH"] = _dll_dir + os.pathsep + os.environ.get("PATH", "")
from faster_whisper import WhisperModel
from openwakeword.model import Model
from piper_tts import PiperVoice

SAMPLE_RATE = 16000
CHUNK_SIZE = 1280
RECORD_SECONDS = 22
SILENCE_GRACE_SECONDS = 1.6
INITIAL_WAIT_SECONDS = 4.0
SPEECH_RMS_THRESHOLD = 0.015
BARGE_IN_CHUNKS = 12
BARGE_IN_RMS_THRESHOLD = 0.035
WAKE_WORD = "hey_jarvis"
WAKE_THRESHOLD = 0.5
OLLAMA_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "qwen3:8b"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PIPER_MODEL_PATH = os.path.join(BASE_DIR, "voices", "en_US-lessac-medium.onnx")
PIPER_MODELS = {
    "en": os.path.join(BASE_DIR, "voices", "en_US-lessac-medium.onnx"),
    "hi": os.path.join(BASE_DIR, "voices", "hi_IN-rohan-medium.onnx"),
}
SCREENSHOTS_DIR = os.path.join(BASE_DIR, "screenshots")
TEMP_DIR = os.path.join(BASE_DIR, "tmp")
NOTES_FILE = os.path.join(BASE_DIR, "notes.txt")
MEMORY_FILE = os.path.join(BASE_DIR, "memory.json")
DONUT_SCRIPT_PATH = os.path.join(BASE_DIR, "scripts", "make_donut.py")
SOLAR_SYSTEM_SCRIPT_PATH = os.path.join(BASE_DIR, "scripts", "make_solar_system.py")
DYNAMIC_BLENDER_SCRIPT_PATH = os.path.join(BASE_DIR, "scripts", "dynamic_scene.py")
BLENDER_BRIDGE_SCRIPT_PATH = os.path.join(BASE_DIR, "scripts", "blender_bridge.py")
BLENDER_BRIDGE_HOST = "127.0.0.1"
BLENDER_BRIDGE_PORT = 9876
SCRIPTS_DIR = os.path.join(BASE_DIR, "scripts")
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
import jarvis_prompts
import jarvis_templates

start_event = threading.Event()
stop_event = threading.Event()
gaming_mode_event = threading.Event()
stop_speaking_event = threading.Event()
voice_lock = threading.Lock()
speak_lock = threading.Lock()
app_index_lock = threading.Lock()
language_lock = threading.Lock()
memory_lock = threading.Lock()
cached_voices = {}
language_mode = "en"
app_index = {}
pending_whatsapp = None
conversation_active_until = 0.0
FOLLOWUP_WINDOW_SECONDS = 15.0

START_MENU_DIRS = [
    r"C:\Users\mrvis\AppData\Roaming\Microsoft\Windows\Start Menu\Programs",
    r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs",
]
IGNORED_SHORTCUT_TERMS = ("uninstall", "readme", "help", "website")

WEBSITE_MAP = {
    "youtube": "https://www.youtube.com",
    "github": "https://github.com",
    "instagram": "https://www.instagram.com",
    "chatgpt": "https://chatgpt.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "reddit": "https://www.reddit.com",
    "twitter": "https://x.com",
    "x": "https://x.com",
}


def emit_status(status_callback, status, command=None, reply=None, stats=None):
    if status_callback is not None:
        status_callback(status, command=command, reply=reply, stats=stats)


def get_language():
    with language_lock:
        return language_mode


def set_language(lang):
    global language_mode
    normalized = "hi" if lang == "hi" else "en"
    with language_lock:
        language_mode = normalized
    return normalized


def get_voice(lang=None):
    target_lang = lang or get_language()
    with voice_lock:
        if not pygame.mixer.get_init():
            pygame.mixer.init()
        if target_lang not in cached_voices:
            model_path = PIPER_MODELS.get(target_lang, PIPER_MODELS["en"])
            cached_voices[target_lang] = PiperVoice.load(model_path)
        return cached_voices[target_lang]


def find_chrome():
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return None


def find_opera_gx():
    candidates = [
        os.path.expandvars(r"%LOCALAPPDATA%\Programs\Opera GX\launcher.exe"),
        os.path.expandvars(r"%PROGRAMFILES%\Opera GX\launcher.exe"),
    ]
    for path in candidates:
        if os.path.exists(path):
            return path
    return shutil.which("opera") or shutil.which("opera-gx")


def open_in_chrome(url):
    chrome_path = find_chrome()
    if chrome_path:
        subprocess.Popen([chrome_path, url])
    else:
        subprocess.Popen(["cmd", "/c", "start", "chrome", url])


def open_in_opera_or_chrome(url):
    opera_path = find_opera_gx()
    if opera_path:
        subprocess.Popen([opera_path, url])
    else:
        open_in_chrome(url)


def refresh_app_index():
    global app_index
    new_index = {}
    for base_dir in START_MENU_DIRS:
        if not os.path.isdir(base_dir):
            continue
        for root, _, files in os.walk(base_dir):
            for filename in files:
                lower_file = filename.lower()
                if not (lower_file.endswith(".lnk") or lower_file.endswith(".url")):
                    continue
                app_name = os.path.splitext(lower_file)[0].strip()
                if not app_name or any(term in app_name for term in IGNORED_SHORTCUT_TERMS):
                    continue
                if app_name not in new_index:
                    new_index[app_name] = os.path.join(root, filename)
    with app_index_lock:
        app_index = new_index
    return len(new_index)


def find_shortcut_match(key):
    with app_index_lock:
        if not app_index:
            pass
        snapshot = dict(app_index)
    if not snapshot:
        refresh_app_index()
        with app_index_lock:
            snapshot = dict(app_index)
    if key in snapshot:
        return (key, snapshot[key])
    substring_hits = [name for name in snapshot if key in name]
    if substring_hits:
        best = min(substring_hits, key=len)
        return (best, snapshot[best])
    close_hits = difflib.get_close_matches(key, snapshot.keys(), n=1, cutoff=0.6)
    if close_hits:
        best = close_hits[0]
        return (best, snapshot[best])
    return (None, None)


def open_app(name):
    key = name.lower().strip()
    try:
        if key in ("opera gx", "opera", "browser"):
            opera_path = find_opera_gx()
            if opera_path:
                subprocess.Popen([opera_path])
                return "Opening Opera GX."
        if key in ("chrome", "google chrome"):
            chrome_path = find_chrome()
            if chrome_path:
                subprocess.Popen([chrome_path])
                return "Opening Chrome."
        if key in ("vs code", "vscode", "code", "visual studio code"):
            vscode_path = os.path.expandvars(r"%LOCALAPPDATA%\Programs\Microsoft VS Code\Code.exe")
            if os.path.exists(vscode_path):
                subprocess.Popen([vscode_path])
                return "Opening VS Code."
            if shutil.which("code"):
                subprocess.Popen([shutil.which("code")])
                return "Opening VS Code."
        if key == "discord":
            discord_path = os.path.expandvars(r"%LOCALAPPDATA%\Discord\Update.exe")
            if os.path.exists(discord_path):
                subprocess.Popen([discord_path, "--processStart", "Discord.exe"])
                return "Opening Discord."
        if key == "steam":
            steam_path = r"C:\Program Files (x86)\Steam\steam.exe"
            if os.path.exists(steam_path):
                subprocess.Popen([steam_path])
                return "Opening Steam."
        if key == "notepad":
            subprocess.Popen(["notepad.exe"])
            return "Opening Notepad."
        if key in ("calculator", "calc"):
            subprocess.Popen(["calc.exe"])
            return "Opening Calculator."
        if key in ("task manager", "taskmgr"):
            subprocess.Popen(["taskmgr.exe"])
            return "Opening Task Manager."
        if key in ("file explorer", "explorer"):
            subprocess.Popen(["explorer.exe"])
            return "Opening File Explorer."
        if key in ("powershell", "terminal", "windows terminal", "wt"):
            if key in ("terminal", "windows terminal", "wt") and shutil.which("wt"):
                subprocess.Popen(["wt.exe"])
            else:
                subprocess.Popen(["powershell.exe"])
            return "Opening Terminal."
        if key in ("settings", "windows settings"):
            os.startfile("ms-settings:")
            return "Opening Settings."
        if key in ("paint", "ms paint", "mspaint"):
            subprocess.Popen(["mspaint.exe"])
            return "Opening Paint."
        matched_name, shortcut_path = find_shortcut_match(key)
        if shortcut_path and os.path.exists(shortcut_path):
            os.startfile(shortcut_path)
            return f"Opening {matched_name}."
    except Exception:
        return f"I couldn't find {name.strip()}."
    return f"I couldn't find {name.strip()}."


def open_website(url_or_name):
    target = url_or_name.strip().lower().rstrip(".")
    if target in WEBSITE_MAP:
        url = WEBSITE_MAP[target]
    elif target.startswith("http://") or target.startswith("https://"):
        url = target
    elif "." in target:
        url = f"https://{target}"
    else:
        url = f"https://www.{target}.com"
    open_in_chrome(url)
    return f"Opening {url_or_name.strip()} in Chrome."


def search_web(query):
    url = f"https://www.google.com/search?q={urllib.parse.quote_plus(query)}"
    open_in_chrome(url)
    return f"Searching Google for {query}."


def play_youtube(query):
    cleaned = re.sub(r"\s+on\s+youtube$", "", query.strip()).strip()
    if not cleaned:
        return "What would you like me to play?"
    search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(cleaned)}"
    try:
        resp = requests.get(
            search_url,
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=10,
        )
        resp.raise_for_status()
        match = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', resp.text)
        if match:
            video_id = match.group(1)
            webbrowser.open(f"https://www.youtube.com/watch?v={video_id}&autoplay=1")
            return f"Playing {cleaned} on YouTube."
    except Exception:
        pass
    webbrowser.open(search_url)
    return f"Searching YouTube for {cleaned}."


def play_music(query):
    song = query.strip()
    if not song or song.lower() == "music":
        pyautogui.press("playpause")
        return "Toggling music."
    url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(song)}"
    open_in_opera_or_chrome(url)
    return f"Playing {song}."


def take_screenshot():
    os.makedirs(SCREENSHOTS_DIR, exist_ok=True)
    filename = f"screenshot_{datetime.now().strftime('%Y-%m-%d_%H-%M-%S')}.png"
    image = pyautogui.screenshot()
    image.save(os.path.join(SCREENSHOTS_DIR, filename))
    return "Screenshot saved."


def take_note(text):
    note_text = text.strip()
    if not note_text:
        return "What would you like me to note down?"
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(NOTES_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{timestamp}] {note_text}\n")
    return "Note saved."


def read_notes():
    if not os.path.exists(NOTES_FILE):
        return "You have no notes yet."
    with open(NOTES_FILE, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f if line.strip()]
    if not lines:
        return "You have no notes yet."
    recent = [re.sub(r"^\[[^\]]+\]\s*", "", line) for line in lines[-3:]]
    return "Here are your latest notes: " + ". ".join(recent)


def interrupt_speaking():
    stop_speaking_event.set()
    try:
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()
            pygame.mixer.music.unload()
    except Exception:
        pass


def _load_memory_store():
    default_store = {"items": [], "contacts": {}}
    if not os.path.exists(MEMORY_FILE):
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            json.dump(default_store, f, indent=2, ensure_ascii=False)
        return default_store
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            store = {
                "items": [str(item).strip() for item in data if str(item).strip()],
                "contacts": {},
            }
            with open(MEMORY_FILE, "w", encoding="utf-8") as f:
                json.dump(store, f, indent=2, ensure_ascii=False)
            return store
        if isinstance(data, dict):
            needs_save = "contacts" not in data or not isinstance(data.get("contacts"), dict)
            items = [str(item).strip() for item in data.get("items", []) if str(item).strip()]
            raw_contacts = data.get("contacts") if isinstance(data.get("contacts"), dict) else {}
            contacts = {
                str(k).strip().lower(): str(v).strip()
                for k, v in raw_contacts.items()
                if str(k).strip() and str(v).strip()
            }
            store = {"items": items, "contacts": contacts}
            if needs_save:
                with open(MEMORY_FILE, "w", encoding="utf-8") as f:
                    json.dump(store, f, indent=2, ensure_ascii=False)
            return store
    except Exception:
        pass
    return default_store


def load_memory():
    return _load_memory_store()["items"]


def save_memory(items):
    store = _load_memory_store()
    store["items"] = items
    with open(MEMORY_FILE, "w", encoding="utf-8") as f:
        json.dump(store, f, indent=2, ensure_ascii=False)


def load_contacts():
    return _load_memory_store()["contacts"]


def _focus_whatsapp_window():
    try:
        import pygetwindow as gw
        for win in gw.getAllWindows():
            title = (win.title or "").lower()
            if "whatsapp" in title:
                try:
                    if win.isMinimized:
                        win.restore()
                    win.activate()
                    return True
                except Exception:
                    pass
    except Exception:
        pass
    if os.name == "nt":
        user32 = ctypes.windll.user32
        matched = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def _enum_cb(hwnd, _lparam):
            if user32.IsWindowVisible(hwnd):
                length = user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    buf = ctypes.create_unicode_buffer(length + 1)
                    user32.GetWindowTextW(hwnd, buf, length + 1)
                    if "whatsapp" in buf.value.lower():
                        matched.append(hwnd)
            return True

        user32.EnumWindows(_enum_cb, 0)
        if matched:
            hwnd = matched[0]
            user32.ShowWindow(hwnd, 9)
            user32.SetForegroundWindow(hwnd)
            return True
    return False


def draft_whatsapp(name, message):
    global pending_whatsapp
    contact_name = name.strip()
    msg_text = message.strip()
    if not contact_name or not msg_text:
        return "Please provide both a contact name and a message."
    contacts = load_contacts()
    raw_number = contacts.get(contact_name.lower())
    digits = "".join(c for c in raw_number if c.isdigit()) if raw_number else ""
    search_query = digits or contact_name
    if _focus_whatsapp_window():
        time.sleep(0.4)
        pyautogui.hotkey("ctrl", "alt", "/")
        time.sleep(0.2)
        pyautogui.hotkey("ctrl", "a")
        pyautogui.press("backspace")
        pyperclip.copy(search_query)
        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.8)
        pyautogui.press("enter")
        time.sleep(0.4)
        pyperclip.copy(msg_text)
        pyautogui.hotkey("ctrl", "v")
        pending_whatsapp = {"name": contact_name, "message": msg_text}
        return f"Ready to send to {contact_name}: '{msg_text}'. Should I send it?"
    if digits:
        encoded = urllib.parse.quote(msg_text)
        webbrowser.open(f"https://web.whatsapp.com/send?phone={digits}&text={encoded}")
        pending_whatsapp = {"name": contact_name, "message": msg_text}
        return f"Ready to send to {contact_name}: '{msg_text}'. Should I send it?"
    webbrowser.open("https://web.whatsapp.com")
    return "Opening WhatsApp Web. Wait for it to load and try again."


def remember_fact(text):
    fact = text.strip()
    if not fact:
        return "What would you like me to remember?"
    with memory_lock:
        items = load_memory()
        if not any(existing.lower() == fact.lower() for existing in items):
            items.append(fact)
            save_memory(items)
    return f"Got it, I'll remember that {fact}."


def forget_fact(text):
    keyword = text.strip().lower()
    if not keyword:
        return "What should I forget?"
    with memory_lock:
        items = load_memory()
        kept = [item for item in items if keyword not in item.lower()]
        removed = len(items) - len(kept)
        if removed:
            save_memory(kept)
    if removed:
        return f"Forgot {removed} item{'s' if removed != 1 else ''} matching {text.strip()}."
    return "I didn't find anything matching that in memory."


def read_memory():
    items = load_memory()
    if not items:
        return "I don't have anything saved in memory yet."
    return "Here is what I remember: " + "; ".join(items[-10:])


WMO_WEATHER_CODES = {
    0: "clear skies",
    1: "mainly clear skies",
    2: "partly cloudy skies",
    3: "overcast skies",
    45: "fog",
    48: "rime fog",
    51: "light drizzle",
    53: "moderate drizzle",
    55: "dense drizzle",
    61: "light rain",
    63: "moderate rain",
    65: "heavy rain",
    71: "light snow",
    73: "moderate snow",
    75: "heavy snow",
    80: "light rain showers",
    81: "moderate rain showers",
    82: "heavy rain showers",
    95: "thunderstorms",
    96: "thunderstorms with hail",
    99: "heavy thunderstorms with hail",
}


def get_weather(city="Delhi"):
    target_city = (city or "Delhi").strip() or "Delhi"
    try:
        geo_res = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": target_city, "count": 1, "language": "en", "format": "json"},
            timeout=8,
        )
        geo_res.raise_for_status()
        results = geo_res.json().get("results") or []
        if not results:
            return f"I couldn't find weather data for {target_city}."
        place = results[0]
        lat = place["latitude"]
        lon = place["longitude"]
        resolved_name = place.get("name", target_city)
        fc_res = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,wind_speed_10m,weather_code",
            },
            timeout=8,
        )
        fc_res.raise_for_status()
        current = fc_res.json().get("current") or {}
        temp = current.get("temperature_2m")
        wind = current.get("wind_speed_10m")
        code = int(current.get("weather_code", -1))
        cond = WMO_WEATHER_CODES.get(code, "varying conditions")
        return f"In {resolved_name}, it is currently {temp} degrees Celsius with {cond} and wind at {wind} kilometers per hour."
    except Exception:
        return f"I couldn't fetch the weather for {target_city} right now."


def _extract_weather_city(lower):
    match = re.search(r"\b(?:in|at|for|of)\s+([a-z][a-z\s]{1,40})$", lower)
    if match:
        candidate = re.sub(r"\b(?:today|now|right now|please)\b", "", match.group(1)).strip()
        if candidate:
            return candidate.title()
    prefix_match = re.search(r"^([a-z][a-z\s]{1,30}?)\s+(?:weather|temperature|forecast)\b", lower)
    if prefix_match:
        candidate = re.sub(r"\b(?:what is|whats|what's|the|current|today|todays|today's)\b", "", prefix_match.group(1)).strip()
        if candidate:
            return candidate.title()
    return "Delhi"


def web_search(query, max_results=4):
    try:
        try:
            from ddgs import DDGS
        except ImportError:
            from duckduckgo_search import DDGS
        results = DDGS().text(query, max_results=max_results)
        lines = []
        for r in results or []:
            title = (r.get("title") or "").strip()
            body = (r.get("body") or r.get("snippet") or "").strip()
            if title or body:
                lines.append(f"{title}: {body}" if title and body else (title or body))
        return "\n".join(lines)
    except Exception:
        return ""


def answer_with_web_search(query):
    snippets = web_search(query, max_results=4)
    if not snippets:
        return ask_ollama(query)
    prompt = (
        f"User question: {query}\n\n"
        f"Web search snippets:\n{snippets}\n\n"
        "Answer naturally in 2 to 3 short spoken sentences based on these snippets."
    )
    return ask_ollama(prompt, num_predict=150)


def open_notes():
    if not os.path.exists(NOTES_FILE):
        with open(NOTES_FILE, "a", encoding="utf-8"):
            pass
    subprocess.Popen(["notepad.exe", NOTES_FILE])
    return "Opening your notes."


def check_stats():
    cpu_pct = psutil.cpu_percent(interval=0.2)
    mem = psutil.virtual_memory()
    ram_used = mem.used / (1024 ** 3)
    ram_total = mem.total / (1024 ** 3)
    try:
        res = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=memory.used,memory.total,utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if res.returncode == 0 and res.stdout.strip():
            parts = [p.strip() for p in res.stdout.strip().splitlines()[0].split(",")]
            if len(parts) == 3:
                vram_used, vram_total, gpu_util = parts
                return (
                    f"CPU is at {cpu_pct:.0f}%, RAM is {ram_used:.1f} of {ram_total:.1f} gigabytes, "
                    f"and GPU is at {gpu_util}% with {vram_used} of {vram_total} megabytes VRAM used."
                )
    except Exception:
        pass
    return f"CPU is at {cpu_pct:.0f}% and RAM is {ram_used:.1f} of {ram_total:.1f} gigabytes."


def read_clipboard():
    try:
        text = (pyperclip.paste() or "").strip()
    except Exception:
        return "I couldn't read the clipboard."
    if not text:
        return "Your clipboard is empty."
    if len(text) > 280:
        text = text[:280].rstrip() + "..."
    return f"Your clipboard says: {text}"


def save_clipboard_to_notes():
    try:
        text = (pyperclip.paste() or "").strip()
    except Exception:
        return "I couldn't read the clipboard."
    if not text:
        return "Your clipboard is empty."
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(NOTES_FILE, "a", encoding="utf-8") as f:
        f.write(f"[{timestamp}] {text}\n")
    return "Clipboard saved to notes."


def summarize_clipboard():
    try:
        text = (pyperclip.paste() or "").strip()
    except Exception:
        return "I couldn't read the clipboard."
    if not text:
        return "Your clipboard is empty."
    return ask_ollama(f"Provide a brief 2-line summary of this clipboard text:\n\n{text[:4000]}")


def find_blender():
    custom_path = r"E:\hmm\blender.exe"
    if os.path.exists(custom_path):
        return custom_path
    which_path = shutil.which("blender")
    if which_path and os.path.exists(which_path):
        return which_path
    blender_root = r"C:\Program Files\Blender Foundation"
    if os.path.isdir(blender_root):
        for entry in sorted(os.listdir(blender_root), reverse=True):
            candidate = os.path.join(blender_root, entry, "blender.exe")
            if os.path.exists(candidate):
                return candidate
    _, shortcut_path = find_shortcut_match("blender")
    if shortcut_path and os.path.exists(shortcut_path):
        if shortcut_path.lower().endswith(".exe"):
            return shortcut_path
        try:
            res = subprocess.run(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    f"(New-Object -ComObject WScript.Shell).CreateShortcut('{shortcut_path}').TargetPath",
                ],
                capture_output=True,
                text=True,
                timeout=5,
            )
            target = res.stdout.strip()
            if target and os.path.exists(target):
                return target
        except Exception:
            pass
    return None


def is_blender_bridge_running():
    try:
        with socket.create_connection((BLENDER_BRIDGE_HOST, BLENDER_BRIDGE_PORT), timeout=0.4):
            return True
    except OSError:
        return False


def ensure_blender_bridge():
    if is_blender_bridge_running():
        return True
    blender_path = find_blender()
    if not blender_path or not os.path.exists(blender_path):
        return False
    subprocess.Popen([blender_path, "--python", BLENDER_BRIDGE_SCRIPT_PATH])
    for _ in range(60):
        time.sleep(0.25)
        if is_blender_bridge_running():
            return True
    return False


def send_to_blender(code):
    if not ensure_blender_bridge():
        err = {"ok": False, "error": "Blender bridge unavailable"}
        print(f"[Blender Error] {err['error']}")
        return err
    try:
        with socket.create_connection((BLENDER_BRIDGE_HOST, BLENDER_BRIDGE_PORT), timeout=35.0) as sock:
            sock.sendall(code.encode("utf-8"))
            sock.shutdown(socket.SHUT_WR)
            chunks = []
            while True:
                data = sock.recv(4096)
                if not data:
                    break
                chunks.append(data)
        raw = b"".join(chunks).decode("utf-8", errors="replace").strip()
        if not raw:
            err = {"ok": False, "error": "Empty response from Blender bridge"}
            print(f"[Blender Error] {err['error']}")
            return err
        result = json.loads(raw)
        if not result.get("ok"):
            print(f"[Blender Error] {result.get('error', 'Unknown error')}")
        return result
    except Exception as exc:
        err = {"ok": False, "error": str(exc)}
        print(f"[Blender Error] {err['error']}")
        return err


def _strip_code_fences(raw_code):
    cleaned = re.sub(r"^```(?:python)?\s*", "", raw_code.strip(), flags=re.IGNORECASE)
    return re.sub(r"\s*```$", "", cleaned.strip()).strip()


def make_donut():
    blender_path = find_blender()
    if not blender_path or not os.path.exists(blender_path):
        return "I couldn't find Blender on this PC."
    with open(DONUT_SCRIPT_PATH, "r", encoding="utf-8") as f:
        code = f.read()
    res = send_to_blender(code)
    if res.get("ok"):
        return "Created your donut in Blender."
    return "Blender hit an error while creating the donut."


def make_solar_system():
    blender_path = find_blender()
    if not blender_path or not os.path.exists(blender_path):
        return "I couldn't find Blender on this PC."
    with open(SOLAR_SYSTEM_SCRIPT_PATH, "r", encoding="utf-8") as f:
        code = f.read()
    res = send_to_blender(code)
    if res.get("ok"):
        return "Created a solar system in Blender."
    return "Blender hit an error while creating the solar system."


def make_custom_blender(prompt, is_edit=False):
    blender_path = find_blender()
    if not blender_path or not os.path.exists(blender_path):
        return "I couldn't find Blender on this PC."
    if is_edit:
        scene_res = send_to_blender("pass")
        scene = scene_res.get("scene", [])
        system_instruction = (
            "You are an expert Blender 5.x Python programmer. Output ONLY valid, short, self-contained "
            "Blender bpy Python code with no markdown fences, no backticks, and no explanations. "
            "Available helpers: ground_on(obj), stack_on(obj, base, overlap=0.01, center=True), "
            "place_ring_around(obj, target, count=8), floating(obj). "
            "Blender 5.x rules: do NOT set use_nodes = True (nodes are enabled by default); "
            "for glowing objects create a ShaderNodeEmission node linked to Material Output; "
            "otherwise use standard Principled BSDF inputs like 'Base Color', 'Metallic', and 'Roughness'; "
            "never use deprecated Blender 2.8/3.x properties like use_auto_smooth."
        )
        raw_code = ask_ollama(
            jarvis_prompts.edit_prompt(prompt, scene),
            system_override=system_instruction,
            num_predict=1024,
        )
    else:
        system_instruction = (
            "Output ONLY valid Python code with no markdown fences, no backticks, and no explanations. "
            "Do NOT use raw bpy.ops or use_nodes. Use ONLY these pre-imported functions: "
            "make_group(name), "
            "add_box(name, loc=(0,0,0), size=(1,1,1), rot=(0,0,0), color=(0.8,0.8,0.8), glow=0.0, parent=None), "
            "add_cylinder(name, loc=(0,0,0), radius=1.0, height=2.0, rot=(0,0,0), vertices=32, color=(0.8,0.8,0.8), glow=0.0, parent=None), "
            "add_cone(name, loc=(0,0,0), radius1=1.0, radius2=0.0, height=2.0, rot=(0,0,0), vertices=32, color=(0.8,0.8,0.8), glow=0.0, parent=None), "
            "add_sphere(name, loc=(0,0,0), radius=1.0, color=(0.8,0.8,0.8), glow=0.0, parent=None), "
            "add_ring(name, loc=(0,0,0), major_radius=1.0, minor_radius=0.1, rot=(0,0,0), color=(0.8,0.8,0.8), glow=0.0, parent=None), "
            "add_pyramid(name, loc=(0,0,0), radius=1.0, height=2.0, rot=(0,0,0), color=(0.8,0.8,0.8), glow=0.0, parent=None). "
            "Convert any degree rotations using math.radians(...). Parent all parts to the group from make_group().\n"
            + jarvis_prompts.BUILD_RULES
        )
        code = jarvis_templates.template_code(prompt)
        if code:
            plan = "(template)"
            raw_code = code
        else:
            plan = ask_ollama(
                jarvis_prompts.plan_prompt(prompt),
                system_override="You plan 3D models built from primitives. Output only the part list.",
                num_predict=1200,
            )
            raw_code = ask_ollama(
                f"Build this 3D object from the plan:\n{plan}",
                system_override=system_instruction,
                num_predict=2048,
            )
    cleaned_code = _strip_code_fences(raw_code)
    os.makedirs(os.path.dirname(DYNAMIC_BLENDER_SCRIPT_PATH), exist_ok=True)
    with open(DYNAMIC_BLENDER_SCRIPT_PATH, "w", encoding="utf-8") as f:
        f.write(cleaned_code + "\n")
    snapshot_code = (
        "import bpy\n"
        "bpy.app.driver_namespace['_jarvis_pre_retry_objs'] = {o.name for o in bpy.data.objects}\n"
    )
    send_to_blender(snapshot_code)
    res = send_to_blender(cleaned_code)
    if not res.get("ok") and res.get("error") != "Blender bridge unavailable":
        cleanup_code = (
            "import bpy\n"
            "keep = bpy.app.driver_namespace.get('_jarvis_pre_retry_objs', set())\n"
            "for obj in list(bpy.data.objects):\n"
            "    if obj.name not in keep:\n"
            "        bpy.data.objects.remove(obj, do_unlink=True)\n"
        )
        send_to_blender(cleanup_code)
        fix_prompt = (
            f"The following Blender code failed with this error:\n{res.get('error', '')}\n\n"
            f"Code:\n{cleaned_code}\n\nFix the code and output ONLY valid Python."
        )
        fixed_raw = ask_ollama(fix_prompt, system_override=system_instruction, num_predict=1024)
        cleaned_code = _strip_code_fences(fixed_raw)
        with open(DYNAMIC_BLENDER_SCRIPT_PATH, "w", encoding="utf-8") as f:
            f.write(cleaned_code + "\n")
        res = send_to_blender(cleaned_code)
    if not is_edit:
        debug_path = os.path.join(SCRIPTS_DIR, "debug_build.txt")
        with open(debug_path, "w", encoding="utf-8") as f:
            f.write(
                f"REQUEST:\n{prompt}\n\n"
                f"PLAN:\n{plan}\n\n"
                f"RAW CODE:\n{raw_code}\n\n"
                f"SCENE:\n{json.dumps(res.get('scene', []), indent=2)}\n"
            )
    if res.get("ok"):
        return f"Updated your Blender scene with {prompt}."
    return "Blender hit an error while building that."


def unload_ollama():
    try:
        requests.post(
            OLLAMA_URL,
            json={"model": OLLAMA_MODEL, "keep_alive": 0},
            timeout=10,
        )
    except Exception:
        pass


def has_echo_wake_word(text):
    cleaned = re.sub(r"[^\w\s]", " ", text.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return bool(
        re.match(
            r"^(?:(?:hey|ok|okay|yo|listen)\s+)?(?:echo|eco|eko)\b",
            cleaned,
        )
    )


def normalize_command(text):
    stripped = text.strip().strip(".,!?")
    cleaned = re.sub(r"[^\w\s']", " ", stripped.lower())
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    prefix_pattern = (
        r"^(?:(?:hey|ok|okay|yo|listen)\s+)?(?:echo|eco|eko)\b\s*"
        r"|^(?:hey\s+jarvis|jarvis|can\s+you|could\s+you|please)\b\s*"
    )
    suffix_pattern = r"\s*\b(?:for\s+me|please|echo|eco|eko|jarvis)$"
    previous = None
    while cleaned != previous:
        previous = cleaned
        cleaned = re.sub(prefix_pattern, "", cleaned).strip()
        cleaned = re.sub(suffix_pattern, "", cleaned).strip()
    return cleaned


def handle_local_command(text):
    global conversation_active_until, pending_whatsapp
    lower = normalize_command(text)
    if pending_whatsapp is not None:
        if lower in ("yes", "send", "send it"):
            pending_whatsapp = None
            _focus_whatsapp_window()
            time.sleep(0.3)
            pyautogui.press("enter")
            return ("__TOOL__", "Sent.")
        if lower in ("no", "cancel"):
            pending_whatsapp = None
            return ("__TOOL__", "Cancelled.")
    if lower in ("stop", "echo stop", "jarvis stop", "wait", "cancel", "quiet", "shut up"):
        interrupt_speaking()
        return ("__INTERRUPT__", "")
    if lower in ("nevermind", "never mind", "that's all", "thats all", "go to sleep", "stop listening", "sleep"):
        conversation_active_until = 0.0
        return ("__SLEEP__", "Okay, returning to standby.")
    if re.search(r"\b(?:turn\s+off|disable)\s+(?:gaming|game)\s+mode\b|\b(?:gaming|game)\s+mode\s+off\b", lower):
        return ("__GAMING_MODE_OFF__", "Gaming mode off. Listening again.")
    if re.search(r"\b(?:turn\s+on|enable)?\s*(?:gaming|game)\s+mode(?:\s+on)?\b", lower):
        if gaming_mode_event.is_set() and not re.search(r"\b(?:turn\s+on|enable|on)\b", lower):
            return ("__GAMING_MODE_OFF__", "Gaming mode off. Listening again.")
        return ("__GAMING_MODE__", "Gaming mode on. Going to sleep.")
    if any(phrase in lower for phrase in ("what's the time", "what time is it", "current time", "tell me the time")):
        return ("__TOOL__", f"It's {datetime.now().strftime('%I:%M %p')}.")
    if any(phrase in lower for phrase in ("switch to hindi", "speak hindi", "hindi mode", "हिंदी मोड", "हिंदी में बात", "स्विच टू हिंदी")):
        set_language("hi")
        return ("__TOOL__", "अब मैं हिंदी में बात करूंगा।")
    if any(phrase in lower for phrase in ("switch to english", "speak english", "english mode", "इंग्लिश मोड", "अंग्रेजी मोड", "अंग्रेजी में बात", "स्विच टू इंग्लिश")):
        set_language("en")
        return ("__TOOL__", "Switched to English.")
    if re.search(r"\b(?:mute|unmute)\b", lower):
        if lower == "mute":
            pyautogui.press("m")
            return ("__TOOL__", "Muted.")
        pyautogui.press("volumemute")
        return ("__TOOL__", "Toggled mute.")
    if lower in ("pause", "resume", "play"):
        pyautogui.press("space")
        return ("__TOOL__", "Toggled playback.")
    if lower in ("fullscreen", "full screen"):
        pyautogui.press("f")
        return ("__TOOL__", "Toggled fullscreen.")
    if lower == "scroll down":
        pyautogui.scroll(-500)
        return ("__TOOL__", "Scrolled down.")
    if lower == "scroll up":
        pyautogui.scroll(500)
        return ("__TOOL__", "Scrolled up.")
    cursor_match = re.search(r"\b(?:move\s+(?:my\s+|the\s+)?)?(?:cursor|mouse)\s+(left|right|up|down)\b", lower)
    if cursor_match:
        direction = cursor_match.group(1)
        deltas = {"left": (-150, 0), "right": (150, 0), "up": (0, -150), "down": (0, 150)}
        dx, dy = deltas[direction]
        pyautogui.moveRel(dx, dy)
        return ("__TOOL__", f"Moved cursor {direction}.")
    if re.search(r"^(?:please\s+)?double\s+click(?:\s+here|\s+please)?$", lower):
        pyautogui.doubleClick()
        return ("__TOOL__", "Double clicked.")
    if re.search(r"^(?:please\s+)?click(?:\s+here|\s+please)?$", lower):
        pyautogui.click()
        return ("__TOOL__", "Clicked.")
    yt_match = re.search(
        r"^(?:open\s+youtube\s+and\s+search\s+(.+)|search\s+(.+?)\s+on\s+youtube)$",
        lower,
    )
    if yt_match:
        query = (yt_match.group(1) or yt_match.group(2)).strip()
        if query:
            webbrowser.open(f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query)}")
            return ("__TOOL__", f"Searching YouTube for {query}.")
    wa_match = re.search(
        r"^(?:send\s+(?:a\s+)?(?:whatsapp\s+(?:message\s+)?to|message\s+to)|(?:whatsapp|message|text)(?:\s+to)?)\s+(.+?)\s+(?:saying|that|:)\s+(.+)$",
        lower,
    )
    if not wa_match:
        wa_match = re.search(
            r"^(?:send\s+(?:a\s+)?(?:whatsapp\s+(?:message\s+)?to|message\s+to)|whatsapp)\s+(\S+)\s+(.+)$",
            lower,
        )
    if wa_match:
        wa_name = re.sub(r"^the\s+", "", wa_match.group(1).strip()).strip()
        wa_name = re.sub(r"(?:\s+on\s+whatsapp|\s+group)+$", "", wa_name).strip()
        return ("__TOOL__", draft_whatsapp(wa_name, wa_match.group(2)))
    if re.search(r"\b(?:volume\s+up|increase\s+volume|turn\s+up(?:\s+the)?\s+volume)\b", lower):
        pyautogui.press("volumeup")
        return ("__TOOL__", "Volume up.")
    if re.search(r"\b(?:volume\s+down|decrease\s+volume|turn\s+down(?:\s+the)?\s+volume)\b", lower):
        pyautogui.press("volumedown")
        return ("__TOOL__", "Volume down.")
    if re.search(r"\b(?:next\s+(?:song|track)|skip\s+(?:song|track))\b", lower):
        pyautogui.press("nexttrack")
        return ("__TOOL__", "Skipping to the next track.")
    if re.search(r"\b(?:previous\s+(?:song|track)|last\s+(?:song|track))\b", lower):
        pyautogui.press("prevtrack")
        return ("__TOOL__", "Playing the previous track.")
    if re.search(r"\b(?:minimize\s+all|show\s+desktop)\b", lower):
        pyautogui.hotkey("win", "d")
        return ("__TOOL__", "Showing desktop.")
    if re.search(r"\b(?:lock\s+(?:pc|screen|computer|my\s+pc))\b", lower):
        ctypes.windll.user32.LockWorkStation()
        return ("__TOOL__", "Locking PC.")
    if any(
        phrase in lower
        for phrase in ("check my screen", "look at my screen", "read my screen", "what's on my screen", "see my screen")
    ):
        return ("__TOOL__", check_screen(text))
    if any(phrase in lower for phrase in ("pc stats", "how is my pc", "check ram", "check cpu", "system status")):
        return ("__TOOL__", check_stats())
    if "save clipboard to notes" in lower or "save my clipboard to notes" in lower:
        return ("__TOOL__", save_clipboard_to_notes())
    if "summarize my clipboard" in lower or "summarize clipboard" in lower:
        return ("__TOOL__", summarize_clipboard())
    if "read my clipboard" in lower or "read clipboard" in lower:
        return ("__TOOL__", read_clipboard())
    if any(phrase in lower for phrase in ("open blender and make a donut", "make a donut", "create a donut")):
        return ("__TOOL__", make_donut())
    if "solar system" in lower:
        return ("__TOOL__", make_solar_system())
    open_and_make_match = re.search(
        r"^open\s+(?:the\s+)?blender\s+and\s+(?:make|create|add)\s+(.+)$",
        lower,
    )
    if open_and_make_match:
        target = open_and_make_match.group(1).strip()
        if target:
            return ("__TOOL__", make_custom_blender(target))
    custom_blender_match = re.search(
        r"(?:^(?:in\s+(?:the\s+)?blender\s+(?:make|create|add)|(?:the\s+)?blender\s+(?:make|create|add))\s+(.+)$|^(?:make|create|add)\s+(.+?)\s+in\s+(?:the\s+)?blender$)",
        lower,
    )
    if custom_blender_match:
        target = (custom_blender_match.group(1) or custom_blender_match.group(2)).strip()
        if target:
            return ("__TOOL__", make_custom_blender(target))
    if is_blender_bridge_running():
        add_match = re.search(r"^add\s+(.+)$", lower)
        if add_match:
            return ("__TOOL__", make_custom_blender(f"add {add_match.group(1).strip()}"))
        make_active_match = re.search(r"^(?:make|create)\s+(?!a\s+note\b|note\b)(.+)$", lower)
        if make_active_match:
            return ("__TOOL__", make_custom_blender(make_active_match.group(1).strip()))
        scene_edit_match = re.search(
            r"^(?:delete|remove|move|rotate|scale|clear|change|color)\s+(.+)$",
            lower,
        )
        if scene_edit_match:
            return ("__TOOL__", make_custom_blender(lower, is_edit=True))
    if "refresh apps" in lower:
        count = refresh_app_index()
        return ("__TOOL__", f"Refreshed {count} apps.")
    if any(phrase in lower for phrase in ("what do you remember", "show my memory", "read my memory")):
        return ("__TOOL__", read_memory())
    remember_match = re.search(r"^(?:remember\s+that|remember|note\s+that)\s+(.+)$", lower)
    if remember_match:
        return ("__TOOL__", remember_fact(remember_match.group(1)))
    forget_match = re.search(r"^forget\s+(?:about\s+)?(.+)$", lower)
    if forget_match:
        return ("__TOOL__", forget_fact(forget_match.group(1)))
    if "open my notes" in lower:
        return ("__TOOL__", open_notes())
    if any(phrase in lower for phrase in ("read my notes", "what are my notes", "show my notes")):
        return ("__TOOL__", read_notes())
    note_match = re.search(
        r"\b(?:make a note(?: that| to)?|take a note(?: that| to)?|create a note(?: that| to)?|create not(?: that| to)?|note down(?: that)?|add to my notes(?: that)?)\s+(.+)$",
        lower,
    )
    if note_match:
        return ("__TOOL__", take_note(note_match.group(1)))
    if lower in ("play music", "pause music", "resume music"):
        return ("__TOOL__", play_music(""))
    play_match = re.search(r"\bplay\s+(.+)$", lower)
    if play_match:
        return ("__TOOL__", play_youtube(play_match.group(1)))
    if "screenshot" in lower or "capture screen" in lower:
        return ("__TOOL__", take_screenshot())
    if re.search(r"\b(?:open|launch|start)\s+(?:the\s+)?blender\b", lower):
        blender_path = find_blender()
        if not blender_path or not os.path.exists(blender_path):
            return ("__TOOL__", "I couldn't find Blender on this PC.")
        if not is_blender_bridge_running():
            subprocess.Popen([blender_path, "--python", BLENDER_BRIDGE_SCRIPT_PATH])
        return ("__TOOL__", "Opening Blender.")
    open_match = re.search(r"\b(?:open|launch|start|go to)\s+(.+)$", lower)
    if open_match:
        target = open_match.group(1).strip()
        if target in WEBSITE_MAP or "." in target:
            return ("__TOOL__", open_website(target))
        return ("__TOOL__", open_app(target))
    if re.search(r"\b(?:weather|temperature|forecast)\b", lower):
        return ("__TOOL__", get_weather(_extract_weather_city(lower)))
    if re.search(r"\b(?:search|look\s+up|google|latest|news|today|price\s+of)\b", lower):
        return ("__TOOL__", answer_with_web_search(text.strip()))
    return (None, None)


def record_audio(stream, seconds=RECORD_SECONDS):
    frames = []
    max_chunks = int((SAMPLE_RATE * seconds) / CHUNK_SIZE)
    silence_chunks_limit = int((SAMPLE_RATE * SILENCE_GRACE_SECONDS) / CHUNK_SIZE)
    initial_wait_chunks = int((SAMPLE_RATE * INITIAL_WAIT_SECONDS) / CHUNK_SIZE)
    speech_started = False
    silent_chunks = 0
    for _ in range(max_chunks):
        chunk, _ = stream.read(CHUNK_SIZE)
        frames.append(chunk.copy())
        rms = float(np.sqrt(np.mean((chunk.astype(np.float32) / 32768.0) ** 2)))
        if rms >= SPEECH_RMS_THRESHOLD:
            speech_started = True
            silent_chunks = 0
        elif speech_started:
            silent_chunks += 1
            if silent_chunks >= silence_chunks_limit:
                break
        elif len(frames) >= initial_wait_chunks:
            break
    audio = np.concatenate(frames, axis=0).flatten()
    return audio.astype(np.float32) / 32768.0


WHISPER_MODEL_NAME = "small"
WHISPER_INITIAL_PROMPT = "Echo, gaming mode on, gaming mode off, weather in Delhi, remember that, stop, cancel."


def load_whisper_model():
    try:
        model = WhisperModel(WHISPER_MODEL_NAME, device="cuda", compute_type="float16")
        print("[Whisper] Loaded on cuda (float16)")
        return model
    except Exception as exc:
        print(f"[Whisper Error] CUDA float16 failed, falling back to CPU: {exc}")
        model = WhisperModel(WHISPER_MODEL_NAME, device="cpu", compute_type="int8")
        print("[Whisper] Loaded on cpu (int8)")
        return model


def transcribe(whisper_model, audio, lang=None):
    target_lang = lang or get_language()
    try:
        segments, _ = whisper_model.transcribe(
            audio,
            beam_size=5,
            language=target_lang,
            vad_filter=False,
            initial_prompt=WHISPER_INITIAL_PROMPT,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
    except Exception as exc:
        print(f"[Whisper Error] {exc}")
        cpu_model = WhisperModel(WHISPER_MODEL_NAME, device="cpu", compute_type="int8")
        segments, _ = cpu_model.transcribe(
            audio,
            beam_size=5,
            language=target_lang,
            vad_filter=False,
            initial_prompt=WHISPER_INITIAL_PROMPT,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()


def ask_ollama(prompt, lang=None, system_override=None, num_predict=80):
    target_lang = lang or get_language()
    now = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
    if system_override is not None:
        system_prompt = system_override
    else:
        memories = load_memory()
        memory_block = (
            " Saved user memory:\n" + "\n".join(f"- {m}" for m in memories)
            if memories
            else ""
        )
        if target_lang == "hi":
            system_prompt = (
                f"You are Echo, a helpful voice assistant. Current local date and time: {now}. "
                "Always reply briefly and conversationally in natural Hindi using Devanagari script only, without English transliteration or markdown."
                + memory_block
            )
        else:
            system_prompt = (
                f"You are Echo, a helpful voice assistant. Current local date and time: {now}. "
                "Keep your replies brief and conversational."
                + memory_block
            )
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [
            {
                "role": "system",
                "content": system_prompt,
            },
            {"role": "user", "content": prompt},
        ],
        "stream": False,
        "think": False,
        "keep_alive": "1m",
        "options": {"num_ctx": 8192, "num_predict": num_predict},
    }
    response = requests.post(OLLAMA_URL, json=payload, timeout=60)
    response.raise_for_status()
    content = response.json()["message"]["content"]
    return re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()


def check_screen(question):
    tmp_file = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    tmp_path = tmp_file.name
    tmp_file.close()
    try:
        with mss.mss() as sct:
            monitor = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            shot = sct.grab(monitor)
            mss.tools.to_png(shot.rgb, shot.size, output=tmp_path)
        with open(tmp_path, "rb") as fh:
            image_b64 = base64.b64encode(fh.read()).decode("utf-8")
        prompt = (question or "").strip() or "Describe what is on my screen."
        system_prompt = (
            "You are Echo, a helpful voice assistant. Describe or answer concisely based on the screenshot. "
            "Keep your reply brief and conversational."
        )
        if get_language() == "hi":
            system_prompt = (
                "You are Echo, a helpful voice assistant. Answer briefly and conversationally in natural Hindi "
                "using Devanagari script only, based on the screenshot."
            )
        payload = {
            "model": "qwen2.5vl:3b",
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt, "images": [image_b64]},
            ],
            "stream": False,
            "keep_alive": 0,
            "options": {"num_predict": 160},
        }
        response = requests.post(OLLAMA_URL, json=payload, timeout=90)
        response.raise_for_status()
        content = response.json()["message"]["content"]
        return re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
    except Exception as exc:
        return f"I couldn't check the screen: {exc}"
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)


def speak(voice, text, status_callback=None):
    if not text or stop_speaking_event.is_set():
        return 0.0
    os.makedirs(TEMP_DIR, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".wav", dir=TEMP_DIR, delete=False) as tmp:
        audio_path = tmp.name
    try:
        with speak_lock:
            if stop_speaking_event.is_set():
                return 0.0
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            t0 = time.perf_counter()
            with wave.open(audio_path, "wb") as wav_file:
                voice.synthesize_wav(text, wav_file)
            tts_s = time.perf_counter() - t0
            if stop_speaking_event.is_set():
                return tts_s
            emit_status(status_callback, "Speaking")
            pygame.mixer.music.load(audio_path)
            pygame.mixer.music.play()
            clock = pygame.time.Clock()
            while pygame.mixer.music.get_busy():
                if stop_speaking_event.is_set():
                    pygame.mixer.music.stop()
                    break
                clock.tick(50)
            pygame.mixer.music.unload()
            return tts_s
    finally:
        if os.path.exists(audio_path):
            os.remove(audio_path)


def current_idle_status(s_evt=None, g_evt=None):
    active_start = s_evt or start_event
    active_gaming = g_evt or gaming_mode_event
    if active_gaming.is_set():
        return "Sleeping (Gaming Mode)"
    if active_start.is_set():
        return "Listening"
    return "Stopped"


def _listen_for_barge_in(stream, whisper_model, playback_thread):
    if stream.read_available > 0:
        stream.read(stream.read_available)
    while playback_thread.is_alive() and not stop_speaking_event.is_set():
        frames = []
        for _ in range(BARGE_IN_CHUNKS):
            if not playback_thread.is_alive() or stop_speaking_event.is_set():
                return
            chunk, _ = stream.read(CHUNK_SIZE)
            frames.append(chunk.copy())
        if not frames or not playback_thread.is_alive() or stop_speaking_event.is_set():
            return
        audio = np.concatenate(frames, axis=0).flatten().astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(audio ** 2)))
        if rms < BARGE_IN_RMS_THRESHOLD:
            continue
        transcript = transcribe(whisper_model, audio)
        cleaned = re.sub(r"[?.!,]+", " ", transcript.lower()).strip()
        if re.search(r"\b(?:echo\s+stop|jarvis\s+stop|stop|wait|cancel|quiet|shut\s+up)\b", cleaned):
            interrupt_speaking()
            return


def process_command(
    text,
    voice=None,
    status_callback=None,
    whisper_s=0.0,
    s_evt=None,
    g_evt=None,
    stream=None,
    whisper_model=None,
):
    global conversation_active_until
    active_start = s_evt or start_event
    active_gaming = g_evt or gaming_mode_event

    emit_status(status_callback, "Processing", command=text)
    kind, local_reply = handle_local_command(text)
    print(f"[Voice Heard] {text!r} -> [Routed] {kind or 'OLLAMA'} ({normalize_command(text)!r})")
    if kind == "__INTERRUPT__":
        active_gaming.clear()
        active_start.set()
        emit_status(status_callback, "Listening")
        return False

    stop_speaking_event.clear()
    active_voice = voice or get_voice()
    if kind == "__SLEEP__":
        emit_status(status_callback, "Speaking", reply=local_reply)
        speak(active_voice, local_reply, status_callback=status_callback)
        conversation_active_until = 0.0
        emit_status(status_callback, current_idle_status(active_start, active_gaming))
        return False

    if kind == "__GAMING_MODE_OFF__":
        active_gaming.clear()
        active_start.set()
        emit_status(status_callback, "Speaking", reply=local_reply)
        tts_s = speak(active_voice, local_reply, status_callback=status_callback)
        conversation_active_until = time.time() + 15.0
        emit_status(
            status_callback,
            "Listening",
            command=text,
            reply=local_reply,
            stats=f"Whisper: {whisper_s:.2f}s | Ollama: 0.00s | TTS: {tts_s:.2f}s",
        )
        return False

    if kind == "__GAMING_MODE__":
        conversation_active_until = 0.0
        unload_ollama()
        emit_status(status_callback, "Speaking", reply=local_reply)
        tts_s = speak(active_voice, local_reply, status_callback=status_callback)
        active_gaming.set()
        active_start.clear()
        stats = f"Whisper: {whisper_s:.2f}s | Ollama: 0.00s | TTS: {tts_s:.2f}s"
        emit_status(
            status_callback,
            "Sleeping (Gaming Mode)",
            command=text,
            reply=local_reply,
            stats=stats,
        )
        return True

    if kind == "__TOOL__":
        ollama_s = 0.0
        reply = local_reply
    else:
        t1 = time.perf_counter()
        reply = ask_ollama(text)
        ollama_s = time.perf_counter() - t1

    if stop_speaking_event.is_set():
        emit_status(status_callback, "Listening")
        return False

    emit_status(status_callback, "Speaking", reply=reply)
    if stream is not None and whisper_model is not None:
        tts_box = [0.0]

        def _speak_bg():
            tts_box[0] = speak(active_voice, reply, status_callback=status_callback)

        playback_thread = threading.Thread(target=_speak_bg, daemon=True)
        playback_thread.start()
        _listen_for_barge_in(stream, whisper_model, playback_thread)
        playback_thread.join(timeout=0.5)
        tts_s = tts_box[0]
    else:
        tts_s = speak(active_voice, reply, status_callback=status_callback)

    conversation_active_until = time.time() + 15.0
    if stop_speaking_event.is_set():
        emit_status(status_callback, "Listening")
        return False
    stats = f"Whisper: {whisper_s:.2f}s | Ollama: {ollama_s:.2f}s | TTS: {tts_s:.2f}s"
    print(stats)
    emit_status(
        status_callback,
        current_idle_status(active_start, active_gaming),
        command=text,
        reply=reply,
        stats=stats,
    )
    return False


def process_text_command(text, status_callback=None):
    cleaned = text.strip()
    if not cleaned:
        return
    emit_status(status_callback, "Processing", command=cleaned)
    try:
        process_command(cleaned, status_callback=status_callback)
    except Exception:
        emit_status(status_callback, current_idle_status())


def run_jarvis(
    start_evt=None,
    stop_evt=None,
    gaming_evt=None,
    status_callback=None,
):
    s_evt = start_evt or start_event
    x_evt = stop_evt or stop_event
    g_evt = gaming_evt or gaming_mode_event

    os.makedirs(TEMP_DIR, exist_ok=True)
    refresh_app_index()
    voice = get_voice()
    wake_model = Model(wakeword_models=[WAKE_WORD], inference_framework="onnx")
    whisper_model = load_whisper_model()

    while not x_evt.is_set():
        if g_evt.is_set():
            unload_ollama()
            s_evt.clear()
            emit_status(status_callback, "Sleeping (Gaming Mode)")
            while g_evt.is_set() and not x_evt.is_set():
                time.sleep(0.1)
            continue

        if not s_evt.is_set():
            emit_status(status_callback, "Stopped")
            while not s_evt.is_set() and not g_evt.is_set() and not x_evt.is_set():
                time.sleep(0.1)
            continue

        with sd.InputStream(
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=CHUNK_SIZE,
        ) as stream:
            emit_status(status_callback, "Listening")
            print("Echo is ready...")
            while s_evt.is_set() and not g_evt.is_set() and not x_evt.is_set():
                global conversation_active_until
                chunk, _ = stream.read(CHUNK_SIZE)
                in_followup = time.time() < conversation_active_until
                chunk_rms = float(np.sqrt(np.mean((chunk.astype(np.float32) / 32768.0) ** 2)))
                prediction = wake_model.predict(chunk.flatten())
                wake_hit = prediction.get(WAKE_WORD, 0.0) >= WAKE_THRESHOLD
                speech_hit = chunk_rms >= SPEECH_RMS_THRESHOLD
                if wake_hit or (in_followup and speech_hit) or (not in_followup and speech_hit):
                    if wake_hit:
                        conversation_active_until = time.time() + 15.0
                    wake_model.reset()
                    emit_status(status_callback, "Processing")
                    try:
                        audio = record_audio(stream, RECORD_SECONDS)
                        duration = len(audio) / SAMPLE_RATE
                        rms = float(np.sqrt(np.mean(audio ** 2))) if len(audio) > 0 else 0.0
                        print(f"[Mic Triggered] duration={duration:.2f}s rms={rms:.4f}")
                        t0 = time.perf_counter()
                        text = transcribe(whisper_model, audio)
                        whisper_s = time.perf_counter() - t0
                        print(f"[Whisper Raw] {text}")
                        if text:
                            if not wake_hit and not in_followup:
                                if not has_echo_wake_word(text):
                                    print(f"[Ignored - No Wake Word] {text}")
                                    emit_status(status_callback, "Listening")
                                    wake_model.reset()
                                    if stream.read_available > 0:
                                        stream.read(stream.read_available)
                                    continue
                                conversation_active_until = time.time() + 15.0
                                if not normalize_command(text):
                                    emit_status(status_callback, "Listening")
                                    wake_model.reset()
                                    if stream.read_available > 0:
                                        stream.read(stream.read_available)
                                    continue
                            entered_gaming = process_command(
                                text,
                                status_callback=status_callback,
                                whisper_s=whisper_s,
                                s_evt=s_evt,
                                g_evt=g_evt,
                                stream=stream,
                                whisper_model=whisper_model,
                            )
                            if entered_gaming:
                                break
                        else:
                            emit_status(status_callback, "Listening")
                    except Exception as exc:
                        print(f"[Whisper Error] {exc}")
                        emit_status(status_callback, "Listening")
                    wake_model.reset()
                    if stream.read_available > 0:
                        stream.read(stream.read_available)

    emit_status(status_callback, "Stopped")


def main():
    start_event.set()
    run_jarvis(start_event, stop_event, gaming_mode_event)


if __name__ == "__main__":
    main()
