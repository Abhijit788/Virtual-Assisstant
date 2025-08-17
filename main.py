#!/usr/bin/env python3
# main.py — Always-listening, voice-first desktop assistant (no wake word)
# Capabilities:
#   - Robust app opening (Figma, Settings, Microsoft Store, Teams, Spotify, WhatsApp, Telegram, Slack, etc.)
#   - Exit phrases: exit, quit, stop assistant, goodbye
#   - Google search, open website
#   - YouTube & Spotify: search/play via browser; Spotify desktop supported
#   - Email aliases + hybrid email flow (recipient typed; subject/message by voice)
#   - System controls: volume up/down/mute, screenshot, lock screen
#   - Project launcher and external aliases.json for custom mappings
#   - Calendar & reminders (local) with better PM parsing; interactive event creation prompts
#   - Notes & To‑dos (local) with “todo/to do” variants; list and clear
#   - Messaging quick-send (WhatsApp/Telegram/Slack) via app/web with follow-up message capture
#   - Media control: play/pause/next/previous (best-effort)
#
# Requirements:
#   pip install SpeechRecognition pyttsx3 pyaudio
# Email (optional):
#   export ASSISTANT_EMAIL_FROM="your@gmail.com"
#   export ASSISTANT_EMAIL_PASS="your_app_password"
#
# Optional env (future integrations):
#   GOOGLE_CALENDAR_TOKEN=...  OUTLOOK_TOKEN=...  NOTION_TOKEN=...  SLACK_WEBHOOK_URL=...
#
# Optional files next to main.py:
#   aliases.json  todos.json  notes.md  reminders.json  events.json

import os
import platform
import time
import webbrowser
import subprocess
import smtplib
import ssl
import re
import sys
import json
from email.mime.text import MIMEText as _MIMEText
from urllib.parse import quote_plus
from pathlib import Path
from datetime import datetime, timedelta

# Fix import alias for MIMEText to use consistent name
MIMEText = _MIMEText

try:
    import speech_recognition as sr
except Exception:
    sr = None
try:
    import pyttsx3
except Exception:
    pyttsx3 = None

ASSISTANT_NAME = "Assistant"
LANG = "en-IN"

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465
EMAIL_FROM = os.getenv("ASSISTANT_EMAIL_FROM", "")
EMAIL_PASS = os.getenv("ASSISTANT_EMAIL_PASS", "")

EXIT_PHRASES = [
    "exit", "quit", "close assistant", "stop assistant", "stop running",
    "terminate", "shutdown", "shut down", "goodbye", "bye"
]

# -------- Config & Aliases --------
SCRIPT_DIR = Path(__file__).resolve().parent
ALIASES_FILE = SCRIPT_DIR / "aliases.json"
USER_APP_ALIASES = {}
USER_EMAIL_ALIASES = {}
USER_PROJECT_LAUNCHERS = {}

# Local data files
TODOS_FILE = SCRIPT_DIR / "todos.json"
NOTES_FILE = SCRIPT_DIR / "notes.md"
REMINDERS_FILE = SCRIPT_DIR / "reminders.json"
EVENTS_FILE = SCRIPT_DIR / "events.json"

def load_user_aliases():
    global USER_APP_ALIASES, USER_EMAIL_ALIASES, USER_PROJECT_LAUNCHERS
    if ALIASES_FILE.exists():
        try:
            data = json.loads(ALIASES_FILE.read_text(encoding="utf-8"))
            USER_APP_ALIASES = data.get("app_aliases", {}) or {}
            USER_EMAIL_ALIASES = data.get("email_aliases", {}) or {}
            USER_PROJECT_LAUNCHERS = data.get("project_launchers", {}) or {}
        except Exception as e:
            print(f"[Alias file error] {e}")

def read_json(path: Path, default):
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"[Read JSON error] {path}: {e}")
    return default

def write_json(path: Path, data):
    try:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return True
    except Exception as e:
        print(f"[Write JSON error] {path}: {e}")
        return False

# ------------ Simple short-term context ------------
LAST_INTENT = {"type": None, "data": {}}
def set_last_intent(t, data=None):
    global LAST_INTENT
    LAST_INTENT = {"type": t, "data": (data or {})}
def get_last_intent():
    return LAST_INTENT

# ------------ Speech I/O ------------
def speak(text: str):
    print(f"{ASSISTANT_NAME}: {text}")
    if pyttsx3 is None:
        return
    try:
        engine = pyttsx3.init()
        rate = engine.getProperty('rate')
        engine.setProperty('rate', min(200, rate))
        engine.say(text)
        engine.runAndWait()
    except Exception as e:
        print(f"[TTS error] {e}")

def listen_blocking(timeout=None, phrase_time_limit=8) -> str:
    if sr is None:
        time.sleep(0.5)
        return ""
    r = sr.Recognizer()
    with sr.Microphone() as source:
        try:
            r.adjust_for_ambient_noise(source, duration=0.4)
        except Exception:
            pass
        try:
            audio = r.listen(source, timeout=timeout, phrase_time_limit=phrase_time_limit)
        except Exception:
            return ""
    try:
        query = r.recognize_google(audio, language=LANG)
        print(f"User: {query}")
        return query.strip()
    except sr.UnknownValueError:
        return ""
    except Exception as e:
        print(f"[STT error] {e}")
        return ""

# ------------ URL actions ------------
def open_website(url: str):
    url = url.strip()
    if not re.match(r'^https?://', url):
        url = "https://" + url
    webbrowser.open(url)

def google_search(query: str):
    webbrowser.open(f"https://www.google.com/search?q={quote_plus(query)}")

def open_youtube_search(query: str):
    url = f"https://www.youtube.com/results?search_query={quote_plus(query)}"
    webbrowser.open(url)

def open_spotify_search(query: str):
    url = f"https://open.spotify.com/search/{quote_plus(query)}"
    webbrowser.open(url)

def open_ytmusic_search(query: str):
    url = f"https://music.youtube.com/search?q={quote_plus(query)}"
    webbrowser.open(url)

def play_youtube_song_or_video(phrase: str):
    cleaned = phrase.strip()
    if not cleaned:
        speak("Please say the song or video name.")
        return
    speak(f"Opening YouTube for {cleaned}.")
    open_youtube_search(cleaned)

def play_spotify_query(phrase: str):
    cleaned = phrase.strip()
    if not cleaned:
        speak("Please say the song, artist, or playlist name.")
        return
    speak(f"Opening Spotify for {cleaned}.")
    open_spotify_search(cleaned)

def play_ytmusic_query(phrase: str):
    cleaned = phrase.strip()
    if not cleaned:
        speak("Please say the song, artist, or playlist name.")
        return
    speak(f"Opening YouTube Music for {cleaned}.")
    open_ytmusic_search(cleaned)

# ------------ System controls ------------
def system_volume(delta: int = 0, mute: bool = False):
    system = platform.system()
    try:
        if system == "Windows":
            if mute:
                subprocess.Popen(["powershell", "-Command", "(new-object -com wscript.shell).SendKeys([char]173)"], shell=True)
            else:
                key = 175 if delta > 0 else 174
                steps = abs(delta) // 2 if abs(delta) > 0 else 2
                for _ in range(max(1, steps)):
                    subprocess.Popen(["powershell", f"-Command", f"(new-object -com wscript.shell).SendKeys([char]{key})"], shell=True)
        elif system == "Darwin":
            if mute:
                subprocess.Popen(["osascript", "-e", 'set volume output muted true'])
            else:
                script = f'''
                set cur to output volume of (get volume settings)
                set nv to cur + {delta if delta else 10}
                if nv > 100 then set nv to 100
                if nv < 0 then set nv to 0
                set volume output volume nv
                '''
                subprocess.Popen(["osascript", "-e", script])
        else:
            if mute:
                subprocess.Popen(["pactl", "set-sink-mute", "@DEFAULT_SINK@", "toggle"])
            else:
                sign = "+" if delta > 0 else "-"
                step = f"{abs(delta) if abs(delta)>0 else 10}%"
                subprocess.Popen(["pactl", "set-sink-volume", "@DEFAULT_SINK@", f"{sign}{step}"])
    except Exception as e:
        print(f"[Volume control error] {e}")

def take_screenshot():
    system = platform.system()
    try:
        if system == "Windows":
            subprocess.Popen(["snippingtool"], shell=True)
            speak("Opened Snipping Tool for screenshot.")
            return
        elif system == "Darwin":
            ts = time.strftime("%Y-%m-%d_%H-%M-%S")
            path = str(Path.home() / f"Desktop/screenshot_{ts}.png")
            subprocess.Popen(["screencapture", "-i", path])
            speak("Taking screenshot. Select the area.")
            return
        else:
            try:
                subprocess.Popen(["gnome-screenshot", "-i"])
                speak("Taking screenshot.")
                return
            except Exception:
                pass
        speak("Screenshot tool not available.")
    except Exception as e:
        print(f"[Screenshot error] {e}")

def lock_screen():
    system = platform.system()
    try:
        if system == "Windows":
            subprocess.Popen(["rundll32.exe", "user32.dll,LockWorkStation"])
        elif system == "Darwin":
            subprocess.Popen(["/System/Library/CoreServices/Menu Extras/User.menu/Contents/Resources/CGSession", "-suspend"])
        else:
            for cmd in [["gnome-screensaver-command", "-l"], ["loginctl", "lock-session"], ["xdg-screensaver", "lock"]]:
                try:
                    subprocess.Popen(cmd)
                    break
                except Exception:
                    continue
        speak("Screen locked.")
    except Exception as e:
        print(f"[Lock error] {e}")

# ------------ Robust app opening ------------
def title_case_guess(name: str) -> str:
    return " ".join(w.capitalize() for w in re.split(r"\s+", name.strip()) if w)

def run_windows_candidates(candidates):
    for cand in candidates:
        try:
            c = os.path.expandvars(cand)
            subprocess.Popen([c], shell=True)
            return True
        except Exception:
            continue
    return False

def run_app_target(system: str, target):
    try:
        if system == "Windows":
            if isinstance(target, list):
                return run_windows_candidates(target)
            if isinstance(target, str) and target.lower().startswith(("ms-settings:", "ms-windows-store:")):
                subprocess.Popen(["start", "", target], shell=True)
                return True
            t = os.path.expandvars(target)
            subprocess.Popen([t], shell=True)
            return True
        elif system == "Darwin":
            if isinstance(target, str) and target.endswith(".app"):
                subprocess.Popen(["open", target])
            elif isinstance(target, str):
                subprocess.Popen([target])
            else:
                return False
            return True
        else:
            if isinstance(target, str):
                subprocess.Popen([target])
                return True
            return False
    except Exception:
        return False

def try_open_appname(system: str, name: str) -> bool:
    if not name:
        return False
    try:
        if system == "Windows":
            subprocess.Popen([name], shell=True)
            return True
        elif system == "Darwin":
            subprocess.Popen(["open", "-a", name])
            return True
        else:
            subprocess.Popen([name])
            return True
    except Exception:
        return False

def open_application(app_name_raw: str) -> bool:
    system = platform.system()
    app_norm = app_name_raw.strip().lower()

    aliases = {
        "vs code": "vscode",
        "visual studio code": "vscode",
        "code": "vscode",
        "google chrome": "chrome",
        "chrome browser": "chrome",
        "microsoft edge": "edge",
        "system settings": "settings",
        "preferences": "settings",
        "finder": "finder",
        "files": "finder",
        "file explorer": "explorer",
        "explorer": "explorer",
        "terminal": "terminal",
        "iterm": "iterm",
        "microsoft store": "msstore",
        "ms store": "msstore",
        "store": "msstore",
        "microsoft teams": "teams",
        "ms teams": "teams",
        "teams": "teams",
        "spotify app": "spotify",
        "spotify": "spotify",
        "youtube music": "ytmusic",
        "yt music": "ytmusic",
        "settings": "settings",
        "figma": "figma",
        "slack": "slack",
        "whatsapp": "whatsapp",
        "telegram": "telegram",
    }

    user_override = USER_APP_ALIASES.get(app_norm)
    if user_override:
        return run_app_target(system, user_override)

    key = aliases.get(app_norm, app_norm)

    targets = {
        "chrome": {
            "Windows": r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            "Darwin": "/Applications/Google Chrome.app",
            "Linux": "google-chrome",
        },
        "edge": {
            "Windows": r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            "Darwin": "/Applications/Microsoft Edge.app",
            "Linux": "microsoft-edge",
        },
        "vscode": {
            "Windows": r"C:\Users\%USERNAME%\AppData\Local\Programs\Microsoft VS Code\Code.exe",
            "Darwin": "/Applications/Visual Studio Code.app",
            "Linux": "code",
        },
        "notepad": {
            "Windows": "notepad.exe",
        },
        "calculator": {
            "Windows": "calc.exe",
            "Darwin": "/System/Applications/Calculator.app",
            "Linux": "gnome-calculator",
        },
        "settings": {
            "Windows": "ms-settings:",
            "Darwin": "/System/Applications/System Settings.app",
            "Linux": "gnome-control-center",
        },
        "figma": {
            "Windows": r"C:\Users\%USERNAME%\AppData\Local\Figma\Figma.exe",
            "Darwin": "/Applications/Figma.app",
            "Linux": "figma-linux",
        },
        "finder": {
            "Darwin": "/System/Library/CoreServices/Finder.app",
        },
        "explorer": {
            "Windows": "explorer.exe",
        },
        "terminal": {
            "Windows": "wt.exe",
            "Darwin": "/System/Applications/Utilities/Terminal.app",
            "Linux": "gnome-terminal",
        },
        "iterm": {
            "Darwin": "/Applications/iTerm.app",
        },
        "msstore": {
            "Windows": "ms-windows-store:",
            "Darwin": None,
            "Linux": None,
        },
        "teams": {
            "Windows": r"C:\Users\%USERNAME%\AppData\Local\Microsoft\WindowsApps\ms-teams.exe",
            "Darwin": "/Applications/Microsoft Teams.app",
            "Linux": "teams",
        },
        "spotify": {
            "Windows": r"C:\Users\%USERNAME%\AppData\Local\Microsoft\WindowsApps\Spotify.exe",
            "Darwin": "/Applications/Spotify.app",
            "Linux": "spotify",
        },
        "ytmusic": {
            "Windows": None,
            "Darwin": None,
            "Linux": None,
        },
        "slack": {
            "Windows": r"C:\Users\%USERNAME%\AppData\Local\slack\slack.exe",
            "Darwin": "/Applications/Slack.app",
            "Linux": "slack",
        },
        "whatsapp": {
            "Windows": [
                r"C:\Users\%USERNAME%\AppData\Local\WhatsApp\WhatsApp.exe",
                r"C:\Program Files\WindowsApps\5319275A.WhatsAppDesktop_*\WhatsApp.exe",
                r"C:\Users\%USERNAME%\AppData\Local\Microsoft\WindowsApps\WhatsApp.exe"
            ],
            "Darwin": "/Applications/WhatsApp.app",
            "Linux": "whatsapp-for-linux",
        },
        "telegram": {
            "Windows": r"C:\Users\%USERNAME%\AppData\Roaming\Telegram Desktop\Telegram.exe",
            "Darwin": "/Applications/Telegram.app",
            "Linux": "telegram-desktop",
        },
    }

    mapped = targets.get(key, {})
    target = mapped.get(system)
    if target:
        if target is not None and run_app_target(system, target):
            return True

    if system == "Darwin":
        guess = title_case_guess(app_norm)
        if try_open_appname(system, guess):
            return True
        for candidate in [app_name_raw.strip(), app_name_raw.strip().title()]:
            if try_open_appname(system, candidate):
                return True

    if try_open_appname(system, app_name_raw.strip()):
        return True

    if system == "Linux":
        try:
            subprocess.Popen(["xdg-open", app_name_raw.strip()])
            return True
        except Exception:
            pass

    return False

# ------------ Email ------------
def send_email(to_addr: str, subject: str, body: str) -> bool:
    if not EMAIL_FROM or not EMAIL_PASS:
        speak("Email not configured. Set ASSISTANT_EMAIL_FROM and ASSISTANT_EMAIL_PASS.")
        return False
    try:
        msg = MIMEText(body, "plain", "utf-8")
        msg['Subject'] = subject
        msg['From'] = EMAIL_FROM
        msg['To'] = to_addr
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=context) as server:
            server.login(EMAIL_FROM, EMAIL_PASS)
            server.sendmail(EMAIL_FROM, [to_addr], msg.as_string())
        return True
    except Exception as e:
        print(f"[Email error] {e}")
        return False

# ------------ Project launcher ------------
def launch_project(name: str) -> bool:
    key = name.strip().lower()
    cfg = USER_PROJECT_LAUNCHERS.get(key)
    if not cfg:
        return False
    ok = True
    for app in cfg.get("apps", []):
        ok = open_application(app) and ok
    for p in cfg.get("paths", []):
        p_str = os.path.expandvars(p)
        system = platform.system()
        try:
            if system == "Windows":
                os.startfile(p_str)  # type: ignore
            elif system == "Darwin":
                subprocess.Popen(["open", p_str])
            else:
                subprocess.Popen(["xdg-open", p_str])
        except Exception as e:
            print(f"[Project path open error] {e}")
            ok = False
    for u in cfg.get("urls", []):
        open_website(u)
    return ok

# ------------ Calendar & Reminders (local) ------------
def parse_datetime_from_phrase(phrase: str):
    p = phrase.lower()
    now = datetime.now()
    try:
        # time: HH:MM with pm/am suffix anywhere OR "6 pm"/"6 p.m."
        hour = None; minute = 0
        m = re.search(r'(\d{1,2}):(\d{2})', p)
        if m:
            hour = int(m.group(1)); minute = int(m.group(2))
            if re.search(r'\b(p\.?m\.?|pm)\b', p):
                if hour is not None and hour < 12:
                    hour += 12
        else:
            m = re.search(r'(\d{1,2})\s*(a\.?m\.?|p\.?m\.?|am|pm)\b', p)
            if m:
                h = int(m.group(1)); ampm = m.group(2).replace(".", "")
                if h == 12:
                    hour = 0 if ampm == "am" else 12
                else:
                    hour = h if ampm == "am" else h + 12

        date = now.date()
        if "day after tomorrow" in p:
            date = date + timedelta(days=2)
        elif "tomorrow" in p:
            date = date + timedelta(days=1)
        elif "today" in p:
            pass
        else:
            m = re.search(r'(\d{1,2})\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)', p)
            if m:
                day = int(m.group(1))
                mon_map = {"jan":1,"feb":2,"mar":3,"apr":4,"may":5,"jun":6,"jul":7,"aug":8,"sep":9,"oct":10,"nov":11,"dec":12}
                month = mon_map[m.group(2)]
                year = now.year
                date = datetime(year, month, day).date()
            else:
                m = re.search(r'(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?', p)
                if m:
                    day = int(m.group(1)); month = int(m.group(2)); year = int(m.group(3)) if m.group(3) else now.year
                    if year < 100: year += 2000
                    date = datetime(year, month, day).date()
                else:
                    m = re.search(r'(\d{4})-(\d{2})-(\d{2})', p)
                    if m:
                        year = int(m.group(1)); month = int(m.group(2)); day = int(m.group(3))
                        date = datetime(year, month, day).date()

        if hour is None:
            hour = 9  # default morning
        return datetime(date.year, date.month, date.day, hour, minute)
    except Exception as e:
        print(f"[Datetime parse error] {e}")
        return None

def add_event_local(title: str, when_dt: datetime):
    events = read_json(EVENTS_FILE, [])
    events.append({"title": title, "when": when_dt.isoformat()})
    write_json(EVENTS_FILE, events)

def list_events_local(limit=5):
    events = read_json(EVENTS_FILE, [])
    def parse_iso(x):
        try:
            return datetime.fromisoformat(x["when"])
        except Exception:
            return datetime.max
    events.sort(key=lambda x: parse_iso(x))
    now = datetime.now()
    upcoming = [e for e in events if parse_iso(e) >= now]
    return upcoming[:limit]

def add_reminder_local(text: str, when_dt: datetime):
    rems = read_json(REMINDERS_FILE, [])
    rems.append({"text": text, "when": when_dt.isoformat(), "done": False})
    write_json(REMINDERS_FILE, rems)

def due_reminders_local():
    rems = read_json(REMINDERS_FILE, [])
    now = datetime.now()
    due = []
    for r in rems:
        try:
            when = datetime.fromisoformat(r["when"])
            if not r.get("done") and when <= now:
                due.append(r)
        except Exception:
            continue
    return due

def mark_reminder_done(rem):
    rems = read_json(REMINDERS_FILE, [])
    for r in rems:
        if r["text"] == rem["text"] and r["when"] == rem["when"]:
            r["done"] = True
            break
    write_json(REMINDERS_FILE, rems)

# ------------ Notes & To‑dos ------------
def add_todo(item: str):
    todos = read_json(TODOS_FILE, [])
    todos.append({"text": item, "ts": time.time(), "done": False})
    write_json(TODOS_FILE, todos)

def list_todos():
    todos = read_json(TODOS_FILE, [])
    return [t for t in todos if not t.get("done")]

def clear_todos():
    write_json(TODOS_FILE, [])
    return True

def add_note_line(text: str):
    try:
        with open(NOTES_FILE, "a", encoding="utf-8") as f:
            f.write(f"- {datetime.now().isoformat(timespec='minutes')}: {text}\n")
        return True
    except Exception as e:
        print(f"[Notes write error] {e}")
        return False

# ------------ Messaging quick-send ------------
def send_whatsapp_quick(name_or_number: str, text: str):
    num = re.sub(r'\D', '', name_or_number)
    if len(num) >= 10:
        url = f"https://wa.me/{num}?text={quote_plus(text)}"
        open_website(url)
        speak("Opening WhatsApp chat link.")
    else:
        if not open_application("WhatsApp"):
            open_website("https://web.whatsapp.com")
        speak("Opened WhatsApp. Please send the message.")

def send_telegram_quick(username: str, text: str):
    if not open_application("Telegram"):
        open_website(f"https://t.me/{username}?text={quote_plus(text)}")
    else:
        open_website(f"tg://resolve?domain={username}&text={quote_plus(text)}")
    speak("Opened Telegram.")

def send_slack_quick(workspace_hint: str, text: str):
    if not open_application("Slack"):
        open_website("https://slack.com/signin")
    speak("Opened Slack. Please choose a channel or DM and send the message.")

# ------------ Media control (best-effort) ------------
def media_control(action: str):
    system = platform.system()
    try:
        if system == "Windows":
            key_map = {"playpause": 179, "next": 176, "prev": 177}
            key = key_map.get(action)
            if key:
                subprocess.Popen(["powershell", "-Command", f"(new-object -com wscript.shell).SendKeys([char]{key})"], shell=True)
                return True
        elif system == "Darwin":
            # Best-effort via AppleScript; for reliability, consider tools or app scripting
            if action == "playpause":
                subprocess.Popen(["osascript", "-e", 'tell application "System Events" to key code 16 using {command down}'])
            elif action == "next":
                subprocess.Popen(["osascript", "-e", 'tell application "System Events" to key code 19 using {command down}'])
            elif action == "prev":
                subprocess.Popen(["osascript", "-e", 'tell application "System Events" to key code 18 using {command down}'])
            return True
        else:
            cmd = None
            if action == "playpause": cmd = ["playerctl", "play-pause"]
            elif action == "next": cmd = ["playerctl", "next"]
            elif action == "prev": cmd = ["playerctl", "previous"]
            if cmd:
                subprocess.Popen(cmd)
                return True
    except Exception as e:
        print(f"[Media control error] {e}")
    return False

# ------------ Dev helpers ------------
def dev_create_flask_project():
    speak("Creating Flask project in the current directory.")
    try:
        os.makedirs("flask_app", exist_ok=True)
        app_py = Path("flask_app/app.py")
        app_py.write_text(
            'from flask import Flask\napp = Flask(__name__)\n\n@app.route("/")\n'
            'def hello():\n    return "Hello, Flask!"\n\n'
            'if __name__ == "__main__":\n    app.run(debug=True)\n',
            encoding="utf-8"
        )
        speak("Flask project scaffolded at ./flask_app. Run: python app.py")
    except Exception as e:
        print(f"[Flask create error] {e}")
        speak("Failed to create Flask project.")

def dev_start_react_app():
    speak("Starting a React app scaffold in the current directory.")
    try:
        subprocess.Popen(["npx", "create-react-app", "react-app"])
        speak("Creating React app 'react-app'. This may take a few minutes.")
    except Exception as e:
        print(f"[React create error] {e}")
        speak("Failed to start React app.")

def dev_git_add_all():
    speak("Running git add all.")
    try:
        subprocess.Popen(["git", "add", "-A"])
    except Exception as e:
        print(f"[Git add error] {e}")
        speak("Failed to run git add.")

def dev_git_commit(msg: str):
    speak("Committing changes.")
    try:
        msg = msg or "update"
        subprocess.Popen(["git", "commit", "-m", msg])
    except Exception as e:
        print(f"[Git commit error] {e}")
        speak("Failed to commit.")

def dev_git_push():
    speak("Pushing to remote.")
    try:
        subprocess.Popen(["git", "push"])
    except Exception as e:
        print(f"[Git push error] {e}")
        speak("Failed to push.")

def dev_run_tests():
    speak("Running tests.")
    try:
        try:
            subprocess.Popen(["pytest"])
        except Exception:
            subprocess.Popen(["python", "-m", "unittest", "discover"])
    except Exception as e:
        print(f"[Run tests error] {e}")
        speak("Failed to run tests.")

def dev_start_dev_server():
    speak("Starting dev server.")
    try:
        try:
            subprocess.Popen(["npm", "start"])
        except Exception:
            subprocess.Popen(["flask", "run"])
    except Exception as e:
        print(f"[Dev server error] {e}")
        speak("Failed to start dev server.")

def dev_open_project_folder(path: str):
    if not path:
        speak("No folder specified.")
        return
    system = platform.system()
    path = os.path.expandvars(path)
    try:
        if system == "Windows":
            os.startfile(path)  # type: ignore
        elif system == "Darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
        speak("Opened project folder.")
    except Exception as e:
        print(f"[Open folder error] {e}")
        speak("Failed to open folder.")

# ------------ Intent handling helpers ------------
def is_exit_phrase(text: str) -> bool:
    tl = text.lower().strip()
    return any(p in tl for p in EXIT_PHRASES)

# ------------ Intent handling ------------
def execute_task(command_raw: str):
    if not command_raw:
        return

    # Announce due reminders every turn
    for r in due_reminders_local():
        speak(f"Reminder: {r['text']}.")
        mark_reminder_done(r)

    if is_exit_phrase(command_raw):
        speak("Goodbye.")
        sys.exit(0)

    command = command_raw.strip()
    cl = command.lower().strip()

    # Continuation handling
    li = get_last_intent()
    # Follow-up: attach "for/about/regarding ..." to last reminder text
    if li["type"] == "reminder" and re.match(r"^(for|about|regarding)\s+", cl):
        suffix = re.sub(r"^(for|about|regarding)\s+", "", command, flags=re.IGNORECASE).strip()
        if suffix:
            rems = read_json(REMINDERS_FILE, [])
            if rems:
                rems[-1]["text"] = f"{li['data'].get('text','Reminder')} — {suffix}"
                write_json(REMINDERS_FILE, rems)
                speak("Updated the reminder.")
        set_last_intent(None)
        return

    # Follow-up: pending messaging content
    if li["type"] == "await_message":
        text = command
        ch = li["data"]["channel"]
        if ch == "whatsapp":
            send_whatsapp_quick(li["data"]["recipient"], text)
        elif ch == "telegram":
            send_telegram_quick(li["data"]["recipient"], text)
        elif ch == "slack":
            send_slack_quick(li["data"]["recipient"], text)
        set_last_intent(None)
        return

    # Quick category intents
    if cl in ["calendar", "schedule", "events"]:
        evs = list_events_local(limit=5)
        if not evs:
            speak("No upcoming events.")
        else:
            for e in evs:
                try:
                    when = datetime.fromisoformat(e["when"])
                    speak(f"{e['title']} at {when.strftime('%b %d %I:%M %p')}.")
                except Exception:
                    speak(e["title"])
        return

    if cl in ["todos", "to dos", "list todos", "list to dos"]:
        todos = list_todos()
        if not todos:
            speak("Your to‑do list is empty.")
        else:
            for t in todos:
                speak(t["text"])
        return

    if cl in ["notes", "list notes", "show notes"]:
        try:
            if not NOTES_FILE.exists():
                speak("No notes yet.")
            else:
                lines = NOTES_FILE.read_text(encoding="utf-8").strip().splitlines()
                if not lines:
                    speak("No notes yet.")
                else:
                    for line in lines[-5:]:
                        speak(line.lstrip("- ").strip())
        except Exception:
            speak("Couldn't read notes.")
        return

    if cl in ["list", "help list"]:
        speak("Say: list todos, list notes, or say calendar to hear your schedule.")
        return

    # System controls
    if re.search(r"\bvolume up\b|\bincrease volume\b", cl):
        system_volume(delta=10, mute=False); speak("Volume up."); return
    if re.search(r"\bvolume down\b|\bdecrease volume\b", cl):
        system_volume(delta=-10, mute=False); speak("Volume down."); return
    if "mute" in cl:
        system_volume(mute=True); speak("Toggled mute."); return
    if "screenshot" in cl or "take a screenshot" in cl:
        take_screenshot(); return
    if "lock screen" in cl or "lock the screen" in cl or cl == "lock":
        lock_screen(); return

    # Project launcher
    m_proj = re.match(r"^(open|start|launch)\s+(.+)$", cl)
    if m_proj:
        candidate = re.sub(r"^(open|start|launch)\s+", "", command, flags=re.IGNORECASE).strip()
        if candidate and launch_project(candidate.lower()):
            speak(f"Opening {candidate}."); return

    # Dev helpers
    if cl.startswith("create a new flask project") or cl.startswith("create flask project"):
        dev_create_flask_project(); return
    if cl.startswith("start a react app") or cl.startswith("create react app") or cl.startswith("start react app"):
        dev_start_react_app(); return
    if cl.startswith("git add"):
        dev_git_add_all(); return
    if cl.startswith("git commit") or "commit with message" in cl:
        msg = ""
        m = re.search(r'commit (?:with )?message (.+)$', command, flags=re.IGNORECASE)
        if m: msg = m.group(1).strip().strip('"').strip("'")
        dev_git_commit(msg); return
    if cl.startswith("git push"):
        dev_git_push(); return
    if cl.startswith("run tests"):
        dev_run_tests(); return
    if cl.startswith("start dev server") or cl.startswith("start the dev server"):
        dev_start_dev_server(); return
    if cl.startswith("open project ") or cl.startswith("open folder "):
        path = re.sub(r"^open (project|folder)\s+", "", command, flags=re.IGNORECASE).strip()
        dev_open_project_folder(path); return

    # Spotify / YouTube Music
    if cl == "open spotify":
        if open_application("spotify"): speak("Opening Spotify.")
        else: speak("Failed to open Spotify.")
        return
    ms1 = re.match(r"^open\s+spotify\s+(.+)$", cl)
    ms2 = re.match(r"^play\s+(.+)\s+on\s+spotify$", cl)
    if ms1:
        phrase = command[len("open spotify "):].strip(); play_spotify_query(phrase); return
    if ms2:
        phrase = re.sub(r"^play\s+", "", command, flags=re.IGNORECASE)
        phrase = re.sub(r"\s+on\s+spotify$", "", phrase, flags=re.IGNORECASE).strip()
        play_spotify_query(phrase); return

    if cl == "open youtube music" or cl == "open ytmusic":
        speak("Opening YouTube Music."); open_website("https://music.youtube.com"); return
    ym1 = re.match(r"^open\s+(youtube music|ytmusic)\s+(.+)$", cl)
    ym2 = re.match(r"^play\s+(.+)\s+on\s+(youtube music|ytmusic)$", cl)
    if ym1:
        phrase = re.sub(r"^open\s+(youtube music|ytmusic)\s+", "", command, flags=re.IGNORECASE).strip()
        play_ytmusic_query(phrase); return
    if ym2:
        phrase = re.sub(r"^play\s+", "", command, flags=re.IGNORECASE)
        phrase = re.sub(r"\s+on\s+(youtube music|ytmusic)$", "", phrase, flags=re.IGNORECASE).strip()
        play_ytmusic_query(phrase); return

    # Media transport controls
    if cl in ["pause", "play", "resume", "play pause", "toggle play"]:
        media_control("playpause"); speak("Play/pause."); return
    if ("next" in cl and "song" in cl) or "next track" in cl:
        media_control("next"); speak("Next track."); return
    if "previous" in cl or "prev" in cl:
        media_control("prev"); speak("Previous track."); return

    # YouTube
    m1 = re.match(r"^(open|open on)\s*youtube\s+(.*)$", cl)
    m2 = re.match(r"^play\s+(.*)\s+on\s+youtube$", cl)
    m3 = re.match(r"^play\s+(.*)$", cl)
    if m1:
        prefix = m1.group(1); phrase = command[len(prefix):].strip()
        phrase = re.sub(r"^youtube\s+", "", phrase, flags=re.IGNORECASE)
        play_youtube_song_or_video(phrase); return
    if m2:
        phrase = re.sub(r"^play\s+", "", command, flags=re.IGNORECASE)
        phrase = re.sub(r"\s+on\s+youtube$", "", phrase, flags=re.IGNORECASE).strip()
        play_youtube_song_or_video(phrase); return
    if m3 and ("youtube" in cl or "song" in cl or "video" in cl):
        phrase = re.sub(r"^play\s+", "", command, flags=re.IGNORECASE).strip()
        play_youtube_song_or_video(phrase); return

    # Calendar & reminders
    if cl.startswith("create event") or cl.startswith("add event"):
        rest = re.sub(r"^(create|add)\s+event\s*", "", command, flags=re.IGNORECASE).strip()
        if not rest:
            speak("What is the event title?")
            title = listen_blocking(phrase_time_limit=6)
            if not title:
                speak("No title captured. Event canceled."); return
            speak("When is it?")
            when_phrase = listen_blocking(phrase_time_limit=8)
            dt = parse_datetime_from_phrase(when_phrase or "") or (datetime.now() + timedelta(hours=1))
            add_event_local(title.strip(), dt)
            speak(f"Event added: {title.strip()} at {dt.strftime('%b %d %I:%M %p')}.")
            return
        when = parse_datetime_from_phrase(rest)
        clean_title = re.sub(
            r'\bon\b.*$|\bat\b.*$|tomorrow|today|day after tomorrow|\d{1,2}:\d{2}|\d{1,2}\s*(a\.?m\.?|p\.?m\.?|am|pm)',
            '', rest, flags=re.IGNORECASE
        ).strip(",. ").strip()
        dt = when or (datetime.now() + timedelta(hours=1))
        add_event_local(clean_title or "Untitled event", dt)
        speak(f"Event added: {clean_title or 'Untitled'} at {dt.strftime('%b %d %I:%M %p')}.")
        return

    if cl.startswith("my schedule") or cl.startswith("list events") or "what's on my calendar" in cl:
        evs = list_events_local(limit=5)
        if not evs:
            speak("No upcoming events.")
        else:
            for e in evs:
                try:
                    when = datetime.fromisoformat(e["when"])
                    speak(f"{e['title']} at {when.strftime('%b %d %I:%M %p')}.")
                except Exception:
                    speak(e["title"])
        return

    if cl.startswith("set reminder") or cl.startswith("add reminder") or cl.startswith("remind me"):
        text = re.sub(r"^(set|add)\s+reminder\s+", "", command, flags=re.IGNORECASE).strip()
        if cl.startswith("remind me"):
            text = re.sub(r"^remind me\s+(to\s+)?", "", command, flags=re.IGNORECASE).strip()
        dt = parse_datetime_from_phrase(text) or (datetime.now() + timedelta(minutes=10))
        clean_text = re.sub(
            r'\bon\b.*$|\bat\b.*$|tomorrow|today|day after tomorrow|\d{1,2}:\d{2}|\d{1,2}\s*(a\.?m\.?|p\.?m\.?|am|pm)',
            '', text, flags=re.IGNORECASE
        ).strip(",. ").strip()
        add_reminder_local(clean_text or "Reminder", dt)
        speak(f"Reminder set for {dt.strftime('%b %d %I:%M %p')}.")
        set_last_intent("reminder", {"text": clean_text or "Reminder"})
        return

    # Notes & To‑dos
    if cl.startswith("add todo ") or cl == "add todo" or cl.startswith("add to do ") or cl == "add to do":
        item = re.sub(r"^add (to do|todo)\s*", "", command, flags=re.IGNORECASE).strip()
        if not item:
            speak("What should I add to your to‑do?")
            item = listen_blocking(phrase_time_limit=6)
        if item:
            add_todo(item); speak("Added to your to‑do list.")
        else:
            speak("No to‑do captured.")
        return

    if cl in ["list to do", "list to-dos", "list my todos"]:
        todos = list_todos()
        if not todos:
            speak("Your to‑do list is empty.")
        else:
            for t in todos:
                speak(t["text"])
        return

    if cl.startswith("list todos") or cl.startswith("list to dos") or "show todos" in cl:
        todos = list_todos()
        if not todos:
            speak("Your to‑do list is empty.")
        else:
            for t in todos:
                speak(t["text"])
        return

    if cl.startswith("clear todos") or cl.startswith("clear to dos"):
        clear_todos(); speak("Cleared your to‑do list."); return

    if cl.startswith("add note ") or cl == "add note" or "take a note" in cl:
        text = re.sub(r"^add note\s*", "", command, flags=re.IGNORECASE).strip()
        if not text:
            speak("What should I note?")
            text = listen_blocking(phrase_time_limit=8)
        if text and add_note_line(text):
            speak("Note added.")
            set_last_intent("note", {})
        else:
            speak("Couldn't add note.")
        return

    # Messaging quick-send with continuation if message isn't captured immediately
    if "send message to" in cl and "whatsapp" in cl:
        m = re.search(r"send message to (.+?) on whatsapp", cl)
        if not m: m = re.search(r"send message to (.+?) via whatsapp", cl)
        if not m: m = re.search(r"send whatsapp message to (.+)", cl)
        if m:
            recipient = m.group(1).strip()
            speak("What is the message?")
            text = listen_blocking(phrase_time_limit=12)
            if text:
                send_whatsapp_quick(recipient, text)
            else:
                speak("Okay, say the message now.")
                set_last_intent("await_message", {"channel": "whatsapp", "recipient": recipient})
            return

    if "send message to" in cl and "telegram" in cl:
        m = re.search(r"send message to (.+?) on telegram", cl)
        if not m: m = re.search(r"send telegram message to (.+)", cl)
        if m:
            recipient = m.group(1).strip().lstrip("@")
            speak("What is the message?")
            text = listen_blocking(phrase_time_limit=12)
            if text:
                send_telegram_quick(recipient, text)
            else:
                speak("Okay, say the message now.")
                set_last_intent("await_message", {"channel": "telegram", "recipient": recipient})
            return

    if "send message to" in cl and "slack" in cl:
        m = re.search(r"send message to (.+?) on slack", cl)
        if not m: m = re.search(r"send slack message to (.+)", cl)
        if m:
            recipient_hint = m.group(1).strip()
            speak("What is the message?")
            text = listen_blocking(phrase_time_limit=12)
            if text:
                send_slack_quick(recipient_hint, text)
            else:
                speak("Okay, say the message now.")
                set_last_intent("await_message", {"channel": "slack", "recipient": recipient_hint})
            return

    # Open application
    if re.search(r"\bopen\b", cl):
        if cl.startswith("open youtube") or cl.startswith("open spotify "):
            pass
        else:
            app_raw = command
            for k in ["open", "please", "the", "app", "application"]:
                app_raw = re.sub(rf"\b{k}\b", "", app_raw, flags=re.IGNORECASE).strip()
            if app_raw:
                ok = open_application(app_raw)
                speak(f"Opening {app_raw}.") if ok else speak(f"Failed to open {app_raw}.")
                return

    # Google search
    if cl.startswith("search ") or cl.startswith("google "):
        q = re.sub(r"^(search|google)\s+", "", command, flags=re.IGNORECASE).strip()
        if q:
            speak(f"Searching Google for {q}."); google_search(q); return
    if cl.startswith("search for "):
        q = command[11:].strip()
        if q:
            speak(f"Searching Google for {q}."); google_search(q); return

    # Open website
    if cl.startswith("open website ") or cl.startswith("open site "):
        site = re.sub(r"^open (website|site)\s+", "", command, flags=re.IGNORECASE).strip()
        if site:
            if not re.match(r'^https?://', site):
                site = f"https://{site}"
            speak(f"Opening {site}."); open_website(site); return

    # Email (aliases supported)
    if cl.startswith("send email") or cl.startswith("send an email") or cl.startswith("create email") or cl.startswith("email "):
        alias = ""
        m = re.search(r"\bemail(?: to)?\s+([a-zA-Z0-9._\- ]+)$", cl)
        if m:
            alias = m.group(1).strip()
        to_addr = ""
        if alias:
            to_addr = USER_EMAIL_ALIASES.get(alias) or USER_EMAIL_ALIASES.get(alias.replace(" ", ""))
        if not to_addr:
            speak("Please type the recipient email in the terminal and press Enter.")
            try:
                to_addr = input("Recipient email: ").strip()
            except EOFError:
                to_addr = ""
        if not to_addr:
            speak("No recipient provided. Email canceled."); return

        speak("Say the subject.")
        subject = listen_blocking(phrase_time_limit=6)
        if not subject:
            speak("No subject captured. Email canceled."); return

        speak("Say the message.")
        body = listen_blocking(phrase_time_limit=12)
        if not body:
            speak("No message captured. Email canceled."); return

        ok = send_email(to_addr, subject, body)
        speak("Email sent." if ok else "Failed to send email.")
        return

    # Utilities
    if "time" in cl:
        speak(time.strftime("It's %I:%M %p")); return
    if "date" in cl:
        speak(time.strftime("Today is %A, %B %d, %Y")); return
    if "help" in cl or "what can you do" in cl:
        speak("Say: open apps; search Google; open websites; play on YouTube or Spotify; send emails; control volume; take a screenshot; lock screen; manage to‑dos and notes; set reminders, create events, list schedule; quick-send WhatsApp, Telegram, Slack; media play pause next previous; dev tasks like create Flask, start React app, git add commit push, run tests, start dev server, open project folder; or say exit to stop.")
        return

    # Default: web search
    speak(f"Searching Google for {command}.")
    google_search(command)

# ------------ Main loop ------------
def main():
    if sr is None:
        print("SpeechRecognition not available. Install dependencies to run voice mode.")
        return
    load_user_aliases()
    speak("Assistant ready. Say a command anytime. Say exit to stop.")
    while True:
        utterance = listen_blocking(timeout=None, phrase_time_limit=8)
        if not utterance:
            continue
        execute_task(utterance)

if __name__ == "__main__":
    main()
