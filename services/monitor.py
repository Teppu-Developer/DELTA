# =====================================================================
# Monitor
# Gets two things from the computer: idle time and CPU temperature.
# =====================================================================
# 1. Idle time = how long since you last used the keyboard or mouse.
#    The "Take a break" alert uses it.
# 2. CPU temperature. The "CPU running hot" alert uses it.
#
# Qt can't get these, so this file asks Windows:
#   - Idle time comes from the Windows function GetLastInputInfo, using
#     the ctypes module. If that doesn't work we check if the mouse moved.
#   - CPU temperature comes from a PowerShell command. It tries
#     LibreHardwareMonitor first (if it's running), then the Windows
#     "thermal zone". If neither works the temperature is None and the
#     CPU alert just doesn't go off.
#
# Delta only reads these. It doesn't control any other programs.
# =====================================================================

import ctypes
import subprocess
import sys
import time

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QCursor

from core.background import run_in_background

ON_WINDOWS = sys.platform.startswith("win")

# The PowerShell command. It prints the temperature in degrees C, or nothing.
TEMPERATURE_COMMAND = (
    "$s = Get-CimInstance -Namespace root/LibreHardwareMonitor -ClassName Sensor "
    "-ErrorAction SilentlyContinue | Where-Object { $_.SensorType -eq 'Temperature' "
    "-and $_.Identifier -match 'cpu' };"
    "if ($s) { ($s | Measure-Object -Property Value -Maximum).Maximum; exit };"
    "$z = Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature "
    "-ErrorAction SilentlyContinue;"
    "if ($z) { (($z | Measure-Object -Property CurrentTemperature -Maximum).Maximum / 10) - 273.15 }"
)


class LastInputInfo(ctypes.Structure):
    # The shape of the information that Windows' GetLastInputInfo fills in:
    # its own size, and the time of the last key press or mouse move.
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def windows_idle_seconds():
    # Gives back the seconds since the last key press or mouse move
    # (This only works on Windows).

    # Step 1: Make an empty LastInputInfo. Windows wants its size filled in first.
    info = LastInputInfo()
    info.cbSize = ctypes.sizeof(info)

    # Step 2: Ask Windows to fill in the time of the last input.
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))

    # Step 3: Subtract it from the time now. Both count milliseconds since
    #         Windows started. The "& 0xFFFFFFFF" keeps the answer right
    #         when the counter goes back to 0 (after about 49 days).
    milliseconds = (ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF
    return milliseconds / 1000


def read_cpu_temperature():
    # Gives back the CPU temperature in degrees C, or None if it can't be read.
    # This is slow, so it is only run on a worker thread.

    # Step 1: Only Windows has PowerShell.
    if not ON_WINDOWS:
        return None

    # Step 2: Run the PowerShell command (without a window flashing up,
    #         and giving up after 20 seconds).
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", TEMPERATURE_COMMAND],
        capture_output=True, text=True, timeout=20,
        creationflags=subprocess.CREATE_NO_WINDOW)

    # Step 3: Read the number from the last line it printed.
    try:
        lines = result.stdout.strip().splitlines()
        last_line = lines[-1]
        value = float(last_line.replace(",", "."))
    except (ValueError, IndexError):
        return None      # it printed nothing useful

    # Step 4: Ignore numbers that can't be a real temperature.
    if value >= 1 and value <= 150:
        return value
    return None


class Monitor(QObject):
    # Keeps track of idle time and the CPU temperature.

    def __init__(self, settings):
        # Sets up the starting values and the two timers.

        # Step 1: Set up the Qt part of this object.
        super().__init__()
        self.settings = settings

        # Step 2: Starting values.
        self.cpu_temp = None                 # the last reading (None if we don't know)
        self.last_mouse_position = QCursor.pos()
        self.last_mouse_move = time.monotonic()

        # Step 3: A timer to check if the mouse moved (backup for idle time).
        self.mouse_timer = QTimer(self)
        self.mouse_timer.timeout.connect(self.check_mouse)

        # Step 4: A timer to read the CPU temperature every so often.
        self.cpu_timer = QTimer(self)
        self.cpu_timer.timeout.connect(self.update_cpu_temperature)

        # Step 5: Notice when the CPU timer setting is changed.
        settings.changed.connect(self.on_setting_changed)

    def start(self):
        # Starts both timers and takes the first temperature reading.
        self.mouse_timer.start(2000)          # every 2 seconds
        seconds = int(self.settings.get("timers.cpu_check_seconds", 15))
        self.cpu_timer.start(seconds * 1000)
        self.update_cpu_temperature()

    def on_setting_changed(self, key, value):
        # Runs after any setting changes. If it was the CPU timer, use the new time.
        if key == "timers.cpu_check_seconds":
            self.cpu_timer.setInterval(int(value) * 1000)

    def idle_seconds(self):
        # Gives back the seconds since you last used the keyboard or mouse.

        # Step 1: On Windows, ask Windows (this includes the keyboard).
        if ON_WINDOWS:
            try:
                return windows_idle_seconds()
            except (AttributeError, OSError):
                pass

        # Step 2: Otherwise use the time since the mouse last moved.
        return time.monotonic() - self.last_mouse_move

    def check_mouse(self):
        # Runs every 2 seconds. If the mouse is somewhere new, remember when it moved.
        position = QCursor.pos()
        if position != self.last_mouse_position:
            self.last_mouse_position = position
            self.last_mouse_move = time.monotonic()

    def update_cpu_temperature(self):
        # Starts a temperature reading on a worker thread (PowerShell is slow).
        run_in_background(read_cpu_temperature, self.got_cpu_temperature)

    def got_cpu_temperature(self, value, error):
        # Runs when the reading is finished: saves the temperature.
        if error:
            self.cpu_temp = None
        else:
            self.cpu_temp = value
