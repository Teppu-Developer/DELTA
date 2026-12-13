# =====================================================================
# main.py  -  builds every part of Delta and connects them
# =====================================================================
# START READING HERE. (HOW_IT_WORKS.md has a picture of how it fits.)
#
#   services/     the things Delta looks after: planner, notes, alerts,
#                 files, the computer's idle time and CPU heat
#   assistant/    turns what you type into an action (rules or an AI model)
#   pet/          the desktop pet and its bubble, chat box and Quick Add window
#   dashboard/    the control panel window and its pages
#   core/         small shared tools: settings, saving files, themes, dates
#
# When Delta starts, only the pet appears. The dashboard window is made
# the first time you choose "Open Dashboard" from the pet's right-click
# menu.
# =====================================================================

import sys
import traceback
from datetime import datetime

from PySide6.QtCore import QLockFile
from PySide6.QtWidgets import QApplication, QMessageBox

from assistant.brain import Brain
from assistant.ollama_manager import OllamaManager
from core import paths, theme
from core.settings import Settings
from pet.pet_controller import PetController
from services.alerts import AlertChecker
from services.monitor import Monitor
from services.notes import Notes
from services.planner import Planner


class Delta:
    # The running program. Dashboard pages reach everything through it.

    def __init__(self, qt_app):
        # Builds every part of Delta and connects them.

        # Step 1: the settings and the theme.
        self.qt_app = qt_app
        self.settings = Settings(paths.data_file("settings.json"))
        self.colors = theme.colors_for(theme.current_theme_name())
        qt_app.setStyleSheet(theme.build_stylesheet(self.colors))

        # Step 2: the services (the things Delta looks after).
        self.monitor = Monitor(self.settings)
        self.planner = Planner(self.settings)
        self.notes = Notes()
        self.alerts = AlertChecker(self.settings, self.planner, self.monitor)
        self.ollama = OllamaManager(self.settings)

        # Step 3: the brain, which understands what you type.
        self.brain = Brain(self.settings, self.planner, self.notes, self.alerts,
                           self.monitor)

        # Step 4: the pet, and what its right-click menu does.
        self.pet = PetController(self.settings, self.colors, self.brain,
                                 self.planner, self.notes, self.alerts)
        self.pet.dashboard_requested.connect(self.open_dashboard)
        self.pet.quit_requested.connect(qt_app.quit)

        # Step 5: the dashboard is made the first time it's opened, and
        #         shut_down runs when Delta is about to close.
        self.dashboard = None
        qt_app.aboutToQuit.connect(self.shut_down)

    def start(self):
        # Starts the timers, shows the pet, and starts Ollama if it's in use.
        self.monitor.start()
        self.alerts.start()
        self.pet.start()
        if self.settings.get("ai.mode") == "ollama":
            self.ollama.start_if_needed()

    def open_dashboard(self):
        # Opens the dashboard (from the pet's right-click menu, the only way in).

        # Step 1: make it the first time. (It's imported here, so Delta
        #         starts faster when the dashboard isn't needed.)
        if self.dashboard is None:
            from dashboard.window import DashboardWindow
            self.dashboard = DashboardWindow(self)

        # Step 2: show it in front of other windows.
        self.dashboard.showNormal()
        self.dashboard.raise_()
        self.dashboard.activateWindow()

    def use_theme(self, name):
        # Switches theme: saves it, and restyles the dashboard and the pet at once.
        theme.save_theme_choice(name)
        self.colors = theme.colors_for(name)
        self.qt_app.setStyleSheet(theme.build_stylesheet(self.colors))
        self.pet.set_colors(self.colors)

    def shut_down(self):
        # Delta is closing: tidy up so nothing is left running.
        self.pet.shutdown()
        self.ollama.stop_server()       # only if Delta started it


# ---------------------------------------------------------------------
# Starting the program
# ---------------------------------------------------------------------

def log_error(kind, error, trace):
    # Writes an unexpected error to data/delta.log (Delta has no console).

    # Step 1: turn the error into readable text.
    text = "".join(traceback.format_exception(kind, error, trace))

    # Step 2: add it to the log file, with the date and time.
    try:
        with open(paths.data_file("delta.log"), "a", encoding="utf-8") as log:
            log.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}]\n{text}")
    except OSError:
        pass

    # Step 3: also print it, when Delta was started from a console.
    if sys.stderr is not None:
        print(text, file=sys.stderr)


def main():
    # Starts Delta and runs it until it's closed.

    # Step 1: make the Qt application. Closing the dashboard must not
    #         close Delta, and unexpected errors go to the log.
    qt_app = QApplication(sys.argv)
    qt_app.setApplicationName("Delta")
    qt_app.setQuitOnLastWindowClosed(False)
    sys.excepthook = log_error

    # Step 2: only one Delta at a time (two would show every alert twice).
    #         The lock file stays locked as long as this Delta runs.
    lock = QLockFile(str(paths.data_file("delta.lock")))
    lock.setStaleLockTime(0)
    if not lock.tryLock(100):
        QMessageBox.information(None, "Delta", "Delta is already running.")
        return 0

    # Step 3: build and start Delta. If that fails, say why.
    try:
        delta = Delta(qt_app)
        delta.start()
    except Exception:
        log_error(*sys.exc_info())
        QMessageBox.critical(None, "Delta", "Delta couldn't start.\n\n"
                             + traceback.format_exc(limit=4)
                             + "\nDetails were saved in data/delta.log")
        return 1

    # Step 4: run until Delta is closed.
    return qt_app.exec()
