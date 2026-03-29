from __future__ import annotations

import math
from typing import Optional

from OpenGL.GL import (
    glBegin,
    glBlendFunc,
    glClear,
    glClearColor,
    glColor3f,
    glEnable,
    glEnd,
    glLoadIdentity,
    glMatrixMode,
    glPopMatrix,
    glPushMatrix,
    glRotatef,
    glScalef,
    glTranslatef,
    glVertex3f,
    GL_BLEND,
    GL_COLOR_BUFFER_BIT,
    GL_DEPTH_BUFFER_BIT,
    GL_DEPTH_TEST,
    GL_MODELVIEW,
    GL_PROJECTION,
    GL_QUADS,
    GL_SRC_ALPHA,
    GL_ONE_MINUS_SRC_ALPHA,
)
from OpenGL.GLU import gluCylinder, gluLookAt, gluNewQuadric, gluPerspective, gluSphere
from PyQt6.QtCore import Qt, QTimer, QPoint
from PyQt6.QtGui import QSurfaceFormat, QAction
from PyQt6.QtWidgets import QApplication, QMenu
from PyQt6.QtOpenGLWidgets import QOpenGLWidget

from storage import TaskStorage
from todo_manager import ToDoManagerWindow, TodoManager


class RobotWidget(QOpenGLWidget):
    """Floating 3D robot with idle/active animations and a context menu."""

    def __init__(self, manager: Optional[TodoManager] = None, voice_engine=None, parent=None) -> None:
        fmt = QSurfaceFormat()
        fmt.setAlphaBufferSize(8)
        fmt.setDepthBufferSize(24)
        QSurfaceFormat.setDefaultFormat(fmt)

        super().__init__(parent)
        self.setFixedSize(150, 200)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )

        self.manager = manager or TodoManager(TaskStorage())
        self.voice_engine = voice_engine
        self.todo_window: Optional[ToDoManagerWindow] = None
        settings = self.manager.storage.read().get("settings", {})
        self.robot_active = bool(settings.get("robot_active", False))
        self._alert_timer: Optional[QTimer] = None
        self.angle = 0.0
        self.bob_phase = 0.0

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(16)  # ~60 FPS for smoothness

        self._last_mouse_pos: Optional[QPoint] = None

    # --- Qt events -----------------------------------------------------
    def showEvent(self, event) -> None:  # type: ignore[override]
        super().showEvent(event)
        self._position_bottom_right()

    def _position_bottom_right(self) -> None:
        screen = self.screen() or QApplication.primaryScreen()
        if not screen:
            return
        rect = screen.availableGeometry()
        x = rect.right() - self.width() - 12
        # Lift slightly above taskbar to avoid covering system icons
        y = rect.bottom() - self.height() - 72
        self.move(x, y)

    def mousePressEvent(self, event) -> None:  # type: ignore[override]
        if event.button() == Qt.MouseButton.RightButton:
            self._show_context_menu(event.globalPosition().toPoint())
        else:
            super().mousePressEvent(event)

    def contextMenuEvent(self, event) -> None:  # type: ignore[override]
        self._show_context_menu(event.globalPos())

    def _show_context_menu(self, pos) -> None:
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu { background-color: #0d1117; color: #e6edf3; border: 1px solid #30363d; }"
            "QMenu::item { padding: 8px 16px; }"
            "QMenu::item:selected { background-color: #238636; color: white; }"
        )
        toggle_action = QAction("Toggle Robot", self)
        toggle_action.setCheckable(True)
        toggle_action.setChecked(self.robot_active)
        toggle_action.toggled.connect(self._set_robot_state)

        todo_action = QAction("Open To-Do Manager", self)
        todo_action.triggered.connect(self._open_todo)

        exit_action = QAction("Exit", self)
        exit_action.triggered.connect(QApplication.instance().quit)

        menu.addAction(toggle_action)
        menu.addAction(todo_action)
        menu.addSeparator()
        menu.addAction(exit_action)
        menu.exec(pos)

    # --- State ---------------------------------------------------------
    def _set_robot_state(self, active: bool) -> None:
        self.robot_active = bool(active)
        try:
            self.manager.set_robot_active(self.robot_active)
        except Exception:
            pass
        if self.robot_active and self.voice_engine:
            try:
                self.voice_engine.speak_greeting_for_now()
            except Exception:
                pass

    def trigger_alert(self, duration_ms: int = 15000) -> None:
        """Temporarily boost to active mode for visual alert."""
        self.robot_active = True
        if self._alert_timer:
            self._alert_timer.stop()
        self._alert_timer = QTimer(self)
        self._alert_timer.setSingleShot(True)
        self._alert_timer.timeout.connect(self._restore_from_alert)
        self._alert_timer.start(duration_ms)

    def _restore_from_alert(self) -> None:
        settings = self.manager.storage.read().get("settings", {})
        self.robot_active = bool(settings.get("robot_active", False))

    def _open_todo(self) -> None:
        if self.todo_window is None:
            self.todo_window = ToDoManagerWindow(self.manager, voice_engine=self.voice_engine)
        self.todo_window.show()
        self.todo_window.raise_()
        self.todo_window.activateWindow()

    # --- Animation -----------------------------------------------------
    def _tick(self) -> None:
        speed = 1.5 if self.robot_active else 0.6
        bob_speed = 2.0 if self.robot_active else 0.7
        self.angle = (self.angle + speed) % 360
        self.bob_phase += 0.05 * bob_speed
        self.update()

    # --- OpenGL lifecycle ---------------------------------------------
    def initializeGL(self) -> None:  # type: ignore[override]
        glClearColor(0.0, 0.0, 0.0, 0.0)
        glEnable(GL_DEPTH_TEST)
        glEnable(GL_BLEND)
        glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)

    def resizeGL(self, w: int, h: int) -> None:  # type: ignore[override]
        glMatrixMode(GL_PROJECTION)
        glLoadIdentity()
        aspect = w / h if h else 1.0
        gluPerspective(45.0, aspect, 0.1, 100.0)
        glMatrixMode(GL_MODELVIEW)

    def paintGL(self) -> None:  # type: ignore[override]
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)
        glLoadIdentity()

        # Camera
        gluLookAt(0, 2, 6, 0, 1, 0, 0, 1, 0)

        # Animation offsets
        bob = (math.sin(self.bob_phase) * (0.3 if self.robot_active else 0.15))
        glTranslatef(0.0, bob, 0.0)

        # Draw body and parts
        self._draw_body()
        self._draw_head()
        self._draw_antenna()
        self._draw_chest_core()
        self._draw_limb(y_offset=0.5, x_offset=1.0, rotate_z=90)   # right arm
        self._draw_limb(y_offset=0.5, x_offset=-1.0, rotate_z=90)  # left arm
        self._draw_limb(y_offset=-1.1, x_offset=0.5, rotate_z=0)   # right leg
        self._draw_limb(y_offset=-1.1, x_offset=-0.5, rotate_z=0)  # left leg

    # --- Shapes -------------------------------------------------------
    def _draw_body(self) -> None:
        glPushMatrix()
        glScalef(1.4, 1.6, 0.8)
        self._draw_box(0.15, 0.35, 0.55)
        glPopMatrix()

    def _draw_head(self) -> None:
        glPushMatrix()
        glTranslatef(0.0, 1.6, 0.0)
        glRotatef(math.sin(self.bob_phase * 0.8) * (20 if self.robot_active else 10), 0, 1, 0)
        quad = gluNewQuadric()
        glColor3f(0.82, 0.85, 0.9)
        gluSphere(quad, 0.6, 24, 24)
        # Eyes
        glow_intensity = 0.25 if self.robot_active else 0.12
        glColor3f(1.0, 0.12, glow_intensity)
        self._draw_eye(quad, x=0.25, y=0.1, z=0.5)
        self._draw_eye(quad, x=-0.25, y=0.1, z=0.5)
        glPopMatrix()

    def _draw_eye(self, quad, x: float, y: float, z: float) -> None:
        glPushMatrix()
        glTranslatef(x, y, z)
        glow = 0.14 if self.robot_active else 0.1
        gluSphere(quad, glow, 12, 12)
        glPopMatrix()

    def _draw_limb(self, y_offset: float, x_offset: float, rotate_z: float) -> None:
        glPushMatrix()
        glTranslatef(x_offset, y_offset, 0.0)
        glRotatef(rotate_z, 0, 0, 1)
        quad = gluNewQuadric()
        glColor3f(0.55, 0.72, 0.92)
        gluCylinder(quad, 0.18, 0.18, 1.2, 16, 1)
        glPopMatrix()

    def _draw_antenna(self) -> None:
        glPushMatrix()
        glTranslatef(0.0, 2.3, 0.0)
        quad = gluNewQuadric()
        glColor3f(0.7, 0.8, 0.95)
        gluCylinder(quad, 0.06, 0.04, 0.6, 12, 1)
        glTranslatef(0.0, 0.6, 0.0)
        glColor3f(1.0, 0.2, 0.2)
        gluSphere(quad, 0.12 if self.robot_active else 0.1, 10, 10)
        glPopMatrix()

    def _draw_chest_core(self) -> None:
        glPushMatrix()
        glTranslatef(0.0, 0.2, 0.9)
        quad = gluNewQuadric()
        glColor3f(0.1, 0.8, 0.9 if self.robot_active else 0.5)
        gluSphere(quad, 0.28, 16, 16)
        glPopMatrix()

    def _draw_box(self, r: float, g: float, b: float) -> None:
        glColor3f(r, g, b)
        glBegin(GL_QUADS)
        # Front
        glVertex3f(-1, -1, 1)
        glVertex3f(1, -1, 1)
        glVertex3f(1, 1, 1)
        glVertex3f(-1, 1, 1)
        # Back
        glVertex3f(-1, -1, -1)
        glVertex3f(-1, 1, -1)
        glVertex3f(1, 1, -1)
        glVertex3f(1, -1, -1)
        # Left
        glVertex3f(-1, -1, -1)
        glVertex3f(-1, -1, 1)
        glVertex3f(-1, 1, 1)
        glVertex3f(-1, 1, -1)
        # Right
        glVertex3f(1, -1, -1)
        glVertex3f(1, 1, -1)
        glVertex3f(1, 1, 1)
        glVertex3f(1, -1, 1)
        # Top
        glVertex3f(-1, 1, -1)
        glVertex3f(-1, 1, 1)
        glVertex3f(1, 1, 1)
        glVertex3f(1, 1, -1)
        # Bottom
        glVertex3f(-1, -1, -1)
        glVertex3f(1, -1, -1)
        glVertex3f(1, -1, 1)
        glVertex3f(-1, -1, 1)
        glEnd()


def launch_robot_widget(manager: Optional[TodoManager] = None) -> RobotWidget:
    widget = RobotWidget(manager)
    widget.show()
    return widget
