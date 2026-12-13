# =====================================================================
# dashboard/appearance_page.py
# The Appearance page.
# =====================================================================
#   Theme       pick one of the built-in color themes
#   Character   pick what the pet looks like. The preview moves, and you
#               can pick a state to see how the character acts it out.
#   Pet         size, opacity, floating, sound
# =====================================================================

import time

from PySide6.QtCore import QRectF, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QComboBox, QFormLayout, QListWidget, QScrollArea,
                               QVBoxLayout, QWidget)

from core import theme
from dashboard.widgets import (Page, SettingCheckBox, SettingSlider, button, card, label, row)
from pet.characters import CHARACTERS, STATES, make_character


class CharacterPreview(QWidget):
    # A small square that draws a character moving around in one state.

    def __init__(self, delta):
        # Starts with the triangle at rest, redrawing about 30 times a second.
        super().__init__()
        self.delta = delta
        self.character = make_character("triangle")
        self.state = "idle"
        self.started = time.monotonic()
        self.setFixedSize(150, 150)
        timer = QTimer(self)
        timer.timeout.connect(self.update)
        timer.start(33)

    def show_character(self, key, state):
        # Shows another character and/or state, starting its movement again.
        self.character = make_character(key)
        self.state = state
        self.started = time.monotonic()

    def paintEvent(self, event):
        # Qt calls this whenever the square needs to be drawn.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        elapsed_ms = (time.monotonic() - self.started) * 1000
        self.character.paint(painter, QRectF(10, 10, 130, 130), self.state,
                             elapsed_ms, self.delta.colors)
        painter.end()


class AppearancePage(Page):
    # The Appearance page: theme, character, and how the pet looks.

    title = "Appearance"

    def build(self):
        # Makes the page's three sections, inside a scroll area (the page
        # can be taller than the window).
        inside = QWidget()
        inside.setObjectName("Page")
        sections = QVBoxLayout(inside)
        sections.setContentsMargins(0, 0, 8, 0)
        sections.addWidget(self.build_theme_card())
        sections.addWidget(self.build_character_card())
        sections.addWidget(self.build_pet_card())
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(inside)
        self.content.addWidget(scroll, 1)

    # ---------------- theme ----------------

    def build_theme_card(self):
        # Makes the Theme section: the list of themes and a "Use" button.
        box, layout = card()
        layout.addWidget(label("Theme", "Heading"))
        self.theme_list = QListWidget()
        self.theme_list.setFixedHeight(130)
        self.theme_list.itemDoubleClicked.connect(self.theme_double_clicked)
        layout.addWidget(self.theme_list)
        layout.addLayout(row([button("Use this theme", self.use_theme, "Primary"), None]))
        return box

    def theme_double_clicked(self, item):
        # Double-clicking a theme does the same as the "Use this theme" button.
        self.use_theme()

    def use_theme(self):
        # The "Use this theme" button: switches to the selected theme.
        item = self.theme_list.currentItem()
        if item:
            self.delta.use_theme(item.text())
            self.refresh()

    # ---------------- character ----------------

    def build_character_card(self):
        # Makes the Character section: the list, a state picker, a moving
        # preview, and a "Use" button.

        # Step 1: the list of characters.
        box, layout = card()
        layout.addWidget(label("Character", "Heading"))
        self.character_list = QListWidget()
        for key in CHARACTERS:
            self.character_list.addItem(CHARACTERS[key].name)
        self.character_list.setFixedWidth(220)
        self.character_list.currentRowChanged.connect(self.update_preview)
        # Step 2: the state picker and the preview.
        self.state_box = QComboBox()
        for state in STATES:
            self.state_box.addItem(state)
        self.state_box.currentIndexChanged.connect(self.update_preview)
        self.preview = CharacterPreview(self.delta)
        # Step 3: put them side by side.
        side = QFormLayout()
        side.addRow("Preview state", self.state_box)
        side.addRow(self.preview)
        side.addRow(button("Use this character", self.use_character, "Primary"))
        both = row([self.character_list])
        both.addLayout(side)
        both.addStretch()
        layout.addLayout(both)
        return box

    def selected_character_key(self):
        # Gives back the key (like "crow") of the character picked in the list.
        keys = []
        for key in CHARACTERS:
            keys.append(key)
        number = self.character_list.currentRow()
        if number < 0:
            number = 0               # nothing picked, so use the first one
        return keys[number]

    def update_preview(self):
        # Shows the picked character and state in the preview.
        state = self.state_box.currentText()
        self.preview.show_character(self.selected_character_key(), state)
        self.state_box.setToolTip(STATES[state])

    def use_character(self):
        # The "Use this character" button: the pet becomes that character.
        self.delta.settings.set("pet.character", self.selected_character_key())

    # ---------------- pet ----------------

    def build_pet_card(self):
        # Makes the Pet section: size, opacity, volume and three tick boxes.
        settings = self.delta.settings
        box, layout = card()
        layout.addWidget(label("Pet", "Heading"))
        form = QFormLayout()
        # these sliders and boxes save the settings by themselves (see widgets.py)
        form.addRow("Size", SettingSlider(settings, "pet.scale", 50, 250))
        form.addRow("Opacity", SettingSlider(settings, "pet.opacity", 30, 100))
        form.addRow("Volume", SettingSlider(settings, "pet.volume", 0, 100))
        form.addRow(SettingCheckBox(settings, "pet.always_on_top", "Always on top of other windows"))
        form.addRow(SettingCheckBox(settings, "pet.bob", "Float gently up and down"))
        form.addRow(SettingCheckBox(settings, "pet.sound", "Play sounds"))
        layout.addLayout(form)
        return box

    # ---------------- refreshing ----------------

    def refresh(self):
        # Runs when the page is shown: fills the theme list and selects the
        # theme and character in use.

        # Step 1: the themes, with the current one selected.
        self.theme_list.clear()
        self.theme_list.addItems(theme.all_theme_names())
        current = theme.current_theme_name()
        for row_number in range(self.theme_list.count()):
            item = self.theme_list.item(row_number)
            if item.text() == current:
                self.theme_list.setCurrentItem(item)
        # Step 2: select the character the pet is using now.
        keys = []
        for key in CHARACTERS:
            keys.append(key)
        chosen = self.delta.settings.get("pet.character", "triangle")
        if chosen in keys:
            self.character_list.setCurrentRow(keys.index(chosen))
        else:
            self.character_list.setCurrentRow(0)
