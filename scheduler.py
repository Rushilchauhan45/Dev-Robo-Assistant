from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from apscheduler.schedulers.background import BackgroundScheduler

from storage import SettingsStorage, TaskStorage


class Scheduler:
    """Small wrapper around APScheduler for future reminders."""

    def __init__(self) -> None:
        self._scheduler = BackgroundScheduler()

    def start(self) -> None:
        if not self._scheduler.running:
            self._scheduler.start()

    def stop(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown()


class DeadlineScheduler:
    """Checks deadlines and triggers voice reminders at 30/20/10 minutes and at deadline."""

    def __init__(
        self,
        voice_engine: Any,
        settings: SettingsStorage,
        tasks: TaskStorage,
        on_reminder: Optional[Callable[[Dict[str, Any], int], None]] = None,
        notifier: Optional[Callable[[str, str], None]] = None,
    ) -> None:
        self._scheduler = BackgroundScheduler()
        self._voice_engine = voice_engine
        self._on_reminder = on_reminder
        self._notifier = notifier
        self._tasks = tasks
        self._settings = settings
        self._job_id = "deadline-check"

    def start(self) -> None:
        if self._scheduler.running:
            return
        self._scheduler.add_job(
            self._run_check,
            "interval",
            seconds=60,
            id=self._job_id,
            replace_existing=True,
        )
        self._scheduler.start()

    def stop(self) -> None:
        if self._scheduler.running:
            self._scheduler.shutdown()

    def _run_check(self) -> None:
        try:
            data = self._tasks.read()
            daily_tasks = data.get("daily", [])
            monthly_tasks = data.get("monthly", [])
            mutated = False
            mutated |= self.check_daily(daily_tasks)
            mutated |= self.check_monthly(monthly_tasks)
            if mutated:
                data["daily"] = daily_tasks
                data["monthly"] = monthly_tasks
                self._tasks.write(data)
        except Exception:
            return

    # ---------------- Daily reminders ----------------
    def check_daily(self, tasks: List[Dict[str, Any]]) -> bool:
        """Return True if tasks were mutated (reminded_at updates) for daily tasks."""
        now = datetime.now()
        name = self._settings.get_name()
        mutated = False
        thresholds_minutes = [30, 20, 10, 6, 2]

        for task in tasks:
            if task.get("done"):
                continue
            date_str = task.get("date")
            time_str = task.get("deadline") or "23:59"
            if not date_str:
                continue
            try:
                deadline_dt = datetime.fromisoformat(f"{date_str} {time_str}")
            except Exception:
                continue

            delta_minutes = int((deadline_dt - now).total_seconds() // 60)
            reminded_at = task.setdefault("reminded_at", [])

            if delta_minutes <= 0:
                token = "deadline"
                if token not in reminded_at:
                    reminded_at.append(token)
                    mutated = True
                    self._dispatch(task, name, 0, unit="minutes", repeat=1)
                continue

            for threshold in thresholds_minutes:
                if delta_minutes == threshold:
                    token = f"m:{threshold}"
                    mutated |= self._dispatch(task, name, threshold, unit="minutes", repeat=1, token=token)
                    break
        return mutated

    # ---------------- Monthly reminders ----------------
    def check_monthly(self, tasks: List[Dict[str, Any]]) -> bool:
        """Monthly reminders at 2w,1w,5d,3d,1d before date."""
        now = datetime.now()
        name = self._settings.get_name()
        mutated = False

        thresholds: List[Tuple[int, str, int]] = [
            (14, "weeks", 2),
            (7, "weeks", 1),
            (5, "days", 5),
            (3, "days", 3),
            (1, "days", 1),
        ]

        for task in tasks:
            if task.get("done"):
                continue
            date_str = task.get("date")
            time_str = task.get("deadline") or "23:59"
            if not date_str:
                continue
            try:
                deadline_dt = datetime.fromisoformat(f"{date_str} {time_str}")
            except Exception:
                continue

            delta_days = int((deadline_dt - now).total_seconds() // 86400)
            if delta_days < 0:
                continue
            reminded_at = task.setdefault("reminded_at", [])

            for day_threshold, unit, announce_val in thresholds:
                if delta_days == day_threshold:
                    token = f"d:{day_threshold}:{unit}"
                    mutated |= self._dispatch(task, name, announce_val, unit=unit, repeat=1, token=token)
                    break
        return mutated

    def _dispatch(
        self,
        task: Dict[str, Any],
        name: str,
        remaining: int,
        unit: str = "minutes",
        repeat: int = 1,
        token: Optional[str] = None,
    ) -> bool:
        reminded_at = task.setdefault("reminded_at", [])
        token_val = token if token is not None else f"{unit}:{remaining}"
        if token_val in reminded_at:
            return False
        reminded_at.append(token_val)
        title = task.get("title", "")
        for _ in range(max(1, repeat)):
            try:
                self._voice_engine.speak_reminder(name, title, remaining, unit=unit)
            except Exception:
                pass
        if self._notifier:
            try:
                label = "Deadline Alert" if remaining > 0 else "Deadline Passed"
                timing = f"due {unit} {remaining}" if remaining > 0 else "is due now"
                self._notifier(label, f"{title} {timing}")
            except Exception:
                pass
        if self._on_reminder:
            try:
                self._on_reminder(task, remaining)
            except Exception:
                pass
        return True
