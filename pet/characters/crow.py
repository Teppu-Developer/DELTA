# =====================================================================
# pet/characters/crow.py  -  the crow character (drawn with code)
# =====================================================================
# One of the two built-in characters (see CHARACTERS in
# pet/characters/__init__.py). It has the same ten states as the triangle,
# but its own way of moving:
#
#     idle       breathes, blinks, and now and then tilts its head
#     listening  head cocked to one side, eye wide open (curious)
#     thinking   looks up while three dots drift above it
#     talking    beak opens and closes
#     happy      hops, flutters its wing, eye squeezed into a smile
#     confused   head tilted the other way, crest ruffled, a "?" above
#     attention  crest raised, a hopping "!" above
#     alert      wing half raised and flapping, feather edges glow
#     alarm      wing flapping wildly, beak wide open, everything glows red
#     dragged    wing and legs flailing, eye squeezed shut
#
# HOW IT IS DRAWN
# It builds on DrawnModel (pet/characters/drawing.py), which moves the
# painter so the character's square is one unit wide (0.0 = left/top
# edge, 1.0 = right/bottom edge). So every body part here is drawn with
# simple numbers between 0 and 1: "the head is a circle at (0.36, 0.33)
# with radius 0.16".
#
# The crow faces LEFT. Each state's movement is described once, in
# _pose(), as a handful of numbers (head angle, wing angle, beak
# opening...). The drawing functions only read those numbers.
# =====================================================================

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainterPath, QRadialGradient

from pet.characters.drawing import DrawnModel, Pose, edge_pen, outline_pen, rotate_about

# ---- the crow's own colors (do not change with the theme) ----
FEATHER = "#23263a"         # main blue-black plumage
FEATHER_LIGHT = "#3c4a7c"   # blue sheen on top of the feathers
FEATHER_PURPLE = "#4a3d70"  # purple sheen, mostly on the wing
OUTLINE = "#0d0e17"         # dark edge around every shape
BEAK = "#40414d"
BEAK_LIGHT = "#6b6d7c"
LEG = "#55565f"
IRIS = "#f2b134"            # amber eye
BEAK_WIDE = 26.0            # degrees the lower beak opens when pose.mouth = 1

# ---- where the main body parts sit (unit coordinates, see module notes) ----
NECK = (0.43, 0.47)         # the head turns around this point
SHOULDER = (0.47, 0.50)     # the wing swings around this point
HEAD = (0.36, 0.33)
HEAD_RADIUS = 0.16
EYE = (0.32, 0.30)


class CrowModel(DrawnModel):
    # A crow drawn with QPainter.

    name = "Crow"
    key = "crow"
    mark_anchor = (0.60, 0.0)       # "!" and "?" go up and to the right of the head

    def _draw(self, painter, pose, t, colors):
        # Draws the whole crow, back to front, so nearer parts cover farther ones.
        self._draw_legs(painter, pose, t)
        self._draw_tail(painter, pose)
        self._draw_body(painter, pose)
        self._draw_scarf(painter, colors)
        self._draw_wing(painter, pose)
        self._draw_head(painter, pose, t)

    # ---------------- the pose table: how each state moves ----------------

    def _pose(self, state, t, colors):
        # Gives back the crow's pose for a state at time t (seconds).
        # sin() goes smoothly between -1 and 1, so "a + b * sin(t * speed)"
        # makes something move back and forth around a.

        # Step 1: every state breathes, and most blink every 4 seconds.
        pose = Pose()
        pose.breath = 1.0 + 0.015 * math.sin(t * 2.0)
        blinking = (t % 4.0) > 3.85

        # Step 2: the numbers for this state.
        if state == "idle":
            # mostly still, sometimes a slow curious lean
            pose.head_angle = 8.0 * max(0.0, math.sin(t * 0.6)) ** 3
            pose.eye = "blink" if blinking else "open"
        elif state == "listening":
            pose.head_angle = 16.0
            pose.eye = "blink" if blinking else "wide"
        elif state == "thinking":
            pose.head_angle = -12.0
            pose.eye = "up"
        elif state == "talking":
            pose.mouth = (6.0 + 20.0 * abs(math.sin(t * 9.0))) / BEAK_WIDE
            pose.eye = "blink" if blinking else "open"
        elif state == "happy":
            pose.hop = 0.05 * abs(math.sin(t * 6.0))
            pose.wing_angle = 22.0 + 14.0 * math.sin(t * 18.0)
            pose.mouth = 6.0 / BEAK_WIDE
            pose.eye = "happy"
        elif state == "confused":
            pose.head_angle = -18.0
            pose.crest = 0.6
            pose.eye = "open"
        elif state == "attention":
            pose.crest = 1.0
            pose.eye = "wide"
            pose.hop = 0.025 * abs(math.sin(t * 4.0))
        elif state == "alert":
            pose.wing_angle = 30.0 + 12.0 * math.sin(t * 14.0)
            pose.crest = 1.0
            pose.eye = "wide"
            pose.glow = QColor(colors["warning"])
        elif state == "alarm":
            pose.wing_angle = 62.0 + 26.0 * math.sin(t * 30.0)
            pose.mouth = 1.0
            pose.crest = 1.0
            pose.eye = "wide"
            pose.glow = QColor(colors["danger"])
            pose.ruffled = True
        elif state == "dragged":
            pose.wing_angle = 40.0 + 32.0 * math.sin(t * 25.0)
            pose.eye = "squeezed"
            pose.dangle = True
            pose.head_angle = 6.0 * math.sin(t * 12.0)
        return pose

    # ---------------- small drawing helper ----------------

    def _feather_brush(self, top_left, bottom_right, sheen=FEATHER_LIGHT):
        # Gives back a "brush" (a fill) for feathers: a fade from a colored
        # sheen into dark feather color, running between the two corners.
        gradient = QLinearGradient(QPointF(top_left[0], top_left[1]),
                                   QPointF(bottom_right[0], bottom_right[1]))
        gradient.setColorAt(0.0, QColor(sheen))
        gradient.setColorAt(0.45, QColor(FEATHER))
        gradient.setColorAt(1.0, QColor(FEATHER).darker(130))
        return QBrush(gradient)

    # ---------------- body parts (drawn back to front) ----------------

    def _draw_legs(self, painter, pose, t):
        # Draws two thin legs with toes. While dragged, they swing about.
        painter.setPen(outline_pen(0.016, LEG))
        for index, hip_x in enumerate((0.47, 0.57)):
            # Step 1: where the leg starts and where the foot is.
            hip = QPointF(hip_x, 0.80)
            if pose.dangle:
                swing = 0.05 * math.sin(t * 14.0 + index * 1.7)
                foot = QPointF(hip_x + swing, 0.97)
            else:
                foot = QPointF(hip_x - 0.01, 0.93)
            # Step 2: the leg, then three toes forward (left) and one back.
            painter.drawLine(hip, foot)
            for dx, dy in ((-0.05, 0.012), (-0.04, 0.03), (-0.02, 0.035), (0.025, 0.012)):
                painter.drawLine(foot, QPointF(foot.x() + dx, foot.y() + dy))

    def _draw_tail(self, painter, pose):
        # Draws a fan of three long tail feathers behind the body, pointing right.
        # (save()/restore() undo the turning afterwards.)
        painter.save()
        if pose.ruffled:
            rotate_about(painter, (0.66, 0.66), -6.0)    # tail flicks up in an alarm
        painter.setPen(edge_pen(pose))
        painter.setBrush(self._feather_brush((0.6, 0.6), (0.95, 0.85), FEATHER_PURPLE))
        for spread in (-0.05, 0.0, 0.05):
            tail = QPainterPath(QPointF(0.62, 0.62 + spread * 0.3))
            tail.lineTo(QPointF(0.94, 0.74 + spread))
            tail.quadTo(QPointF(0.97, 0.80 + spread), QPointF(0.92, 0.83 + spread))
            tail.lineTo(QPointF(0.62, 0.76 + spread * 0.3))
            tail.closeSubpath()
            painter.drawPath(tail)
        painter.restore()

    def _draw_body(self, painter, pose):
        # Draws the round, slightly forward-leaning body, with a lighter breast.

        # Step 1: lean the body forward, and size it with the breathing.
        painter.save()
        rotate_about(painter, (0.53, 0.62), -12.0)
        center = QPointF(0.53, 0.62)
        rx = 0.25 * pose.breath
        ry = 0.21 * pose.breath

        # Step 2: the body oval.
        painter.setPen(edge_pen(pose))
        painter.setBrush(self._feather_brush((0.3, 0.4), (0.75, 0.85)))
        painter.drawEllipse(center, rx, ry)

        # Step 3: a soft blue sheen across the breast (fading out at its edge).
        sheen = QRadialGradient(QPointF(0.40, 0.58), 0.16)
        sheen.setColorAt(0.0, QColor(84, 104, 170, 130))
        sheen.setColorAt(1.0, QColor(84, 104, 170, 0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(sheen))
        painter.drawEllipse(QPointF(0.42, 0.60), 0.15, 0.13)

        # Step 4: feathers standing on end during an alarm.
        if pose.ruffled:
            self._draw_ruffles(painter, center, rx, ry)
        painter.restore()

    def _draw_ruffles(self, painter, center, rx, ry):
        # Draws little feather spikes standing out around the body (alarm only).
        painter.setPen(outline_pen(0.012))
        painter.setBrush(QColor(FEATHER))
        for step in range(9):
            # each spike is a thin triangle from the body's edge outward
            # (cos and sin give the point on the oval at that angle)
            angle = math.radians(200 + step * 20)
            base = QPointF(center.x() + math.cos(angle) * rx * 0.95,
                           center.y() + math.sin(angle) * ry * 0.95)
            tip = QPointF(center.x() + math.cos(angle) * rx * 1.18,
                          center.y() + math.sin(angle) * ry * 1.18)
            spike = QPainterPath(QPointF(base.x() - 0.015, base.y()))
            spike.lineTo(tip)
            spike.lineTo(QPointF(base.x() + 0.015, base.y()))
            painter.drawPath(spike)

    def _draw_scarf(self, painter, colors):
        # Draws a small scarf in the theme's accent color.

        # Step 1: the band around the neck.
        accent = QColor(colors["accent"])
        painter.setPen(outline_pen(0.01, accent.darker(170).name()))
        painter.setBrush(accent)
        band = QPainterPath(QPointF(0.30, 0.43))
        band.quadTo(QPointF(0.42, 0.53), QPointF(0.55, 0.44))
        band.lineTo(QPointF(0.56, 0.49))
        band.quadTo(QPointF(0.42, 0.60), QPointF(0.29, 0.48))
        band.closeSubpath()
        painter.drawPath(band)

        # Step 2: the knot's two loose ends behind the neck.
        tail = QPainterPath(QPointF(0.53, 0.47))
        tail.lineTo(QPointF(0.64, 0.50))
        tail.lineTo(QPointF(0.60, 0.54))
        tail.lineTo(QPointF(0.66, 0.58))
        tail.lineTo(QPointF(0.54, 0.53))
        tail.closeSubpath()
        painter.drawPath(tail)

    def _draw_wing(self, painter, pose):
        # Draws the near wing: folded on the body at rest, lifted by wing_angle.

        # Step 1: turn the wing up around the shoulder.
        painter.save()
        rotate_about(painter, SHOULDER, -pose.wing_angle)

        # Step 2: the wing shape. Its back edge has one bump per feather.
        painter.setPen(edge_pen(pose))
        painter.setBrush(self._feather_brush((0.45, 0.5), (0.85, 0.8), FEATHER_PURPLE))
        wing = QPainterPath(QPointF(0.44, 0.51))
        wing.cubicTo(QPointF(0.58, 0.46), QPointF(0.76, 0.56), QPointF(0.86, 0.72))
        for x, y in ((0.79, 0.73), (0.72, 0.74), (0.65, 0.73), (0.58, 0.71)):
            wing.quadTo(QPointF(x + 0.03, y + 0.035), QPointF(x, y))
        wing.cubicTo(QPointF(0.50, 0.68), QPointF(0.42, 0.60), QPointF(0.44, 0.51))
        painter.drawPath(wing)

        # Step 3: two feather lines for texture.
        painter.setPen(outline_pen(0.008, FEATHER_LIGHT))
        painter.drawLine(QPointF(0.52, 0.56), QPointF(0.76, 0.66))
        painter.drawLine(QPointF(0.50, 0.61), QPointF(0.70, 0.69))
        painter.restore()

    def _draw_head(self, painter, pose, t):
        # Draws the head, crest, beak and eye, all tilted together around the neck.
        painter.save()
        rotate_about(painter, NECK, pose.head_angle)
        self._draw_crest(painter, pose)
        painter.setPen(edge_pen(pose))
        painter.setBrush(self._feather_brush((0.22, 0.17), (0.5, 0.5)))
        painter.drawEllipse(QPointF(HEAD[0], HEAD[1]), HEAD_RADIUS, HEAD_RADIUS * 0.95)
        self._draw_beak(painter, pose)
        self._draw_eye(painter, pose, t)
        painter.restore()

    def _draw_crest(self, painter, pose):
        # Draws three small head feathers that stand up as pose.crest goes up.
        painter.setPen(outline_pen(0.01))
        painter.setBrush(QColor(FEATHER))
        for index, base_x in enumerate((0.33, 0.38, 0.43)):
            lean = -0.02 + index * 0.025
            height = 0.04 + 0.06 * pose.crest
            feather = QPainterPath(QPointF(base_x - 0.025, 0.20))
            feather.quadTo(QPointF(base_x + lean, 0.20 - height * 1.3),
                           QPointF(base_x + lean + 0.02, 0.20 - height))
            feather.lineTo(QPointF(base_x + 0.025, 0.21))
            feather.closeSubpath()
            painter.drawPath(feather)

    def _draw_beak(self, painter, pose):
        # Draws a strong, slightly hooked beak pointing left. The lower half
        # opens as pose.mouth goes up.
        hinge = (0.24, 0.355)

        # Step 1: the lower beak first (turned open), so the upper one covers it.
        painter.save()
        rotate_about(painter, hinge, -pose.mouth * BEAK_WIDE)
        painter.setPen(outline_pen(0.01))
        painter.setBrush(QColor(BEAK).darker(115))
        lower = QPainterPath(QPointF(0.25, 0.36))
        lower.quadTo(QPointF(0.15, 0.39), QPointF(0.07, 0.375))
        lower.quadTo(QPointF(0.16, 0.405), QPointF(0.25, 0.40))
        lower.closeSubpath()
        painter.drawPath(lower)
        painter.restore()

        # Step 2: the upper beak, lighter at the top, with a little hook.
        gradient = QLinearGradient(QPointF(0.1, 0.30), QPointF(0.1, 0.38))
        gradient.setColorAt(0.0, QColor(BEAK_LIGHT))
        gradient.setColorAt(1.0, QColor(BEAK))
        painter.setBrush(QBrush(gradient))
        upper = QPainterPath(QPointF(0.25, 0.30))
        upper.cubicTo(QPointF(0.18, 0.30), QPointF(0.09, 0.32), QPointF(0.05, 0.37))
        upper.quadTo(QPointF(0.06, 0.385), QPointF(0.08, 0.375))   # the little hook
        upper.quadTo(QPointF(0.16, 0.36), QPointF(0.25, 0.365))
        upper.closeSubpath()
        painter.drawPath(upper)

    def _draw_eye(self, painter, pose, t):
        # Draws one big amber eye. Its shape depends on pose.eye.
        center = QPointF(EYE[0], EYE[1])

        # Step 1: closed eyes are just pale lines.
        pen = outline_pen(0.014, "#f4efe4")
        if pose.eye in ("happy", "squeezed", "blink"):
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            if pose.eye == "happy":         # a smiling arc:  ^
                painter.drawArc(QRectF(center.x() - 0.035, center.y() - 0.02, 0.07, 0.06),
                                20 * 16, 140 * 16)
            elif pose.eye == "squeezed":    # squeezed shut:  >
                painter.drawLine(QPointF(center.x() - 0.03, center.y() - 0.025), center)
                painter.drawLine(QPointF(center.x() - 0.03, center.y() + 0.025), center)
            else:                           # mid-blink: a flat line
                painter.drawLine(QPointF(center.x() - 0.035, center.y()),
                                 QPointF(center.x() + 0.035, center.y()))
            return

        # Step 2: an open eye: the iris (bigger when wide). It takes the
        #         alert color during alerts, and is amber otherwise.
        if pose.eye == "wide":
            radius = 0.052
        else:
            radius = 0.045
        painter.setPen(outline_pen(0.008))
        if pose.glow is not None:
            painter.setBrush(pose.glow)
        else:
            painter.setBrush(QColor(IRIS))
        painter.drawEllipse(center, radius, radius)

        # Step 3: the pupil: looking up while thinking, otherwise forward (left).
        if pose.eye == "up":
            look = QPointF(-0.004, -0.018)
        else:
            look = QPointF(-0.01, 0.0)
        if pose.eye == "wide":
            pupil = radius * 0.42
        else:
            pupil = radius * 0.55
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(OUTLINE))
        painter.drawEllipse(center + look, pupil, pupil)

        # Step 4: a small white highlight.
        painter.setBrush(QColor(255, 255, 255, 230))
        painter.drawEllipse(center + look + QPointF(-pupil * 0.4, -pupil * 0.45),
                            pupil * 0.38, pupil * 0.38)
