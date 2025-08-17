# Desktop Voice Assistant

A continuously listening, voice-first desktop assistant in Python. Speak naturally—no wake word required. It opens apps, searches the web, manages calendar events and reminders, handles notes and to‑dos, controls media, sends quick messages via popular apps, and assists with common development workflows.

## Features

- Always listening (no wake word), ambient noise adjustment, offline TTS responses
- App launcher: Chrome, VS Code, Teams, Figma, Spotify, Slack, WhatsApp, Telegram, Settings, Terminal, etc.
- Web and search: open websites, Google queries, YouTube search
- Media control: YouTube/YouTube Music/Spotify searches; play/pause/next/previous
- Calendar and reminders: natural phrases ("tomorrow 5 p.m.", "25 Aug", "today at 6:30 p.m.")
- Notes and to‑dos: add/list/clear, local storage
- Messaging quick‑send: WhatsApp, Telegram, Slack (opens app or web with prefilled text)
- Dev helpers: create Flask scaffold, start React app, git add/commit/push, run tests, start dev server, open project folders
- Project launcher: open multiple apps/paths/URLs at once via aliases.json

## Quick start

1) Install Python 3.8+ and dependencies:
pip install SpeechRecognition pyttsx3 pyaudio

2) Run:
python main.py


3) Speak a command (no wake word). Say "exit" or "goodbye" to stop.

## Common voice commands

### Apps
- "open chrome"
- "open visual studio code"
- "open microsoft teams"
- "open figma"
- "open spotify"
- "open whatsapp"
- "open telegram"
- "open slack"
- "open settings", "open terminal", "open file explorer"

### Web/search
- "open website leetcode.com"
- "search for dynamic programming interview questions"
- "google system design primer"

### Media
- "open youtube lofi beats"
- "open spotify arijit singh"
- "open youtube music chill mix"
- "play", "pause", "next track", "previous track"

### Calendar and reminders
- "create event project meeting tomorrow at 5 p.m."
- "remind me to call mentor at 6:00 p.m. today"
- "what's on my calendar" / "my schedule"

### Notes and to‑dos
- "add note idea for cnn project"
- "add todo revise dp problems"
- "add to do complete system design mock"
- "list notes"
- "list todos"
- "clear todos"

### Messaging (quick‑send)
- "send message to mummy on whatsapp"
- "send message to alice on telegram"
- "send message to design channel on slack"
- After the assistant asks "What is the message?", speak your content.
- If nothing was captured, your very next utterance will be treated as the message (continuation mode).

### Dev helpers
- "create a new flask project"
- "start a react app"
- "git add"
- "git commit with message initial setup"
- "git push"
- "run tests"
- "start dev server"
- "open project D:\Work\placement-prep"

### System controls
- "volume up", "volume down", "mute"
- "take a screenshot"
- "lock screen"

### Help and exit
- "help", "what can you do"
- "exit", "quit", "goodbye"

## Configuration

### aliases.json (optional)
Place next to main.py to customize app paths, email aliases (if you re‑enable email later), and project launchers.

Example:
{
"app_aliases": {
"chrome": {
"Windows": "C:\Program Files\Google\Chrome\Application\chrome.exe",
"Darwin": "/Applications/Google Chrome.app",
"Linux": "google-chrome"
}
},
"project_launchers": {
"placement prep": {
"apps": ["vscode", "chrome"],
"paths": ["C:\Users\%USERNAME%\Projects\placement-prep\placement.code-workspace"],
"urls": ["https://leetcode.com", "https://www.geeksforgeeks.org"]
}
}
}


**Tips**
- Add any app with a custom path under app_aliases to improve reliability.
- Use the project_launchers section to open multiple apps/URLs/folders with a single voice command: "open placement prep".

## Local storage

The assistant stores data in the same directory as main.py:
- `notes.md` — timestamped notes
- `todos.json` — to‑dos
- `events.json` — calendar events
- `reminders.json` — reminders
- `aliases.json` — optional configuration

No cloud data storage is used by default.

## Platform notes

### Windows
- If PyAudio fails:
pip install pipwin && pipwin install pyaudio

- Some system/media controls use simulated key presses. App paths often vary by install; prefer defining explicit paths in aliases.json.

### macOS
- If PyAudio fails:
brew install portaudio && pip install pyaudio
- App launching uses "open -a". Media control uses AppleScript best‑effort.

### Linux
- Volume via PulseAudio (pactl).
- Media via playerctl (if installed).
- Apps launched via desktop entries/commands.

## Voice tips

- Speak clearly, keep commands short (5–8 words).
- Wait for the assistant's response before the next command.
- If asked for additional info (e.g., message text), speak it immediately; if missed, say it in the next utterance.

## Troubleshooting

- **App won't open**: add its exact path in aliases.json under app_aliases.
- **Speech recognition not working**: check mic permissions and internet connectivity.
- **TTS not audible**: verify system audio output.
- **Times mis‑parsed**: prefer "6 p.m." over "6pm".
- **Messaging didn't send**: some actions open the target app/web with the message prefilled; confirm and send manually if needed.

## Security and privacy

- All data is stored locally.
- No analytics or third‑party data sharing.
- Only online dependency is speech recognition.

## Roadmap (optional ideas)

- Native Google/Outlook calendar sync
- Notion/Obsidian/Kanban integrations
- Richer media/app control backends per OS
- Offline speech recognition and multilingual support
- Plugin framework for custom intents

## License

Personal and educational use permitted. For commercial use, review dependencies' licenses and adapt accordingly.

## Acknowledgments

- Built with Python, SpeechRecognition, and pyttsx3.
- Thanks to the open‑source community for platform tips and utilities.
