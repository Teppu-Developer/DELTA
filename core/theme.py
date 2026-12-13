# =====================================================================
# core/theme.py  -  colors, fonts and the look of every window
# =====================================================================
# A THEME is a name plus a dictionary of colors. Four come built in.
# Each theme lists only the colors it changes; the rest come from the
# "Delta Dark" theme. Colors are written "#rrggbb".
#
# HOW THE THEME REACHES THE SCREEN
# Qt can style widgets with a "stylesheet", which works much like CSS on
# a web page. STYLESHEET (bottom of this file) is a template with $names
# in it; build_stylesheet() swaps each $name for the theme's color.
# The pet does not use the stylesheet: it reads theme colors directly
# when it draws itself.
# =====================================================================

import json
from string import Template

from core import paths

# Every color a theme has, with what it is used for.
DELTA_DARK = {
    "background": "#15171c",   # window background
    "sidebar":    "#1c1f26",   # left-hand menu
    "card":       "#23272f",   # boxes, inputs, lists, speech bubble
    "hover":      "#2c313b",   # a button under the mouse
    "border":     "#323845",
    "text":       "#e8eaf0",
    "muted":      "#8e95a5",   # less important text
    "accent":     "#7c9cff",   # highlights; also Delta's body color
    "on_accent":  "#0f1220",   # text drawn on top of the accent color
    "selection":  "#34405e",
    "danger":     "#ff6b6b",   # critical alerts, delete buttons
    "warning":    "#ffb454",   # ordinary alerts
    "success":    "#6bd49b",
}

# The four built-in themes. Each lists only the colors that differ.
BUILT_IN_THEMES = {
    "Delta Dark": {},
    "Paper Light": {
        "background": "#f6f5f1", "sidebar": "#ecebe5", "card": "#ffffff",
        "hover": "#efede7", "border": "#d9d6cd", "text": "#25272c",
        "muted": "#7a7d86", "accent": "#3f6ad8", "on_accent": "#ffffff",
        "selection": "#d3defd", "danger": "#d64545", "warning": "#c98512",
        "success": "#2f9e6b"},
    "Midnight Violet": {
        "background": "#13111c", "sidebar": "#1a1726", "card": "#221e33",
        "hover": "#2b2640", "border": "#342e4d", "text": "#ebe7f7",
        "muted": "#958fb0", "accent": "#b18cff", "on_accent": "#170f2b",
        "selection": "#40356b", "danger": "#ff6f91", "warning": "#ffc46b",
        "success": "#7be0b0"},
    "Forest": {
        "background": "#121815", "sidebar": "#18201c", "card": "#1f2a24",
        "hover": "#27352d", "border": "#2e3d34", "text": "#e3ece6",
        "muted": "#8a9c91", "accent": "#7fd6a0", "on_accent": "#0c1a12",
        "selection": "#2f4a3b", "danger": "#ff7a6b", "warning": "#f2c261",
        "success": "#7fd6a0"},
}

FONT = "Segoe UI"


# ---------------------------------------------------------------------
# Finding themes
# ---------------------------------------------------------------------

def all_theme_names():
    # Gives back the names of the four built-in themes, as a list.
    return list(BUILT_IN_THEMES)


def colors_for(name):
    # Gives back every color of a theme, as a dictionary.

    # Step 1: start from a copy of all the Delta Dark colors.
    colors = dict(DELTA_DARK)

    # Step 2: lay the chosen theme's own colors on top. (A theme only
    #         lists the colors it changes, so the rest stay Delta Dark.)
    changes = BUILT_IN_THEMES.get(name, {})
    colors.update(changes)
    return colors


# ---------------------------------------------------------------------
# Which theme is in use (saved in data/theme.json)
# ---------------------------------------------------------------------

def current_theme_name():
    # Gives back the name of the theme saved in data/theme.json.

    # Step 1: read the saved name. If the file is missing or broken,
    #         use "Delta Dark".
    try:
        saved = json.loads(paths.data_file("theme.json").read_text(encoding="utf-8"))
        name = saved.get("theme", "Delta Dark")
    except (OSError, ValueError, AttributeError):
        name = "Delta Dark"

    # Step 2: only give back a theme that actually exists.
    if name in all_theme_names():
        return name
    return "Delta Dark"


def save_theme_choice(name):
    # Saves which theme is in use to data/theme.json.
    paths.data_file("theme.json").write_text(json.dumps({"theme": name}), encoding="utf-8")


# ---------------------------------------------------------------------
# The stylesheet: how every dashboard widget looks
# ---------------------------------------------------------------------

STYLESHEET = Template("""
QWidget { color: $text; font-family: "$font"; font-size: 10pt; }
QMainWindow, QDialog, #Page { background: $background; }

/* ---- left-hand menu ---- */
#Sidebar { background: $sidebar; border-right: 1px solid $border; }
#AppTitle { font-size: 16pt; font-weight: 600; color: $accent; padding: 4px 8px 12px 8px; }
QPushButton#NavButton {
    text-align: left; padding: 9px 12px; border: none;
    border-radius: 8px; background: transparent; font-size: 10.5pt;
}
QPushButton#NavButton:hover   { background: $hover; }
QPushButton#NavButton:checked { background: $card; color: $accent; font-weight: 600; }
#StatusLine { color: $muted; padding: 6px 8px; }

/* ---- page text ---- */
#PageTitle { font-size: 17pt; font-weight: 600; padding-bottom: 4px; }
#Heading   { font-size: 11pt; font-weight: 600; padding-top: 6px; }
#Muted     { color: $muted; }
#Card { background: $card; border: 1px solid $border; border-radius: 10px; }

/* ---- buttons ---- */
QPushButton {
    background: $card; border: 1px solid $border; border-radius: 8px;
    padding: 6px 14px;
}
QPushButton:hover    { background: $hover; }
QPushButton:checked  { background: $selection; border-color: $accent; }
QPushButton:disabled { color: $muted; }
QPushButton#Primary  { background: $accent; color: $on_accent; border: none; font-weight: 600; }
QPushButton#Primary:hover { background: $accent; }
QPushButton#Danger:hover  { background: $danger; color: $on_accent; border: none; }

/* ---- inputs and lists ---- */
QLineEdit, QPlainTextEdit, QTextEdit, QTextBrowser, QListWidget, QComboBox,
QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit {
    background: $card; border: 1px solid $border; border-radius: 8px;
    padding: 5px; selection-background-color: $selection;
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus,
QSpinBox:focus, QDateEdit:focus, QTimeEdit:focus, QDateTimeEdit:focus {
    border: 1px solid $accent;
}
QComboBox QAbstractItemView { background: $card; border: 1px solid $border;
                              selection-background-color: $selection; }
QListWidget::item { padding: 7px; border-radius: 6px; }
QListWidget::item:selected { background: $selection; color: $text; }
QListWidget::item:hover    { background: $hover; }

QCheckBox, QRadioButton { spacing: 8px; }
QCheckBox::indicator, QRadioButton::indicator {
    width: 14px; height: 14px; border: 1px solid $muted; background: $card;
}
QCheckBox::indicator { border-radius: 4px; }
QRadioButton::indicator { border-radius: 8px; }
QCheckBox::indicator:checked, QRadioButton::indicator:checked {
    background: $accent; border: 3px solid $card; outline: 1px solid $accent;
}
/* hide the tiny up/down arrows on number and time boxes (type or scroll instead) */
QSpinBox::up-button, QSpinBox::down-button,
QTimeEdit::up-button, QTimeEdit::down-button { width: 0px; border: none; }
QSlider::groove:horizontal { height: 4px; background: $border; border-radius: 2px; }
QSlider::handle:horizontal { background: $accent; width: 16px; margin: -6px 0; border-radius: 8px; }
QProgressBar { background: $card; border: 1px solid $border; border-radius: 4px;
               max-height: 8px; text-align: center; }
QProgressBar::chunk { background: $accent; border-radius: 3px; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: transparent; color: $muted; padding: 8px 16px;
               border-bottom: 2px solid transparent; }
QTabBar::tab:selected { color: $text; border-bottom: 2px solid $accent; }
QScrollArea { border: none; background: transparent; }
QScrollBar:vertical { background: transparent; width: 9px; }
QScrollBar::handle:vertical { background: $border; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QToolTip { background: $card; color: $text; border: 1px solid $border; }

/* ---- the pet's menu, chat box and quick-add window ---- */
QMenu { background: $card; border: 1px solid $border; border-radius: 8px; padding: 4px; }
QMenu::item { padding: 7px 20px; border-radius: 5px; }
QMenu::item:selected { background: $selection; }
QMenu::separator { height: 1px; background: $border; margin: 4px 6px; }
#PopupFrame { background: $background; border: 1px solid $accent; border-radius: 10px; }
#ChatFrame  { background: $card; border: 1px solid $accent; border-radius: 10px; }
#ChatFrame QLineEdit { border: none; background: transparent; }
""")


def build_stylesheet(colors):
    # Gives back the finished stylesheet text: every $name in the
    # template is swapped for this theme's color.
    return STYLESHEET.safe_substitute(colors, font=FONT)
