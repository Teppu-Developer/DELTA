# =====================================================================
# pet/pet_window.py  -  the pet itself, sitting on your desktop
# =====================================================================
# A small window with no frame and a see-through background, so all you
# see is the character. This window:
#   * draws the character for the current state, ~30 times a second
#   * adds gentle movement on top: floating (bob), hopping, shaking
#   * can be dragged anywhere with the left mouse button
#   * rings `clicked` when you click it WITHOUT dragging
#   * opens a menu on right-click: Open Dashboard / Quit Delta
#
# It makes no decisions itself: pet_controller.py tells it which state
# to show. It never looks at or touches any other window on your screen.
#
# STATE HOLD: A new pose is only shown once the current one has been on
# screen for a moment (Settings -> Timers), so the pet doesn't flicker
# when several things happen at once. "alarm" is always shown at once.
# =====================================================================

import math
import time

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication, QPainter
from PySide6.QtWidgets import QApplication, QMenu, QWidget

MARGIN = 18          # empty space around the character, room for movement


class PetWindow(QWidget):
    # The pet's own window: draws the character and handles the mouse.

    clicked = Signal()                 # left click without dragging
    moved = Signal()                   # moved or resized (popups follow it)
    dashboard_requested = Signal()
    quit_requested = Signal()

    def __init__(self, settings, colors, character):
        # Sets up the window, puts it in place, and starts the redraw timer.

        # Step 1: remember helpers, and the starting state.
        super().__init__()
        self.settings = settings
        self.colors = colors
        self.character = character
        self.state = "idle"                  # the pose on screen
        self.wanted_state = "idle"           # the pose asked for
        self.state_started = time.monotonic()
        self.grow = 1.0                      # bigger during a critical alert
        self.home = None                     # where to go back to after an alarm
        self.press_point = None              # where the mouse button went down
        self.press_offset = None             # the mouse's distance from the window corner
        self.dragging = False

        # Step 2: no frame, no taskbar button, see-through background.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.set_window_flags()
        self.setCursor(Qt.CursorShape.OpenHandCursor)

        # Step 3: the right size, in the right place.
        self.resize_to_character()
        self.go_to_saved_position()

        # Step 4: redraw about 30 times a second (every 33 milliseconds).
        self.frame_timer = QTimer(self)
        self.frame_timer.timeout.connect(self.update)
        self.frame_timer.start(33)

        # Step 5: a one-shot timer to switch pose once the current one has
        #         been held long enough (see STATE HOLD above).
        self.state_timer = QTimer(self)
        self.state_timer.setSingleShot(True)
        self.state_timer.timeout.connect(self.show_wanted_state)

    # ---------------- size, position and settings ----------------

    def set_window_flags(self):
        # Sets the window's "flags": no frame, no taskbar button, and on
        # top of other windows if that setting is on.
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.settings.get("pet.always_on_top", True):
            flags = flags | Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)

    def resize_to_character(self):
        # Sizes the window to fit the character plus the margin, keeping
        # the same centre.

        # Step 1: remember the centre, and work out the scale.
        centre = self.geometry().center()
        scale = float(self.settings.get("pet.scale", 1.0)) * self.grow

        # Step 2: the new size.
        width, height = self.character.size
        self.setFixedSize(int(width * scale) + 2 * MARGIN, int(height * scale) + 2 * MARGIN)

        # Step 3: move it so the centre stays put, and tell the popups.
        if self.isVisible():
            self.move(centre.x() - self.width() // 2, centre.y() - self.height() // 2)
        self.moved.emit()

    def go_to_saved_position(self):
        # Moves the pet to where you left it, or to the bottom-right corner.

        # Step 1: a saved spot that's still on a screen (screens can change).
        saved = self.settings.get("pet.position")
        if saved and QGuiApplication.screenAt(QPoint(saved[0] + 40, saved[1] + 40)):
            self.move(saved[0], saved[1])
            return

        # Step 2: otherwise the bottom-right corner of the main screen.
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.move(area.right() - self.width() - 40, area.bottom() - self.height() - 40)

    def screen_area(self):
        # Gives back the usable part of the screen the pet is on.
        screen = QGuiApplication.screenAt(self.geometry().center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        return screen.availableGeometry()

    def apply_setting(self, key):
        # A pet setting changed on the dashboard: show the change now.
        if key == "pet.always_on_top":
            self.set_window_flags()
            self.show()                      # changing flags hides a window
        elif key == "pet.opacity":
            self.setWindowOpacity(float(self.settings.get("pet.opacity", 1.0)))
        elif key == "pet.scale":
            self.resize_to_character()

    def set_character(self, character):
        # Swaps to another character, and resizes to fit it.
        self.character = character
        self.resize_to_character()

    # ---------------- states ----------------

    def set_state(self, state):
        # Asks for a new pose. It shows once the current one has been held
        # long enough.
        self.wanted_state = state
        self.show_wanted_state()

    def show_wanted_state(self):
        # Shows the wanted pose now if it may, or sets a timer to try again.

        # Step 1: nothing to do if it's already showing.
        if self.wanted_state == self.state:
            return

        # Step 2: how long the current pose must be held, and how long it has been.
        hold_seconds = float(self.settings.get("timers.state_hold_tenths", 5)) / 10
        held_for = time.monotonic() - self.state_started

        # Step 3: switch now if it's been long enough (an alarm always switches now).
        if self.wanted_state == "alarm" or held_for >= hold_seconds:
            self.state = self.wanted_state
            self.state_started = time.monotonic()      # restart its animation
        # Step 4: otherwise try again when the time is up.
        elif not self.state_timer.isActive():
            wait_ms = int((hold_seconds - held_for) * 1000) + 1
            self.state_timer.start(wait_ms)

    def start_alarm(self):
        # Critical alert: jump to the middle of the screen and grow.

        # Step 1: already in alarm? Nothing to do.
        if self.home is not None:
            return

        # Step 2: remember where we were, and grow.
        self.home = self.pos()
        self.grow = 1.6
        self.resize_to_character()

        # Step 3: jump to the middle of the screen, on top of everything.
        middle = self.screen_area().center()
        self.move(middle.x() - self.width() // 2, middle.y() - self.height() // 2)
        self.raise_()
        self.moved.emit()

    def stop_alarm(self):
        # Goes back to normal size, and to where the pet was before the alarm.
        if self.home is None:
            return
        self.grow = 1.0
        self.resize_to_character()
        self.move(self.home)
        self.home = None
        self.moved.emit()

    # ---------------- drawing ----------------

    def paintEvent(self, event):
        # Qt calls this whenever the window needs drawing (about 30 times a second).

        # Step 1: which pose to draw, and how long it has been showing.
        if self.dragging:
            state = "dragged"
        else:
            state = self.state
        seconds = time.monotonic() - self.state_started

        # Step 2: the extra movement for this moment (float, hop or shake).
        dx, dy = self.movement(state, seconds)

        # Step 3: ask the character to draw itself in the shifted area.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = QRectF(MARGIN + dx, MARGIN + dy,
                      self.width() - 2 * MARGIN, self.height() - 2 * MARGIN)
        self.character.paint(painter, area, state, seconds * 1000, self.colors)
        painter.end()

    def movement(self, state, seconds):
        # Gives back how far (dx, dy) to shift the drawing this moment.
        # sin() and cos() go smoothly up and down, which makes smooth waves.
        if state == "alarm":                        # frantic shaking
            return math.sin(seconds * 47) * 5, math.cos(seconds * 61) * 3
        if state == "alert":                        # a side-to-side wiggle
            return math.sin(seconds * 28) * 2.5, 0
        if state == "attention":                    # little hops
            return 0, -abs(math.sin(seconds * 4)) * 8
        if state != "dragged" and self.settings.get("pet.bob", True):
            return 0, math.sin(seconds * 2) * 4     # gentle floating
        return 0, 0

    # ---------------- mouse: drag to move, click to talk ----------------

    def mousePressEvent(self, event):
        # Qt calls this when a mouse button goes down: remember where.
        if event.button() == Qt.MouseButton.LeftButton:
            self.press_point = event.globalPosition().toPoint()
            self.press_offset = self.press_point - self.pos()
            self.dragging = False

    def mouseMoveEvent(self, event):
        # Qt calls this when the mouse moves: drag the pet along.

        # Step 1: only while the left button is held down.
        if self.press_point is None:
            return

        # Step 2: it only counts as a drag once the mouse has really moved.
        point = event.globalPosition().toPoint()
        distance = (point - self.press_point).manhattanLength()
        if distance >= QApplication.startDragDistance() and not self.dragging:
            self.dragging = True
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

        # Step 3: move the window with the mouse, and tell the popups.
        if self.dragging:
            self.move(point - self.press_offset)
            self.moved.emit()

    def mouseReleaseEvent(self, event):
        # Qt calls this when a mouse button comes up: end a drag, or count a click.

        # Step 1: only the left button, after a press on the pet.
        if event.button() != Qt.MouseButton.LeftButton or self.press_point is None:
            return
        self.press_point = None

        if self.dragging:
            # Step 2a: end of a drag: save the new spot (but not the alarm spot).
            self.dragging = False
            self.setCursor(Qt.CursorShape.OpenHandCursor)
            if self.home is None:
                self.settings.set("pet.position", [self.x(), self.y()])
        else:
            # Step 2b: it didn't move, so it was a click.
            self.clicked.emit()

    def contextMenuEvent(self, event):
        # Qt calls this on a right-click: show the pet's menu.
        menu = QMenu(self)
        menu.addAction("Open Dashboard", self.dashboard_requested.emit)
        menu.addSeparator()
        menu.addAction("Quit Delta", self.quit_requested.emit)
        menu.exec(event.globalPos())
