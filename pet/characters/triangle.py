# =====================================================================
# pet/characters/triangle.py  -  Delta's own character
# =====================================================================
# The default character: a soft triangle, after the Greek letter delta.
# All of its colors come from the theme, so it changes with the theme.
#
# It has a face (eyes and mouth) that changes with each of the pet's
# states, and the same "!", "?" and thinking dots as the crow
# (draw_marks in drawing.py).
#
# Shapes are placed with "design coordinates" from 0 to 1 across the
# character's square (0.5, 0.5 is the middle); at() turns them into pixels.
# =====================================================================

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen

from pet.characters.drawing import draw_marks


class TriangleModel:
    # Delta's own character: a soft triangle drawn with QPainter.

    name = "Delta Default (Triangle)"
    key = "triangle"
    size = (128, 128)

    def paint(self, painter, rect, state, elapsed_ms, colors):
        # Draws the character for `state` inside `rect`. elapsed_ms is the
        # time since the state began (it drives blinking, the moving mouth
        # and so on); colors is the theme's color dictionary.

        # Step 1: the biggest square that fits in `rect`.
        t = elapsed_ms / 1000.0
        size = min(rect.width(), rect.height())
        left = rect.x() + (rect.width() - size) / 2
        top = rect.y() + (rect.height() - size) / 2

        def at(x, y):
            # Gives back the pixel point for 0..1 design coordinates.
            return QPointF(left + x * size, top + y * size)

        # Step 2: the body color depends on the state.
        if state == "alarm":
            body = QColor(colors["danger"])
        elif state == "alert":
            body = QColor(colors["warning"])
        else:
            body = QColor(colors["accent"])
        ink = QColor(colors["on_accent"])         # eyes, mouth and marks

        # Step 3: the body: a triangle with rounded corners, lighter at the top.
        path = self._rounded_triangle(at(0.50, 0.16), at(0.90, 0.92), at(0.10, 0.92),
                                      0.14 * size)
        gradient = QLinearGradient(at(0.5, 0.16), at(0.5, 0.92))
        gradient.setColorAt(0.0, body.lighter(125))
        gradient.setColorAt(1.0, body)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(body.darker(150), max(2.0, size * 0.025)))
        painter.setBrush(QBrush(gradient))
        painter.drawPath(path)

        # Step 4: the face.
        self._draw_eyes(painter, at, size, state, t, ink)
        self._draw_mouth(painter, at, size, state, t, ink)

        # Step 5: the marks above the head ("!", "?", thinking dots).
        draw_marks(painter, left + size * 0.62, top, size, state, t, colors)

    # ---- pieces ----

    def _rounded_triangle(self, a, b, c, radius):
        # Gives back the outline of a triangle with its three corners rounded off.
        path = QPainterPath()
        points = [a, b, c]

        def toward(start, end, distance):
            # Gives back the point `distance` pixels from start, toward end.
            dx = end.x() - start.x()
            dy = end.y() - start.y()
            length = math.hypot(dx, dy) or 1.0
            return QPointF(start.x() + dx / length * distance,
                           start.y() + dy / length * distance)

        # At each corner: a straight line up to just before the corner,
        # then a curve around it to just after it.
        for index in range(3):
            corner = points[index]
            before = points[index - 1]
            after = points[(index + 1) % 3]
            enter = toward(corner, before, radius)   # where the curve starts
            leave = toward(corner, after, radius)    # where it ends
            if index == 0:
                path.moveTo(enter)
            else:
                path.lineTo(enter)
            path.quadTo(corner, leave)
        path.closeSubpath()
        return path

    def _draw_eyes(self, painter, at, size, state, t, ink):
        # Draws the two eyes. Their shape depends on the state.

        # Step 1: where the eyes are, and the pen for closed eyes.
        y = 0.63
        centers = [at(0.39, y), at(0.61, y)]
        pen = QPen(ink, max(2.0, size * 0.03))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)

        # Step 2: happy: closed, smiling eyes:  ^ ^
        if state == "happy":
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            for center in centers:
                box = QRectF(center.x() - size * 0.05, center.y() - size * 0.035,
                             size * 0.10, size * 0.09)
                painter.drawArc(box, 20 * 16, 140 * 16)
            return
        # Step 3: dragged: squeezed shut:  > <
        if state == "dragged":
            painter.setPen(pen)
            reach = size * 0.04
            for center, direction in zip(centers, (1, -1)):
                tip = QPointF(center.x() + direction * reach, center.y())
                painter.drawLine(QPointF(center.x() - direction * reach, center.y() - reach), tip)
                painter.drawLine(QPointF(center.x() - direction * reach, center.y() + reach), tip)
            return

        # Step 4: round eyes, bigger when curious or alarmed.
        if state == "listening" or state == "attention":
            radius = size * 0.062
        elif state == "alarm":
            radius = size * 0.07
        else:
            radius = size * 0.05

        # Step 5: a quick blink every 4 seconds in the calm states.
        blinking = state in ("idle", "talking", "listening") and (t % 4.0) > 3.85

        # Step 6: glance up while thinking.
        look_x = 0.0
        look_y = 0.0
        if state == "thinking":
            look_x = size * 0.012
            look_y = -size * 0.02

        # Step 7: draw each eye (a line while blinking).
        painter.setPen(Qt.PenStyle.NoPen)
        for index, center in enumerate(centers):
            if blinking:
                painter.setPen(pen)
                painter.drawLine(QPointF(center.x() - radius, center.y()),
                                 QPointF(center.x() + radius, center.y()))
                painter.setPen(Qt.PenStyle.NoPen)
                continue
            r = radius
            if state == "confused" and index == 0:
                r = radius * 0.7          # one eye smaller: a puzzled look
            painter.setBrush(ink)
            painter.drawEllipse(QPointF(center.x() + look_x, center.y() + look_y), r, r)
            # a small highlight makes the eyes look alive
            painter.setBrush(QColor(255, 255, 255, 220))
            painter.drawEllipse(QPointF(center.x() + look_x - r * 0.3,
                                        center.y() + look_y - r * 0.3), r * 0.3, r * 0.3)

    def _draw_mouth(self, painter, at, size, state, t, ink):
        # Draws the mouth. Its shape depends on the state.
        center = at(0.50, 0.78)
        pen = QPen(ink, max(2.0, size * 0.028))
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        if state == "talking":            # opens and closes
            opening = size * (0.015 + 0.035 * abs(math.sin(t * 9.0)))
            painter.setBrush(ink)
            painter.drawEllipse(center, size * 0.045, opening)
        elif state == "alarm":            # wide open
            painter.setBrush(ink)
            painter.drawEllipse(center, size * 0.06, size * 0.055)
        elif state == "listening":        # a small "o"
            painter.drawEllipse(center, size * 0.022, size * 0.022)
        elif state in ("thinking", "dragged"):    # a flat line
            painter.drawLine(QPointF(center.x() - size * 0.04, center.y()),
                             QPointF(center.x() + size * 0.04, center.y()))
        elif state == "confused":         # a wavy line
            wave = QPainterPath(QPointF(center.x() - size * 0.06, center.y()))
            wave.cubicTo(QPointF(center.x() - size * 0.03, center.y() - size * 0.035),
                         QPointF(center.x() + size * 0.03, center.y() + size * 0.035),
                         QPointF(center.x() + size * 0.06, center.y()))
            painter.drawPath(wave)
        else:
            # a smile, wider when happy
            if state == "happy":
                width = size * 0.09
            else:
                width = size * 0.06
            box = QRectF(center.x() - width, center.y() - width * 0.9, width * 2, width * 1.4)
            painter.drawArc(box, 200 * 16, 140 * 16)
