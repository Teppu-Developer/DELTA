# =====================================================================
# pet/characters  -  what the pet looks like
# =====================================================================
# Two characters come with Delta. They are both DRAWN WITH CODE (no image
# files), using Qt's QPainter: circles, curves and colors.
#
#     triangle.py   Delta's own soft triangle (colors follow the theme)
#     crow.py       a crow with a scarf in the theme's accent color
#     drawing.py    drawing helpers the crow uses
#
# THE PET'S STATES
# The pet is always in one of the STATES below. Each character draws every
# state in its own way, e.g. "happy" = the crow hops and flaps its wing.
#
# EVERY CHARACTER HAS
#     name         shown on the Appearance page
#     size         (width, height) in pixels at normal size
#     paint(painter, rect, state, elapsed_ms, colors)
#                  draws the character inside `rect`; called about 30
#                  times a second. elapsed_ms (time since the state began)
#                  drives the movement; colors are the theme's colors.
#
# To add a character: write a class with those three things (copying
# crow.py is the easiest start) and add it to CHARACTERS.
# =====================================================================

from pet.characters.crow import CrowModel
from pet.characters.triangle import TriangleModel

STATES = {
    "idle":      "Resting; nothing is happening",
    "listening": "The chat box is open",
    "thinking":  "Waiting for the AI model",
    "talking":   "Saying something",
    "happy":     "Just did what you asked",
    "confused":  "Didn't understand, or needs your help",
    "attention": "A trivial alert is waiting for a click",
    "alert":     "Showing a normal or high alert",
    "alarm":     "Showing a critical alert",
    "dragged":   "Being dragged around",
}

# key (saved in settings as pet.character) -> the character's class
CHARACTERS = {
    "triangle": TriangleModel,
    "crow": CrowModel,
}


def make_character(key):
    # Makes and gives back the character with this key (the triangle if
    # the key is unknown).
    character_class = CHARACTERS.get(key, TriangleModel)
    return character_class()
