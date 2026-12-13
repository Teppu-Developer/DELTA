# =====================================================================
# pet/sounds.py  -  the pet's two sounds
# =====================================================================
#   ping   a soft sound asking for your attention
#   alarm  for critical alerts
#
# They are data/sounds/ping.wav and data/sounds/alarm.wav. Replace those
# files with your own .wav files to change the sounds. If a file is
# missing, the computer's normal "beep" is used instead.
# =====================================================================

from PySide6.QtCore import QObject, QUrl
from PySide6.QtWidgets import QApplication

from core import paths

try:
    from PySide6.QtMultimedia import QSoundEffect
except ImportError:            # sound support not installed: beep instead
    QSoundEffect = None


class Sounds(QObject):
    # Loads and plays the pet's two sounds.

    def __init__(self, settings):
        # Loads ping.wav and alarm.wav (if they exist).
        super().__init__()
        self.settings = settings
        self.effects = {}               # "ping" / "alarm" -> a loaded sound
        for name in ("ping", "alarm"):
            file = paths.sub_folder("sounds") / f"{name}.wav"
            if file.exists() and QSoundEffect is not None:
                effect = QSoundEffect(self)
                effect.setSource(QUrl.fromLocalFile(str(file)))
                self.effects[name] = effect

    def play(self, name):
        # Plays "ping" or "alarm" (if sound is switched on in the settings).

        # Step 1: sound switched off: do nothing.
        if not self.settings.get("pet.sound", True):
            return

        # Step 2: no sound file: use the computer's normal beep.
        effect = self.effects.get(name)
        if effect is None:
            QApplication.beep()
            return

        # Step 3: play it at the chosen volume.
        effect.setVolume(float(self.settings.get("pet.volume", 0.6)))
        effect.play()
