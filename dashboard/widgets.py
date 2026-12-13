# =====================================================================
# dashboard/widgets.py
# Small helper functions and classes that all the dashboard pages use.
# =====================================================================
# In Qt you make "widgets" (buttons, text boxes, lists) and put them in
# "layouts" that line them up:
#     QVBoxLayout  puts things on top of each other
#     QHBoxLayout  puts things next to each other
#     QFormLayout  makes "label: box" rows
#
# The functions here make common widgets in one line so the pages are shorter.
# The Setting... classes are boxes that save a setting by themselves
# whenever you change them.
# =====================================================================

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QSlider, QSpinBox, QVBoxLayout, QWidget)


class Page(QWidget):
    # Every dashboard page is built on this class.
    # It puts the title at the top. The page adds its widgets to self.content.
    # A page can also have a refresh() method that runs when the page is shown.

    title = "Page"

    def __init__(self, delta):
        # Sets up the page: its layout and title, then calls build().

        # Step 1: remember the running program (from main.py).
        super().__init__()
        self.delta = delta

        # Step 2: let the theme color the page's background.
        self.setObjectName("Page")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)

        # Step 3: a top-to-bottom layout with the title first.
        self.content = QVBoxLayout(self)
        self.content.setContentsMargins(28, 22, 28, 22)
        self.content.setSpacing(12)
        self.content.addWidget(label(self.title, "PageTitle"))

        # Step 4: let the page add its own widgets.
        self.build()

    def build(self):
        # Each page replaces this with its own build() to make its widgets.
        pass

    def refresh(self):
        # Each page can replace this with its own refresh() to update what it shows.
        pass


def label(text, style=None):
    # Makes and gives back a piece of text.
    # style can be None, "PageTitle", "Heading" or "Muted".
    widget = QLabel(text)
    widget.setWordWrap(True)
    if style:
        widget.setObjectName(style)
    return widget


def button(text, on_click, style=None, tooltip=""):
    # Makes and gives back a button that runs on_click when you click it.
    # style can be None, "Primary" (colored in) or "Danger" (red).
    # NOTE: on_click must not take any arguments, because Qt would give it
    # True/False (whether the button is checked).
    widget = QPushButton(text)
    if style:
        widget.setObjectName(style)
    if tooltip:
        widget.setToolTip(tooltip)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    widget.clicked.connect(on_click)
    return widget


def row(items):
    # Gives back a layout with a list of widgets next to each other.
    # If an item is None, it adds stretchy empty space there instead.
    layout = QHBoxLayout()
    layout.setSpacing(8)
    for item in items:
        if item is None:
            layout.addStretch()
        else:
            layout.addWidget(item)
    return layout


def card():
    # Makes a rounded box to put things in. Gives back the box and its layout.
    box = QFrame()
    box.setObjectName("Card")
    layout = QVBoxLayout(box)
    layout.setContentsMargins(16, 14, 16, 14)
    layout.setSpacing(10)
    return box, layout


def ask_yes_no(parent, question):
    # Shows a Yes/No question. Gives back True if you click Yes.
    answer = QMessageBox.question(parent, "Delta", question)
    return answer == QMessageBox.StandardButton.Yes


# ---------------------------------------------------------------------
# Boxes that save a setting by themselves
# Each one remembers the settings and the key (like "pet.name") it belongs to.
# ---------------------------------------------------------------------

class SettingTextBox(QLineEdit):
    # A text box. It saves when you press Enter or click somewhere else.

    def __init__(self, settings, key):
        # Shows the setting's value, and saves when editing is finished.
        super().__init__(settings.get(key))
        self.settings = settings
        self.key = key
        self.editingFinished.connect(self.save)

    def save(self):
        # Saves what's typed in the box to the setting.
        self.settings.set(self.key, self.text().strip())


class SettingNumberBox(QSpinBox):
    # A number box with up and down arrows. It saves every time the number changes.

    def __init__(self, settings, key, low, high, unit=""):
        # Shows the setting's value (between low and high), and saves on every change.
        super().__init__()
        self.settings = settings
        self.key = key
        self.setRange(low, high)
        self.setSuffix(unit)
        self.setValue(int(settings.get(key)))
        self.valueChanged.connect(self.save)

    def save(self, value):
        # Saves the new number to the setting.
        self.settings.set(self.key, value)


class SettingCheckBox(QCheckBox):
    # A tick box for a setting that is True or False.

    def __init__(self, settings, key, text):
        # Shows the setting as ticked or not, and saves on every change.
        super().__init__(text)
        self.settings = settings
        self.key = key
        self.setChecked(bool(settings.get(key)))
        self.toggled.connect(self.save)

    def save(self, on):
        # Saves True (ticked) or False to the setting.
        self.settings.set(self.key, on)


class SettingSlider(QSlider):
    # A slider for a setting between 0 and a bit more than 1, like the pet's size.
    # The slider only does whole numbers, so it shows the setting times 100.
    # (Size 1.25 shows as 125 on the slider.)

    def __init__(self, settings, key, low, high):
        # Shows the setting times 100 on the slider, and saves on every change.
        super().__init__(Qt.Orientation.Horizontal)
        self.settings = settings
        self.key = key
        self.setRange(low, high)
        self.setValue(int(settings.get(key) * 100))
        self.valueChanged.connect(self.save)

    def save(self, value):
        # Saves the slider's number divided by 100 (125 -> 1.25).
        self.settings.set(self.key, value / 100)
