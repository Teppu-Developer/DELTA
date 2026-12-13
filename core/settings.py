# =====================================================================
# core/settings.py  -  every option you can change, saved as one file
# =====================================================================
# Settings are stored in data/settings.json as nested "sections":
#
#     { "pet": { "name": "Delta", "scale": 1.0, ... }, "ai": { ... } }
#
# Code reads and writes one option with a "dotted key":
#
#     settings.get("pet.scale")          ->  1.0
#     settings.set("pet.scale", 1.25)    ->  saves the file, then rings
#                                            the "changed" doorbell
#
# SIGNALS (Qt's doorbells)
# A Qt "Signal" is a doorbell. Other parts of Delta "connect" a function
# to it, and every time the signal is "emitted" (the bell rings) those
# functions run. Here, `changed` rings after every set(), so the pet can
# resize itself the moment you move the size slider, for example.
#
# DEFAULTS below is the full list of options. If a setting is missing from
# your file (say, after an update adds a new one), its default is used.
# =====================================================================

import copy
import json

from PySide6.QtCore import QObject, Signal

DEFAULTS = {
    "general": {
        "user_name": "",              # what Delta calls you
        "keep_past_days": 3,          # finished/past tasks are deleted after this
        "first_run_done": False,      # Delta says hello only the first time
    },
    "pet": {
        "name": "Delta",
        "character": "triangle",      # triangle | crow
        "scale": 1.0,                 # size (1.0 = normal)
        "opacity": 1.0,               # 1.0 = solid, 0.3 = see-through
        "always_on_top": True,
        "position": None,             # [x, y], remembered after you drag it
        "bob": True,                  # gently float up and down
        "sound": True,
        "volume": 0.6,
        "deliver_alerts": True,       # off = alerts stay silent
    },
    "timers": {
        "bubble_seconds": 12,         # how long a speech bubble stays
        "trivial_wait_minutes": 15,   # how long a trivial alert waits for a click
        "state_hold_tenths": 5,       # the pet holds a pose at least this long
        "alert_check_seconds": 5,     # how often alerts are checked
        "late_alert_minutes": 60,     # a missed clock alert may still fire this late
        "cpu_check_seconds": 15,      # how often the CPU temperature is read
    },
    "files": {
        "search_folders": [],         # folders the file search looks in
        "recent_count": 10,
    },
    "ai": {
        "mode": "off",                # off | ollama
        "personality": "Friendly, brief and a little playful.",
        "ollama_url": "http://localhost:11434",
        "ollama_model": "llama3.2",
        "timeout_seconds": 180,       # how long to wait for the model's answer
    },
}


class Settings(QObject):
    # Loads, holds and saves all of Delta's settings.

    # The doorbell: rings with (dotted key, new value) after every change.
    changed = Signal(str, object)

    def __init__(self, file_path):
        # Starts with the default settings, then loads the saved ones.

        # Step 1: set up the Qt part of this object (needed for signals).
        super().__init__()

        # Step 2: remember the file, and start from a copy of DEFAULTS.
        self.file_path = file_path
        self.data = copy.deepcopy(DEFAULTS)

        # Step 3: lay the saved settings on top of the defaults.
        self.load()

    def load(self):
        # Reads the settings file and lays its values over the defaults.

        # Step 1: read the file. If it's missing or damaged, keep the defaults.
        try:
            saved = json.loads(self.file_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return

        # Step 2: copy the saved values in section by section. Options that
        #         are missing from the file keep their default value.
        for section in saved:
            values = saved[section]
            if isinstance(values, dict) and section in self.data:
                self.data[section].update(values)

    def save(self):
        # Writes all settings to the settings file.
        try:
            text = json.dumps(self.data, indent=2)
            self.file_path.write_text(text, encoding="utf-8")
        except OSError:
            pass          # a read-only disk should not crash the pet

    def get(self, key, default=None):
        # Gives back one setting, using a dotted key such as "pet.scale".

        # Step 1: split "pet.scale" into the section "pet" and the name "scale".
        section, name = key.split(".", 1)

        # Step 2: look it up (or give back `default` if it isn't there).
        return self.data.get(section, {}).get(name, default)

    def set(self, key, value):
        # Changes one setting, saves the file, and rings the `changed` doorbell.

        # Step 1: split "pet.scale" into the section "pet" and the name "scale".
        section, name = key.split(".", 1)

        # Step 2: if the value is the same as before, there's nothing to do.
        if self.data[section].get(name) == value:
            return

        # Step 3: store the new value and save the file.
        self.data[section][name] = value
        self.save()

        # Step 4: let the rest of Delta know (e.g. the pet resizes itself).
        self.changed.emit(key, value)

    def reset_section(self, section):
        # Puts a whole section (e.g. "timers") back to its default values.
        for name in DEFAULTS[section]:
            default_value = copy.deepcopy(DEFAULTS[section][name])
            self.set(section + "." + name, default_value)
