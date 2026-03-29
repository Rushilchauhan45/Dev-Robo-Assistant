# Dev Robo Assistant 🚀

A futuristic PyQt6 + PyOpenGL desktop HUD with neon circular rings, voice reminders (edge-tts + pygame), and a to-do scheduler (APScheduler) for daily and monthly tasks.

## ✨ Features
- 🟣 Neon HUD rings with glow, staggered fade, toggle, and alert pulses
- 🖼️ Center core supports custom image (`assets/core_image.png`) and name display when rings are off
- ✅ To-Do manager for daily/monthly tasks with reminders
- 🔊 Voice reminders (edge-tts) and time-of-day greetings
- 🖱️ Right-click context menu: set name, toggle rings, open to-do, exit
- 📅 Scheduler (BackgroundScheduler) for multi-threshold alerts (daily + monthly)
- 💾 Persistent settings/tasks under `%LOCALAPPDATA%/DevRobot/`

## 🗂️ Project Structure
```
Dev Robo Assistant/
├─ assets/               # Core image (optional), other visuals
├─ data/                 # Sample tasks.json (runtime uses %LOCALAPPDATA%/DevRobot/)
├─ ironman_app.py        # Neon HUD widget (PyQt6 + PyOpenGL)
├─ main.py               # App entrypoint, tray menu, scheduler wiring
├─ robot_widget.py       # (Legacy) 3D robot widget
├─ scheduler.py          # DeadlineScheduler with daily/monthly thresholds
├─ storage.py            # JSON storage helpers for settings/tasks
├─ todo_manager.py       # To-Do manager UI
├─ voice_engine.py       # edge-tts + pygame playback
├─ requirements.txt      # Dependencies
└─ install.bat           # Helper (optional)
```

## 🖥️ Requirements
- Python 3.11+ (tested with 3.12)
- Windows recommended (tray + shell:startup instructions below)
- OpenGL-capable GPU/driver
- Audio output device (for voice)
- Internet access for edge-tts synthesis

## 📦 Install
```powershell
python -m venv .venv
.\.venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
# Optional toast notifications
pip install win10toast
```

## ▶️ Run (Windows)
```powershell
.\.venv\Scripts\activate
python main.py
```

## 🚀 Auto-start on Windows (shell:startup)
Simplest approach:
1) Open Run (Win+R) → type `shell:startup` → press Enter.
2) Copy `main.py` (or a shortcut to it) into that Startup folder.
3) Ensure your venv path in the shortcut/command uses `.venv\\Scripts\\python.exe` to launch `main.py`.

Example shortcut target:
```
C:\path\to\Dev Robo Assistant\.venv\Scripts\python.exe  C:\path\to\Dev Robo Assistant\main.py
```

## ⚙️ Configuration & Data
- Settings: `%LOCALAPPDATA%/DevRobot/settings.json`
- Tasks: `%LOCALAPPDATA%/DevRobot/tasks.json`
- Optional core image: place `assets/core_image.png` (PNG recommended); it will render inside the center circle.
- Name: stored in settings; set via right-click → "Set Name" (6 chars max).

### Reminder Schedules
- **Daily** (by time of day): 30, 20, 10, 6, 2 minutes before deadline, plus due-now.
- **Monthly**: 2 weeks, 1 week, 5 days, 3 days, 1 day before the date.

## 🖱️ HUD Controls
- Right-click widget: Set Name / Toggle Rings / Open To-Do List / Exit
- Rings toggle: fades in/out; name shows only when rings are off
- Widget stays behind normal windows (not always-on-top) and sits bottom-right of the desktop by default

## 🔊 Voice Notes
- Uses `edge-tts` to synthesize, `pygame.mixer` to play.
- If audio is silent, check console for `[voice]` logs (mixer init or playback issues) and verify an output device is available.

## 🧪 Quick Dev Tips
- Run with `python main.py` after activating venv.
- Update dependencies in `requirements.txt` if adding packages.
- Logs/diagnostics print to the console.

## 🤝 Contributing
- Issues/PRs welcome. If this helps you, ⭐ the project!

## 🛠️ Troubleshooting
- **No voice**: ensure speakers are available, edge-tts has internet, and no other app locks audio; see console `[voice]` logs.
- **OpenGL errors**: update GPU drivers; ensure `PyOpenGL` and `PyOpenGL_accelerate` are installed.
- **Tray icon missing**: Windows fallback icon is used; if still blank, verify explorer/tray isn’t hidden.

Happy hacking! 🎧💡
"# Dev-Robo-Assistant" 
