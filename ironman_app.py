from __future__ import annotations

import math
import time
from pathlib import Path
from typing import Dict, Optional

from OpenGL.GL import (
    glBegin,
    glBlendFunc,
    glClear,
    glClearColor,
    glColor4f,
    glDisable,
    glEnable,
    glEnd,
    glLineWidth,
    glLoadIdentity,
    glMatrixMode,
    glOrtho,
    glPopMatrix,
    glPushMatrix,
    glRotatef,
    glVertex2f,
    glVertex3f,
    glViewport,
    GL_BLEND,
    GL_COLOR_BUFFER_BIT,
    GL_DEPTH_TEST,
    GL_LINE_LOOP,
    GL_LINES,
    GL_LINE_STRIP,
    GL_MODELVIEW,
    GL_ONE_MINUS_SRC_ALPHA,
    GL_PROJECTION,
    GL_SRC_ALPHA,
)
from PyQt6.QtCore import QPointF, Qt, QTimer, QThread
from PyQt6.QtGui import QAction, QColor, QFont, QPainter, QPixmap, QSurfaceFormat, QPainterPath
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtWidgets import QApplication, QInputDialog, QMenu

from storage import SettingsStorage, TaskStorage
from todo_manager import TodoManager, ToDoManagerWindow


def _hex_to_rgb(color_hex: str) -> tuple[float, float, float]:
    color_hex = color_hex.lstrip("#")
    r = int(color_hex[0:2], 16) / 255.0
    g = int(color_hex[2:4], 16) / 255.0
    b = int(color_hex[4:6], 16) / 255.0
    return (r, g, b)


class IronManWidget(QOpenGLWidget):
    """Neon circular HUD with layered animated rings (no external model)."""

    def __init__(
        self,
        manager=None,
        settings: Optional[SettingsStorage] = None,
        parent=None,
    ) -> None:
        fmt = QSurfaceFormat()
        fmt.setAlphaBufferSize(8)
        fmt.setSamples(4)
        QSurfaceFormat.setDefaultFormat(fmt)

        super().__init__(parent)
        self.setFixedSize(320, 320)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        # No always-on-top: let normal windows cover it so it stays only on desktop.
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Window
        )

        self.settings = settings or SettingsStorage()
        self.user_name = self.settings.get_name() or "JARVIS"
        self.ring_colors = self._load_ring_colors()

        self.manager = manager or TodoManager(TaskStorage())
        self.todo_window: Optional[ToDoManagerWindow] = None

        # Animation state
        self.ring_angles = [0.0, 0.0, 0.0, 0.0, 0.0]
        self.ring_speeds = [0.25, -0.45, 0.7, -1.1, 0.35]  # deg per frame at 60fps
        self.rings_enabled = bool(self.settings.read().get("robot_active", True))
        initial_alpha = 1.0 if self.rings_enabled else 0.0
        self.ring_alphas = [initial_alpha for _ in range(5)]
        self.fade_duration = 0.8
        self.stagger_delay = 0.15
        self.stagger_elapsed = (len(self.ring_alphas) * self.stagger_delay) if self.rings_enabled else 0.0
        self.inner_pulse_phase = 0.0
        self._alert_timer: Optional[QTimer] = None

        # Optional center core image supplied by user (place as assets/core_image.png)
        self.core_image_path = Path("assets/core_image.png")
        self.core_image = QPixmap(str(self.core_image_path)) if self.core_image_path.exists() else None

        self._last_time = time.monotonic()
        self.animation_timer = QTimer(self)
        self.animation_timer.timeout.connect(self._tick)
        self.animation_timer.start(16)

    # positioning
    def showEvent(self, event):  # type: ignore[override]
        super().showEvent(event)
        self._position_bottom_right()

    def _position_bottom_right(self) -> None:
        screen = self.screen() or QApplication.primaryScreen()
        if not screen:
            return
        rect = screen.availableGeometry()
        x = rect.right() - self.width() - 12
        y = rect.bottom() - self.height() - 12
        self.move(x, y)

    # context menu
    def contextMenuEvent(self, event):  # type: ignore[override]
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background-color: #0d1117; color: #e6edf3; border: 1px solid #30363d; }"
            "QMenu::item { padding: 8px 16px; }"
            "QMenu::item:selected { background-color: #00f5ff; color: #0a0a0a; }"
        )

        name_action = QAction("Set Name", self)
        name_action.triggered.connect(self._prompt_name)

        toggle_action = QAction("Toggle Rings ON/OFF", self)
        toggle_action.triggered.connect(self.toggle_rings)

        todo_action = QAction("Open To-Do List", self)
        todo_action.triggered.connect(self._open_todo)

        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(QApplication.instance().quit)

        menu.addAction(name_action)
        menu.addAction(toggle_action)
        menu.addAction(todo_action)
        menu.addSeparator()
        menu.addAction(exit_action)
        menu.exec(event.globalPos())

    def _open_todo(self) -> None:
        if self.todo_window is None:
            self.todo_window = ToDoManagerWindow(self.manager)
        self.todo_window.show()
        self.todo_window.raise_()
        self.todo_window.activateWindow()

    def _prompt_name(self) -> None:
        text, ok = QInputDialog.getText(self, "Set Name", "Enter name (max 6 characters):")
        if not ok:
            return
        cleaned = (text or "JARVIS").strip().upper()[:6]
        if not cleaned:
            cleaned = "JARVIS"
        self.user_name = cleaned
        data = self.settings.read()
        data["user_name"] = cleaned
        self.settings.write(data)
        self.update()

    # toggles
    def toggle_on(self):
        self.rings_enabled = True
        self.stagger_elapsed = 0.0
        self._persist_active(True)

    def toggle_off(self):
        self.rings_enabled = False
        self._persist_active(False)

    def toggle_rings(self):
        if any(alpha > 0.5 for alpha in self.ring_alphas):
            self.toggle_off()
        else:
            self.toggle_on()

    def alert_pulse(self, duration_ms: int = 15000) -> None:
        """Turn rings on briefly for reminders. Safe across threads."""
        if QThread.currentThread() is not self.thread():
            QTimer.singleShot(0, lambda: self.alert_pulse(duration_ms))
            return
        self.toggle_on()
        if self._alert_timer is None:
            self._alert_timer = QTimer(self)
            self._alert_timer.setSingleShot(True)
            self._alert_timer.timeout.connect(self.toggle_off)
        self._alert_timer.start(duration_ms)

    def _persist_active(self, active: bool) -> None:
        try:
            data = self.settings.read()
            data["robot_active"] = bool(active)
            self.settings.write(data)
        except Exception:
            pass

    def _load_ring_colors(self) -> Dict[str, tuple[float, float, float]]:
        data = self.settings.read().get("ring_colors", {})
        fallback = {
            "outer": "#00F5FF",
            "second": "#0088FF",
            "third": "#BF00FF",
            "fourth": "#E0FFFF",
            "inner": "#FF2200",
        }
        merged = {**fallback, **data}
        return {k: _hex_to_rgb(v) for k, v in merged.items()}

    # animation tick
    def _tick(self) -> None:
        now = time.monotonic()
        dt = max(0.0, now - self._last_time)
        self._last_time = now

        # rotations (convert deg/frame @60fps to deg/sec)
        for i, speed in enumerate(self.ring_speeds):
            self.ring_angles[i] = (self.ring_angles[i] + speed * dt * 60.0) % 360.0

        # fade / stagger
        fade_step = (dt / self.fade_duration) if self.fade_duration else 1.0
        if self.rings_enabled:
            self.stagger_elapsed += dt
        else:
            self.stagger_elapsed = 0.0

        for idx in range(len(self.ring_alphas)):
            target = 1.0 if (self.rings_enabled and self.stagger_elapsed >= idx * self.stagger_delay) else 0.0
            if self.ring_alphas[idx] < target:
                self.ring_alphas[idx] = min(target, self.ring_alphas[idx] + fade_step)
            else:
                self.ring_alphas[idx] = max(target, self.ring_alphas[idx] - fade_step)

        # inner pulse
        self.inner_pulse_phase = (self.inner_pulse_phase + dt) % 1.5
        self.update()

    # gl lifecycle
    def initializeGL(self) -> None:  # type: ignore[override]
        glClearColor(0.0, 0.0, 0.0, 0.0)
        glDisable(GL_DEPTH_TEST)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    def resizeGL(self, w: int, h: int) -> None:  # type: ignore[override]
        glViewport(0, 0, w, h)
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        glOrtho(-w / 2, w / 2, -h / 2, h / 2, -10, 10)
        glMatrixMode(GL_MODELVIEW)

    def paintGL(self) -> None:  # type: ignore[override]
        glClear(GL_COLOR_BUFFER_BIT)
        glLoadIdentity()

        self._draw_rings()
        self._draw_center_overlay()

    # drawing helpers -------------------------------------------------
    def _draw_rings(self) -> None:
        radii = [150.0, 132.0, 114.0, 96.0, 78.0]

        self._draw_outer_ring(radii[0], self.ring_alphas[0])
        self._draw_second_ring(radii[1], self.ring_alphas[1])
        self._draw_third_ring(radii[2], self.ring_alphas[2])
        self._draw_fourth_ring(radii[3], self.ring_alphas[3])
        self._draw_inner_ring(radii[4], self.ring_alphas[4])

    def _draw_outer_ring(self, radius: float, alpha: float) -> None:
        if alpha <= 0.01:
            return
        glPushMatrix()
        glRotatef(self.ring_angles[0], 0, 0, 1)
        passes = zip((12, 8, 4, 1), (0.10, 0.20, 0.50, 1.0))
        color = self.ring_colors["outer"]
        for width, mul in passes:
            self._draw_dashed_ring(radius, dash_len=10, gap_len=6, width=width, color=color, alpha=alpha * mul, skip_every=7)
        self._draw_notches(radius + 6, color, alpha)
        glPopMatrix()

    def _draw_second_ring(self, radius: float, alpha: float) -> None:
        if alpha <= 0.01:
            return
        glPushMatrix()
        glRotatef(self.ring_angles[1], 0, 0, 1)
        color = self.ring_colors["second"]
        for width, mul in zip((8, 4, 1), (0.2, 0.5, 1.0)):
            self._draw_dashed_ring(radius, dash_len=15, gap_len=8, width=width, color=color, alpha=alpha * mul)
        self._draw_triangle_markers(radius, color, alpha)
        glPopMatrix()

    def _draw_third_ring(self, radius: float, alpha: float) -> None:
        if alpha <= 0.01:
            return
        glPushMatrix()
        glRotatef(self.ring_angles[2], 0, 0, 1)
        color = self.ring_colors["third"]
        segs = 12
        gap_rad = math.radians(3)
        span = (2 * math.pi / segs) - gap_rad
        for width, mul in zip((6, 3, 1), (0.2, 0.5, 1.0)):
            for idx in range(segs):
                start = idx * (span + gap_rad)
                end = start + span
                self._draw_arc(radius, start, end, width=width, color=color, alpha=alpha * mul)
        glPopMatrix()

    def _draw_fourth_ring(self, radius: float, alpha: float) -> None:
        if alpha <= 0.01:
            return
        glPushMatrix()
        glRotatef(self.ring_angles[3], 0, 0, 1)
        color = self.ring_colors["fourth"]
        for width, mul in zip((4, 2, 1), (0.3, 0.6, 1.0)):
            self._draw_circle(radius, width=width, color=color, alpha=alpha * mul)
        self._draw_ticks(radius, color, alpha)
        glPopMatrix()

    def _draw_inner_ring(self, radius: float, alpha: float) -> None:
        if alpha <= 0.01:
            return
        glPushMatrix()
        glRotatef(self.ring_angles[4], 0, 0, 1)
        color = self.ring_colors["inner"]
        pulse = 0.5 + 0.5 * math.sin((self.inner_pulse_phase / 1.5) * 2 * math.pi)
        for width, mul in zip((4, 2, 1), (0.3, 0.6, 1.0)):
            self._draw_circle(radius, width=width, color=color, alpha=alpha * mul * pulse)
        glPopMatrix()

    # primitives ------------------------------------------------------
    def _draw_circle(self, radius: float, width: float, color: tuple[float, float, float], alpha: float) -> None:
        glLineWidth(width)
        glColor4f(color[0], color[1], color[2], alpha)
        glBegin(GL_LINE_LOOP)
        steps = 200
        for i in range(steps):
            theta = 2 * math.pi * i / steps
            glVertex3f(math.cos(theta) * radius, math.sin(theta) * radius, 0.0)
        glEnd()

    def _draw_arc(self, radius: float, start_rad: float, end_rad: float, width: float, color: tuple[float, float, float], alpha: float) -> None:
        glLineWidth(width)
        glColor4f(color[0], color[1], color[2], alpha)
        steps = max(8, int((end_rad - start_rad) / math.radians(2)))
        glBegin(GL_LINES if steps <= 1 else GL_LINE_STRIP)
        for i in range(steps + 1):
            theta = start_rad + (end_rad - start_rad) * (i / steps)
            glVertex3f(math.cos(theta) * radius, math.sin(theta) * radius, 0.0)
        glEnd()

    def _draw_dashed_ring(self, radius: float, dash_len: float, gap_len: float, width: float, color: tuple[float, float, float], alpha: float, skip_every: Optional[int] = None) -> None:
        circumference = 2 * math.pi * radius
        pattern = dash_len + gap_len
        count = max(12, int(circumference / pattern))
        glLineWidth(width)
        glColor4f(color[0], color[1], color[2], alpha)
        for i in range(count):
            if skip_every and (i % skip_every == 0):
                continue
            start = i * pattern / circumference * 2 * math.pi
            end = start + (dash_len / circumference) * 2 * math.pi
            self._draw_arc(radius, start, end, width=width, color=color, alpha=alpha)

    def _draw_notches(self, radius: float, color: tuple[float, float, float], alpha: float) -> None:
        glColor4f(color[0], color[1], color[2], alpha)
        glLineWidth(3)
        notch_len = 16
        notch_width = 8
        for angle_deg in (0, 90, 180, 270):
            theta = math.radians(angle_deg)
            nx, ny = math.cos(theta), math.sin(theta)
            tx, ty = -ny, nx
            inner = radius - notch_width
            outer = radius + notch_len
            glBegin(GL_LINE_LOOP)
            glVertex3f((inner * nx) + (tx * notch_width / 2), (inner * ny) + (ty * notch_width / 2), 0)
            glVertex3f((inner * nx) - (tx * notch_width / 2), (inner * ny) - (ty * notch_width / 2), 0)
            glVertex3f((outer * nx) - (tx * notch_width / 2), (outer * ny) - (ty * notch_width / 2), 0)
            glVertex3f((outer * nx) + (tx * notch_width / 2), (outer * ny) + (ty * notch_width / 2), 0)
            glEnd()

    def _draw_triangle_markers(self, radius: float, color: tuple[float, float, float], alpha: float) -> None:
        marker_size = 12
        glColor4f(color[0], color[1], color[2], alpha)
        for angle_deg in (0, 90, 180, 270):
            theta = math.radians(angle_deg)
            nx, ny = math.cos(theta), math.sin(theta)
            tx, ty = -ny, nx
            p1 = (radius * nx, radius * ny)
            p2 = ((radius - marker_size) * nx + tx * marker_size * 0.6, (radius - marker_size) * ny + ty * marker_size * 0.6)
            p3 = ((radius - marker_size) * nx - tx * marker_size * 0.6, (radius - marker_size) * ny - ty * marker_size * 0.6)
            glBegin(GL_LINE_LOOP)
            glVertex2f(*p1)
            glVertex2f(*p2)
            glVertex2f(*p3)
            glEnd()

    def _draw_ticks(self, radius: float, color: tuple[float, float, float], alpha: float) -> None:
        glLineWidth(2)
        glColor4f(color[0], color[1], color[2], alpha)
        glBegin(GL_LINES)
        for deg in range(0, 360, 30):
            theta = math.radians(deg)
            nx, ny = math.cos(theta), math.sin(theta)
            glVertex3f(nx * (radius - 6), ny * (radius - 6), 0)
            glVertex3f(nx * (radius + 6), ny * (radius + 6), 0)
        glEnd()

    # center overlay --------------------------------------------------
    def _draw_center_overlay(self) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        center = QPointF(self.width() / 2, self.height() / 2)
        radius = 64
        panel_color = QColor(0, 20, 40, int(0.88 * 255))
        painter.setBrush(panel_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(center, radius, radius)

        if self.core_image and not self.core_image.isNull():
            painter.save()
            painter.setClipPath(self._circle_clip(center, radius - 3))
            scaled = self.core_image.scaled(int(radius * 2), int(radius * 2), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap(int(center.x() - scaled.width() / 2), int(center.y() - scaled.height() / 2), scaled)
            painter.restore()

        # Show name only when rings are OFF
        if not self.rings_enabled and all(alpha < 0.05 for alpha in self.ring_alphas):
            name = (self.user_name or "JARVIS")[:6]
            font = QFont("Consolas", 22, QFont.Weight.Bold)
            painter.setFont(font)

            metrics = painter.fontMetrics()
            text_width = metrics.horizontalAdvance(name)
            text_height = metrics.height()
            x = center.x() - text_width / 2
            y = center.y() + radius + text_height

            glow_color = QColor(0, 245, 255, int(0.35 * 255))
            painter.setPen(glow_color)
            for dx, dy in ((1, 0), (-1, 0), (0, 1)):
                painter.drawText(QPointF(x + dx, y + dy), name)

            painter.setPen(QColor(0, 245, 255))
            painter.drawText(QPointF(x, y), name)
        painter.end()

    def _circle_clip(self, center: QPointF, radius: float):
        path = QPainterPath()
        path.addEllipse(center, radius, radius)
        return path


def launch_app() -> None:
    import sys

    app = QApplication(sys.argv)
    widget = IronManWidget()
    widget.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    launch_app()
