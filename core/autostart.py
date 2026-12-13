# =====================================================================
# core/autostart.py  -  "Start Delta when Windows starts"
# =====================================================================
# Windows runs every program listed under one registry key when you sign
# in. Switching the setting on adds Delta to that list; switching it off
# removes it. Qt's QSettings can read and write the registry, and only
# your own user's key is touched (no administrator rights needed).
# On Mac or Linux this does nothing.
# =====================================================================

import sys
from pathlib import Path

from PySide6.QtCore import QSettings

from core import paths

RUN_KEY = "HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Run"


def start_command():
    """The command Windows should run to start Delta (with no console)."""
    # sys.frozen is set when running as the built .exe, so launch that directly instead of python. [AI-assisted]
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}"'                # the built Delta.exe
    python = Path(sys.executable)
    no_console = python.with_name("pythonw.exe")    # pythonw = no black window
    runner = no_console if no_console.exists() else python
    return f'"{runner}" "{paths.program_folder() / "Delta.pyw"}"'


def set_autostart(turn_on):
    """Add or remove Delta from the Windows start-up list."""
    if not sys.platform.startswith("win"):
        return
    registry = QSettings(RUN_KEY, QSettings.Format.NativeFormat)
    if turn_on:
        registry.setValue("Delta", start_command())
    else:
        registry.remove("Delta")
    registry.sync()
