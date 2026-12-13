# =====================================================================
# pet/characters/drawing.py  -  helpers for characters drawn with code
# =====================================================================
# Shared building blocks for the crow (crow.py). Delta's own triangle
# (triangle.py) draws itself and only borrows draw_marks() from here.
#
# HOW A DRAWN CHARACTER WORKS
# A character is a subclass of DrawnModel. It writes only two things:
#
#     _pose(state, t, colors)   how it is posed right now: a Pose object
#                               with numbers such as head_angle and hop
#     _draw(painter, pose, t, colors)
#                               draws its body parts, back to front, in UNIT
#                               coordinates: (0, 0) is the top-left of its
#                               square and (1, 1) the bottom-right
#
# DrawnModel.paint() does the rest: it centres the square in the pet
# window, lifts it by pose.hop, scales the painter so 1.0 = the whole
# square, draws the alert glow behind it, calls _draw(), and finally draws
# the "!", "!!", "?" or thinking dots above it.
#
# THE STATES
# Every character has the same ten states (STATES in
# pet/characters/__init__.py): idle, listening, thinking, talking, happy,
# confused, attention, alert, alarm, dragged. Each one gets its own look
# and movement in the character's _pose().
#
# THEME COLORS
# The crow keeps its own feather colors in every theme. Only its scarf uses
# the theme's accent color, and alerts use the theme's warning / danger
# colors, so it still fits the chosen theme.
# =====================================================================

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPen, QRadialGradient

OUTLINE = "#0d0e17"         # the dark edge drawn around shapes


class Pose:
    # How a character is posed at one moment. Every value starts neutral;
    # the character's _pose() changes only the ones it needs.

    def __init__(self):
        # The neutral starting pose.
        self.head_angle = 0.0       # degrees; positive tilts the head clockwise
        self.hop = 0.0              # how far the whole character is lifted (units)
        self.breath = 1.0           # body size multiplier (slow breathing)
        self.eye = "open"           # open | wide | blink | happy | squeezed | up | half
        self.mouth = 0.0            # 0 = closed .. 1 = wide open
        self.glow = None            # QColor of the alert glow, or None
        self.ruffled = False        # feathers stand on end (alarm)
        self.dangle = False         # legs hang loose (being dragged)
        self.wing_angle = 0.0       # degrees the wing is lifted
        self.crest = 0.0            # 0 = flat .. 1 = raised head feathers


# ---------------------------------------------------------------------
# Small helpers (all work in unit coordinates)
# ---------------------------------------------------------------------

def outline_pen(width=0.012, color=OUTLINE):
    # Gives back a pen with rounded ends. Widths are in units
    # (0.01 = 1% of the character's size).
    pen = QPen(QColor(color), width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def edge_pen(pose, width=0.012):
    # Gives back the outline pen: normally dark, but a little thicker and
    # in the alert color while an alert is showing.
    if pose.glow is None:
        return outline_pen(width)
    return outline_pen(width + 0.004, pose.glow.name())


def rotate_about(painter, point, degrees):
    # Turns everything drawn after this around `point` by some degrees.
    # (Move the point to the corner, turn, then move it back.)
    painter.translate(point[0], point[1])
    painter.rotate(degrees)
    painter.translate(-point[0], -point[1])


# ---------------------------------------------------------------------
# The shared painting routine
# ---------------------------------------------------------------------

class DrawnModel:
    # The parent class for characters drawn by code (see the top of this file).

    name = "Drawn character"
    key = "drawn"
    size = (128, 128)
    # Where the "!", "?" and thinking dots go, as a fraction of the square.
    mark_anchor = (0.60, 0.0)
    glow_center = (0.5, 0.56)

    def paint(self, painter, rect, state, elapsed_ms, colors):
        # Draws the character for `state` inside `rect` (about 30 times a second).

        # Step 1: ask the character how it is posed right now.
        t = elapsed_ms / 1000.0
        pose = self._pose(state, t, colors)

        # Step 2: the biggest square that fits in `rect`, lifted by the hop.
        size = min(rect.width(), rect.height())
        left = rect.x() + (rect.width() - size) / 2
        top = rect.y() + (rect.height() - size) / 2 - pose.hop * size

        # Step 3: move and scale the painter so 1.0 = the whole square,
        #         then draw the glow and the body. save()/restore() undo
        #         the moving and scaling afterwards.
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.translate(left, top)
        painter.scale(size, size)
        self._draw_glow(painter, pose)
        self._draw(painter, pose, t, colors)
        painter.restore()

        # Step 4: the "!", "?" or thinking dots, in normal pixels so text stays sharp.
        draw_marks(painter, left + size * self.mark_anchor[0], top + size * self.mark_anchor[1],
                   size, state, t, colors)

    def _pose(self, state, t, colors):
        # Each character replaces this: gives back a Pose for this state at
        # time t (seconds since the state began).
        return Pose()

    def _draw(self, painter, pose, t, colors):
        # Each character replaces this: draws its body parts in unit coordinates.
        raise NotImplementedError

    def _draw_glow(self, painter, pose):
        # Draws a soft halo behind the character while an alert shows.

        # Step 1: no alert, no glow.
        if pose.glow is None:
            return

        # Step 2: a round fade from the glow color (see-through-ish) in the
        #         middle to fully see-through at the edge.
        center = QPointF(self.glow_center[0], self.glow_center[1])
        halo = QRadialGradient(center, 0.55)
        inner = QColor(pose.glow)
        outer = QColor(pose.glow)
        inner.setAlpha(120)
        outer.setAlpha(0)
        halo.setColorAt(0.0, inner)
        halo.setColorAt(1.0, outer)

        # Step 3: draw it as an oval behind the body.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(halo))
        painter.drawEllipse(center, 0.55, 0.5)


def draw_marks(painter, x, y, size, state, t, colors):
    # Draws '!', '!!', '?' or three thinking dots, with their top-left at
    # (x, y) in pixels.

    # Step 1: which mark goes with this state (None if no mark).
    marks = {"attention": "!", "alert": "!", "alarm": "!!", "confused": "?"}
    mark = marks.get(state)

    if mark:
        # Step 2: a bold font, sized to the character.
        font = QFont(painter.font())
        font.setBold(True)
        font.setPixelSize(max(8, int(size * 0.24)))
        painter.setFont(font)

        # Step 3: its color: warning for alerts, danger for alarms,
        #         muted for confused, and the accent color otherwise.
        if state == "alert":
            color = colors["warning"]
        elif state == "alarm":
            color = colors["danger"]
        elif state == "confused":
            color = colors["muted"]
        else:
            color = colors["accent"]
        painter.setPen(QPen(QColor(color)))

        # Step 4: draw it, bouncing a little.
        hop = abs(math.sin(t * 5.0)) * size * 0.04
        painter.drawText(QRectF(x, y - hop, size * 0.38, size * 0.30),
                         Qt.AlignmentFlag.AlignCenter.value, mark)

    elif state == "thinking":
        # Step 5: thinking: three dots that rise away from the head and
        #         take turns growing.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colors["muted"]))
        for index in range(3):
            pulse = 0.5 + 0.5 * math.sin(t * 5.0 - index * 1.1)
            radius = size * (0.016 + 0.014 * pulse)
            painter.drawEllipse(QPointF(x - size * 0.04 + size * index * 0.1,
                                        y + size * (0.16 - index * 0.05)), radius, radius)
