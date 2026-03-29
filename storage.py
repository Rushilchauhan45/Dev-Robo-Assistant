from __future__ import annotations

import json
import os
import uuid
from datetime import date
from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Optional


DEFAULT_SETTINGS = {
	"user_name": "JARVIS",
	"robot_active": False,
	"ring_colors": {
		"outer": "#00F5FF",
		"second": "#0088FF",
		"third": "#BF00FF",
		"fourth": "#E0FFFF",
		"inner": "#FF2200",
	},
}

DEFAULT_TASKS = {
	"daily": [],
	"monthly": [],
}


def default_task() -> Dict[str, Any]:
	return {
		"id": str(uuid.uuid4()),
		"title": "Untitled task",
		"deadline": "23:59",
		"priority": "medium",
		"date": date.today().isoformat(),
		"done": False,
		"reminded_at": [],
	}


class JsonStore:
	"""Thread-safe JSON store under %LOCALAPPDATA%/DevRobot."""

	def __init__(self, filename: str, default_payload: Dict[str, Any]) -> None:
		base = Path(os.getenv("LOCALAPPDATA", Path.home())) / "DevRobot"
		self.path = base / filename
		self.default = default_payload
		self._lock = Lock()
		self._ensure()

	def _ensure(self) -> None:
		self.path.parent.mkdir(parents=True, exist_ok=True)
		if not self.path.exists():
			self.write(self.default)

	def read(self) -> Dict[str, Any]:
		with self._lock:
			with self.path.open("r", encoding="utf-8") as f:
				return json.load(f)

	def write(self, payload: Dict[str, Any]) -> None:
		with self._lock:
			self.path.parent.mkdir(parents=True, exist_ok=True)
			with self.path.open("w", encoding="utf-8") as f:
				json.dump(payload, f, indent=2)


class SettingsStorage(JsonStore):
	def __init__(self) -> None:
		super().__init__("settings.json", DEFAULT_SETTINGS)

	def get_name(self) -> str:
		return self.read().get("user_name", "JARVIS")[:6]

	def set_name(self, name: str) -> None:
		data = self.read()
		data["user_name"] = (name or "JARVIS")[:6]
		self.write(data)

	def set_ring_colors(self, colors: Dict[str, str]) -> None:
		data = self.read()
		data.setdefault("ring_colors", {}).update(colors)
		self.write(data)


class TaskStorage(JsonStore):
	def __init__(self) -> None:
		super().__init__("tasks.json", DEFAULT_TASKS)

	def add_task(self, task: Dict[str, Any], bucket: str = "daily") -> Dict[str, Any]:
		data = self.read()
		data.setdefault(bucket, []).append(task)
		self.write(data)
		return task

	def delete_task(self, task_id: str, bucket: str = "daily") -> bool:
		data = self.read()
		tasks: List[Dict[str, Any]] = data.get(bucket, [])
		new_tasks = [t for t in tasks if t.get("id") != task_id]
		deleted = len(new_tasks) != len(tasks)
		data[bucket] = new_tasks
		self.write(data)
		return deleted

	def mark_done(self, task_id: str, bucket: str = "daily", done: bool = True) -> bool:
		data = self.read()
		for task in data.get(bucket, []):
			if task.get("id") == task_id:
				task["done"] = bool(done)
				self.write(data)
				return True
		return False

	def update_task(self, task_id: str, bucket: str = "daily", **fields: Any) -> Optional[Dict[str, Any]]:
		data = self.read()
		for task in data.get(bucket, []):
			if task.get("id") == task_id:
				task.update(fields)
				self.write(data)
				return task
		return None
