from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Dict, List, Literal, Optional

from PyQt6.QtCore import Qt, QTime, QDate
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QSpacerItem,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from storage import TaskStorage

Bucket = Literal["daily", "monthly"]
Priority = Literal["high", "medium", "low"]


def _default_task() -> Dict[str, Any]:
    return {
        "id": str(uuid.uuid4()),
        "title": "Untitled task",
        "deadline": "23:59",
        "priority": "medium",
        "date": date.today().isoformat(),
        "done": False,
        "reminded_at": [],
    }


class TodoManager:
    """Manage tasks for the assistant, backed by TaskStorage."""

    def __init__(self, storage: Optional[TaskStorage] = None) -> None:
        self.storage = storage or TaskStorage()

    def list_tasks(self, bucket: Bucket = "daily") -> List[Dict[str, Any]]:
        data = self.storage.read()
        return list(data.get(bucket, []))

    def add_task(
        self,
        title: str,
        bucket: Bucket = "daily",
        deadline: str = "23:59",
        priority: Priority = "medium",
        date_str: Optional[str] = None,
    ) -> Dict[str, Any]:
        if bucket not in ("daily", "monthly"):
            raise ValueError("bucket must be 'daily' or 'monthly'")
        task = _default_task()
        task.update(
            {
                "title": title,
                "deadline": deadline,
                "priority": priority,
                "date": date_str or date.today().isoformat(),
            }
        )
        return self.storage.add_task(task, bucket=bucket)

    def delete_task(self, task_id: str, bucket: Bucket = "daily") -> bool:
        return self.storage.delete_task(task_id, bucket=bucket)

    def toggle_done(self, task_id: str, bucket: Bucket = "daily", done: Optional[bool] = None) -> None:
        # Fetch current state to determine toggling when not provided
        if done is None:
            for task in self.list_tasks(bucket):
                if task.get("id") == task_id:
                    done = not task.get("done", False)
                    break
        if done is None:
            raise KeyError(f"Task {task_id} not found in {bucket}")
        updated = self.storage.mark_done(task_id, bucket=bucket, done=bool(done))
        if not updated:
            raise KeyError(f"Task {task_id} not found in {bucket}")

    def update_task(self, task_id: str, bucket: Bucket = "daily", **fields: Any) -> Optional[Dict[str, Any]]:
        return self.storage.update_task(task_id, bucket=bucket, **fields)

    def set_robot_active(self, active: bool) -> None:
        data = self.storage.read()
        data.setdefault("settings", {})["robot_active"] = bool(active)
        self.storage.write(data)


class TaskCard(QWidget):
    """Visual card for a task with checkbox, badge, and delete button."""

    BADGE_COLORS = {
        "high": "#e74c3c",  # red
        "medium": "#e67e22",  # orange
        "low": "#2ecc71",  # green
    }

    def __init__(
        self,
        task: Dict[str, Any],
        bucket: Bucket,
        manager: TodoManager,
        refresh_cb,
        voice_engine=None,
    ) -> None:
        super().__init__()
        self.task = task
        self.bucket = bucket
        self.manager = manager
        self.refresh_cb = refresh_cb
        self.voice_engine = voice_engine
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)

        checkbox = QCheckBox()
        checkbox.setChecked(bool(self.task.get("done")))
        checkbox.stateChanged.connect(self._on_toggle)

        title_lbl = QLabel(self.task.get("title", ""))
        title_font = title_lbl.font()
        title_font.setPointSize(11)
        title_font.setBold(True)
        title_font.setStrikeOut(bool(self.task.get("done")))
        title_lbl.setFont(title_font)
        title_lbl.setStyleSheet("color: #f0f0f0;")

        meta_lbl = QLabel(
            f"⏰ {self.task.get('deadline', '--:--')} • 📅 {self.task.get('date', '')}"
        )
        meta_lbl.setStyleSheet("color: #bbbbbb;")

        badge = QLabel(self.task.get("priority", "").capitalize())
        badge.setStyleSheet(
            f"background-color: {self.BADGE_COLORS.get(self.task.get('priority'), '#555')};"
            "color: white; padding: 4px 8px; border-radius: 10px;"
        )

        delete_btn = QPushButton("Delete")
        delete_btn.setFixedWidth(72)
        delete_btn.clicked.connect(self._on_delete)
        delete_btn.setStyleSheet(
            "QPushButton {background:#2b2b2b; color:#f0f0f0; border:1px solid #444; border-radius:6px;}"
            "QPushButton:hover {background:#3a3a3a;}"
        )

        text_layout = QVBoxLayout()
        text_layout.addWidget(title_lbl)
        text_layout.addWidget(meta_lbl)

        layout.addWidget(checkbox)
        layout.addLayout(text_layout)
        layout.addStretch(1)
        layout.addWidget(badge)
        layout.addWidget(delete_btn)

        self.setStyleSheet(
            "background-color: #1e1e1e; border: 1px solid #2c2c2c; border-radius: 10px;"
        )

    def _on_toggle(self, state: int) -> None:
        try:
            self.manager.toggle_done(
                self.task.get("id", ""),
                bucket=self.bucket,
                done=state == Qt.CheckState.Checked,
            )
        finally:
            self.refresh_cb()
            self._maybe_celebrate()

    def _on_delete(self) -> None:
        self.manager.delete_task(self.task.get("id", ""), bucket=self.bucket)
        self.refresh_cb()

    def _maybe_celebrate(self) -> None:
        if not self.voice_engine:
            return
        tasks = self.manager.list_tasks(self.bucket)
        if all(t.get("done") for t in tasks) and tasks:
            try:
                self.voice_engine.speak_all_done()
            except Exception:
                pass


class ToDoManagerWindow(QMainWindow):
    """PyQt6 window for managing daily/monthly tasks with a modern dark UI."""

    def __init__(self, manager: Optional[TodoManager] = None, voice_engine=None, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.manager = manager or TodoManager()
        self.voice_engine = voice_engine
        self.setWindowTitle("Dev Robot Assistant - Task Command Center")
        self.resize(600, 700)
        self._build_ui()
        self._center_on_screen()
        self.refresh_tasks()

    def _center_on_screen(self) -> None:
        screen = self.screen() or QApplication.primaryScreen()
        if screen:
            geo = self.frameGeometry()
            geo.moveCenter(screen.availableGeometry().center())
            self.move(geo.topLeft())

    def _build_ui(self) -> None:
        self.setStyleSheet(
            "QMainWindow {background-color: #0f0f0f;}"
            "QLabel {color: #f0f0f0;}"
            "QLineEdit, QComboBox, QDateEdit, QTimeEdit {"
            "  background: #161b22; color: #e6edf3; border: 1px solid #30363d; border-radius: 8px; padding: 8px;"
            "}"
            "QPushButton {background: linear-gradient(90deg,#2563eb,#1d4ed8); color: white; border: none; border-radius: 8px; padding: 10px 16px; font-weight: 600;}"
            "QPushButton:hover {background: linear-gradient(90deg,#1d4ed8,#1e3a8a);}"
            "QListWidget {background: #0f0f0f; border: none;}"
        )

        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(12, 12, 12, 12)
        root_layout.setSpacing(12)

        # Sidebar navigation
        self.nav_list = QListWidget()
        self.nav_list.addItem("Today")
        self.nav_list.addItem("Monthly Plan")
        self.nav_list.setFixedWidth(140)
        self.nav_list.setCurrentRow(0)
        self.nav_list.currentRowChanged.connect(self.refresh_tasks)
        self.nav_list.setStyleSheet(
            "QListWidget::item { padding: 12px; color: #e6edf3; }"
            "QListWidget::item:selected { background: #2d89ef; color: white; border-radius: 6px; }"
        )

        content = QVBoxLayout()
        content.setSpacing(16)

        header = QLabel("🗂️ Task Command Center")
        header_font = QFont()
        header_font.setPointSize(16)
        header_font.setBold(True)
        header.setFont(header_font)

        content.addWidget(header)
        content.addLayout(self._build_form())

        # Task list
        self.list_widget = QListWidget()
        self.list_widget.setSpacing(10)
        content.addWidget(self.list_widget)

        root_layout.addWidget(self.nav_list)
        root_layout.addLayout(content, 1)

    def _build_form(self) -> QFormLayout:
        form_layout = QFormLayout()
        form_layout.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)

        self.title_input = QLineEdit()
        self.title_input.setPlaceholderText("What needs to get done?")

        self.time_input = QTimeEdit()
        self.time_input.setDisplayFormat("HH:mm")
        self.time_input.setTime(QTime.currentTime())

        self.priority_input = QComboBox()
        self.priority_input.addItems(["High", "Medium", "Low"])
        self.priority_input.setCurrentIndex(1)

        self.date_input = QDateEdit()
        self.date_input.setCalendarPopup(True)
        self.date_input.setDate(QDate.currentDate())

        add_btn = QPushButton("Add Task")
        add_btn.clicked.connect(self._on_add_task)

        form_layout.addRow("Task Title", self.title_input)
        form_layout.addRow("Deadline", self.time_input)
        form_layout.addRow("Priority", self.priority_input)
        form_layout.addRow("Date", self.date_input)
        form_layout.addRow("", add_btn)

        return form_layout

    def current_bucket(self) -> Bucket:
        return "daily" if self.nav_list.currentRow() == 0 else "monthly"

    def refresh_tasks(self) -> None:
        bucket = self.current_bucket()
        tasks = self.manager.list_tasks(bucket)
        self.list_widget.clear()
        for task in tasks:
            item = QListWidgetItem()
            card = TaskCard(task, bucket=bucket, manager=self.manager, refresh_cb=self.refresh_tasks, voice_engine=self.voice_engine)
            item.setSizeHint(card.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, card)

    def _on_add_task(self) -> None:
        title = self.title_input.text().strip() or "Untitled task"
        deadline = self.time_input.time().toString("HH:mm")
        priority_display = self.priority_input.currentText().lower()
        priority: Priority = priority_display if priority_display in ("high", "medium", "low") else "medium"
        date_str = self.date_input.date().toString("yyyy-MM-dd")

        self.manager.add_task(
            title=title,
            bucket=self.current_bucket(),
            deadline=deadline,
            priority=priority,
            date_str=date_str,
        )

        self.title_input.clear()
        self.refresh_tasks()
