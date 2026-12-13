# =====================================================================
# pet/speech_bubble.py  -  the comic-style bubble the pet talks through
# =====================================================================
# Its own small see-through window, so it can float above the pet.
# It is a rounded box with a little tail pointing down at the pet. The
# outline color hints at importance: the accent color for normal talk,
# the warning or danger color for alerts.
#
# It disappears by itself after a few seconds, unless shown with
# seconds = 0 (then it stays until clicked). Clicking it rings `clicked`.
# =====================================================================

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

PADDING = 12           # space around the text
TAIL = 10              # height of the little pointer
MAX_WIDTH = 280        # text wraps after this many pixels
# How text is drawn: wrapped at word edges, starting at the top-left.
WRAP = Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop


class SpeechBubble(QWidget):
    # The comic-style bubble above the pet.

    clicked = Signal()
    hidden = Signal()

    def __init__(self, colors):
        # Sets up the bubble window and its hide timer.

        # Step 1: the starting state.
        super().__init__()
        self.colors = colors
        self.text = ""
        self.outline = colors["accent"]
        self.tail_x = 40                   # where the tail points (from the left)

        # Step 2: no frame, always on top, and it never takes the keyboard
        #         away from what you're typing in.
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                            | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFont(QFont("Segoe UI", 10))
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        # Step 3: a one-shot timer that hides the bubble.
        self.hide_timer = QTimer(self)
        self.hide_timer.setSingleShot(True)
        self.hide_timer.timeout.connect(self.hide)

    def show_text(self, text, seconds, outline=None):
        # Shows a message. seconds = 0 keeps it up until it is clicked.

        # Step 1: remember the text and the outline color.
        self.text = text
        if outline:
            self.outline = outline
        else:
            self.outline = self.colors["accent"]

        # Step 2: measure the wrapped text, and size the bubble to fit it.
        box = QFontMetrics(self.font()).boundingRect(QRect(0, 0, MAX_WIDTH, 2000), WRAP, text)
        width = max(80, box.width() + 2 * PADDING + 4)
        height = box.height() + 2 * PADDING + TAIL + 4
        self.setFixedSize(width, height)

        # Step 3: start the hide timer (unless it should stay up).
        self.hide_timer.stop()
        if seconds > 0:
            self.hide_timer.start(int(seconds * 1000))

        # Step 4: show it on top, and redraw it.
        self.show()
        self.raise_()
        self.update()

    def place_above(self, pet_rect, screen_area):
        # Moves the bubble to sit just above the pet, staying on the screen.

        # Step 1: centred, just above the pet.
        x = pet_rect.center().x() - self.width() // 2
        y = pet_rect.top() - self.height() + 10

        # Step 2: keep it on the screen.
        x = max(screen_area.left() + 4, min(x, screen_area.right() - self.width() - 4))
        y = max(screen_area.top() + 4, y)

        # Step 3: point the tail at the pet's middle, and move there.
        self.tail_x = pet_rect.center().x() - x
        self.move(x, y)

    def paintEvent(self, event):
        # Qt calls this whenever the bubble needs drawing.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Step 1: the box part (everything but the tail at the bottom).
        box = QRectF(1, 1, self.width() - 2, self.height() - TAIL - 2)

        # Step 2: the shape: a rounded box joined to a small triangle (the tail).
        shape = QPainterPath()
        shape.addRoundedRect(box, 12, 12)
        tail_x = max(20, min(self.tail_x, self.width() - 20))
        tail = QPainterPath()
        tail.addPolygon(QPolygonF([QPointF(tail_x - 8, box.bottom() - 1),    # left corner
                                   QPointF(tail_x, self.height() - 1),       # the point
                                   QPointF(tail_x + 8, box.bottom() - 1)]))  # right corner
        shape = shape.united(tail)

        # Step 3: draw the shape: colored outline, card-colored inside.
        painter.setPen(QPen(QColor(self.outline), 2))
        painter.setBrush(QColor(self.colors["card"]))
        painter.drawPath(shape)

        # Step 4: draw the text inside the box.
        painter.setPen(QColor(self.colors["text"]))
        painter.drawText(box.adjusted(PADDING, PADDING, -PADDING, -PADDING), WRAP, self.text)
        painter.end()

    def mousePressEvent(self, event):
        # Qt calls this when the bubble is clicked: tell the pet.
        self.clicked.emit()

    def hideEvent(self, event):
        # Qt calls this when the bubble disappears: stop the timer, tell the pet.
        self.hide_timer.stop()
        self.hidden.emit()
