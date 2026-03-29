from __future__ import annotations

import os
import sys
import winreg
from pathlib import Path

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QStyle, QSystemTrayIcon

from ironman_app import IronManWidget
from scheduler import DeadlineScheduler
from storage import SettingsStorage, TaskStorage
from todo_manager import ToDoManagerWindow, TodoManager
from voice_engine import VoiceEngine

try:
    from win10toast import ToastNotifier
except ImportError:  # pragma: no cover - best effort import
    ToastNotifier = None


def ensure_startup_registry() -> None:
    """Add app to Windows startup (HKCU Run)."""
    try:
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
            exe = sys.executable
            script = Path(__file__).resolve()
            cmd = f'"{exe}" "{script}"'
            winreg.SetValueEx(key, "DevRobotAssistant", 0, winreg.REG_SZ, cmd)
    except OSError:
        # Ignore if registry is not accessible
        pass


def create_tray(app: QApplication, iron: IronManWidget) -> QSystemTrayIcon:
    icon = QIcon.fromTheme("computer")
    if icon.isNull():
        icon = app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
    tray = QSystemTrayIcon(icon, parent=app)
    tray.setToolTip("Iron Head")

    menu = QMenu()
    toggle_action = menu.addAction("Toggle Rings")
    toggle_action.triggered.connect(iron.toggle_rings)

    todo_action = menu.addAction("To-Do Manager")
    todo_action.triggered.connect(iron._open_todo)  # type: ignore[attr-defined]

    exit_action = menu.addAction("Exit")
    exit_action.triggered.connect(app.quit)

    tray.setContextMenu(menu)
    tray.show()
    return tray


def main() -> None:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    settings = SettingsStorage()
    storage = TaskStorage()
    todo_manager = TodoManager(storage)
    voice = VoiceEngine()

    toast_notifier = ToastNotifier() if ToastNotifier else None

    def send_toast(title: str, msg: str) -> None:
        if toast_notifier:
            try:
                toast_notifier.show_toast(title, msg, duration=5, threaded=True)
            except Exception:
                pass

    # Neon HUD widget
    iron = IronManWidget(manager=todo_manager, settings=settings)
    iron.show()

    # Deadline scheduler: check daily tasks and flash rings
    scheduler = DeadlineScheduler(
        voice_engine=voice,
        settings=settings,
        tasks=storage,
        notifier=send_toast,
        on_reminder=lambda task, minutes: iron.alert_pulse(),
    )
    scheduler.start()

    # Friendly startup toast and voice prompt
    if toast_notifier:
        send_toast("Dev Robot", "Hello, Boss. Set your today's to-do list.")
    try:
        voice.speak_greeting_for_now()
    except Exception:
        pass

    tray = create_tray(app, iron)

    def on_quit() -> None:
        scheduler.stop()
        try:
            pass
        except Exception:
            pass

    app.aboutToQuit.connect(on_quit)

    ensure_startup_registry()

    exit_code = app.exec()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
