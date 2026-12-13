# =====================================================================
# dashboard/settings_page.py
# The Settings page.
# =====================================================================
#   General          your name, the pet's name, how long to keep past
#                    tasks, show alerts
#   Timers           all the timers Delta uses
#   Data folder      opens the folder where everything is saved
# =====================================================================

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFormLayout, QScrollArea, QVBoxLayout, QWidget

from core import paths
from dashboard.widgets import (Page, SettingCheckBox, SettingNumberBox, SettingTextBox, button,
                               card, label, row)

# The timers: (setting, label, smallest, biggest, unit)
TIMERS = [
    ("timers.bubble_seconds", "Speech bubble stays for", 3, 120, " s"),
    ("timers.trivial_wait_minutes", "Trivial alerts wait for a click", 1, 240, " min"),
    ("timers.state_hold_tenths", "Pet holds each pose at least", 0, 50, " tenths of a s"),
    ("timers.alert_check_seconds", "Check alerts every", 1, 300, " s"),
    ("timers.late_alert_minutes", "A missed clock alert may still fire", 0, 720, " min late"),
    ("timers.cpu_check_seconds", "Read the CPU temperature every", 5, 600, " s"),
]


class SettingsPage(Page):
    # The Settings page: general options, timers, and the data folder.

    title = "Settings"

    def build(self):
        # Makes the page's sections, inside a scroll area.
        self.settings = self.delta.settings
        inside = QWidget()
        inside.setObjectName("Page")
        sections = QVBoxLayout(inside)
        sections.setContentsMargins(0, 0, 8, 0)
        sections.addWidget(self.build_general_card())
        sections.addWidget(self.build_timers_card())
        sections.addLayout(row([button("Open data folder", self.open_data_folder), None]))
        sections.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(inside)
        self.content.addWidget(scroll, 1)

    # ---------------- the sections ----------------

    def build_general_card(self):
        # Makes the General section. These boxes save themselves (see widgets.py).
        box, layout = card()
        layout.addWidget(label("General", "Heading"))
        form = QFormLayout()
        settings = self.settings
        form.addRow("Your name", SettingTextBox(settings, "general.user_name"))
        form.addRow("Pet's name", SettingTextBox(settings, "pet.name"))
        form.addRow("Keep past tasks for",
                    SettingNumberBox(settings, "general.keep_past_days", 0, 365, " days"))
        form.addRow(SettingCheckBox(settings, "pet.deliver_alerts", "Show alerts"))
        layout.addLayout(form)
        return box

    def build_timers_card(self):
        # Makes the Timers section: one number box per timer in TIMERS,
        # and a button to put them all back to normal.
        box, layout = card()
        layout.addWidget(label("Timers", "Heading"))
        self.timer_form = QFormLayout()
        self.timer_boxes = {}
        for timer in TIMERS:
            key = timer[0]
            text = timer[1]
            low = timer[2]
            high = timer[3]
            unit = timer[4]
            self.timer_boxes[key] = SettingNumberBox(self.settings, key, low, high, unit)
            self.timer_form.addRow(text, self.timer_boxes[key])
        layout.addLayout(self.timer_form)
        layout.addLayout(row([button("Restore default timers", self.reset_timers), None]))
        return box

    def reset_timers(self):
        # The "Restore default timers" button: puts every timer back to
        # normal, and updates the boxes to match.
        self.settings.reset_section("timers")
        for key in self.timer_boxes:
            self.timer_boxes[key].setValue(int(self.settings.get(key)))

    def open_data_folder(self):
        # The "Open data folder" button: opens Delta's data folder in File Explorer.
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(paths.data_folder())))
