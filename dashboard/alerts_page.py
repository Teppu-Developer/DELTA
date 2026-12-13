# =====================================================================
# dashboard/alerts_page.py
# The Alerts page.
# =====================================================================
#   left:   all the alerts. Tick or untick one to turn it on or off.
#   right:  edit the alert you picked: name, priority, when it goes off
#           (the trigger) and its numbers, and the messages (one per
#           line, one gets picked at random)
#   bottom: New, Save, Test, Delete, Restore standard alerts
#
# The boxes under "When" change depending on the trigger. They come from
# the TRIGGERS table in services/alerts.py, so if you add a trigger there
# it shows up here too.
# =====================================================================

from datetime import datetime

from PySide6.QtCore import QDateTime, Qt, QTime
from PySide6.QtWidgets import (QComboBox, QDateTimeEdit, QFormLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QPlainTextEdit, QSpinBox, QTimeEdit,
                               QWidget)

from dashboard.widgets import Page, ask_yes_no, button, card, label, row
from services.alerts import PRIORITIES, TRIGGERS, describe


class AlertsPage(Page):
    # The Alerts page: the list of alerts on the left, an editor on the right.

    title = "Alerts"

    def build(self):
        # Makes the page's widgets.

        # Step 1: the starting state.
        self.alerts = self.delta.alerts
        self.current_id = None                 # the id of the alert being edited
        self.field_boxes = {}                  # setting name -> [kind, its input box]

        # Step 2: the list on the left, the editor on the right.
        self.alert_list = QListWidget()
        self.alert_list.setFixedWidth(300)
        self.alert_list.currentItemChanged.connect(self.open_selected)
        self.alert_list.itemChanged.connect(self.on_box_ticked)

        both = row([self.alert_list])
        both.addWidget(self.build_editor(), 1)
        self.content.addLayout(both, 1)

        # Step 3: the buttons along the bottom.
        bottom_buttons = []
        bottom_buttons.append(button("New alert", self.new_alert))
        bottom_buttons.append(button("Save", self.save_alert, "Primary"))
        bottom_buttons.append(button("Test", self.test_alert, tooltip="Show this alert right now"))
        bottom_buttons.append(None)
        bottom_buttons.append(button("Restore standard alerts", self.alerts.add_standard_alerts,
                                     tooltip="Put the five standard alerts back as they first were"))
        bottom_buttons.append(button("Delete", self.delete_alert, "Danger"))
        self.content.addLayout(row(bottom_buttons))

        # Step 4: redraw the list whenever the alerts change.
        self.alerts.changed.connect(self.refresh)

    def build_editor(self):
        # Makes the editor on the right side. Gives back its box.

        # Step 1: name, priority, and "When" (the trigger).
        box, layout = card()
        form = QFormLayout()
        self.name_box = QLineEdit()
        self.priority_box = QComboBox()
        self.priority_box.addItems(PRIORITIES)
        self.trigger_box = QComboBox()
        for key in TRIGGERS:
            # show the label, but also save the key in the box
            self.trigger_box.addItem(TRIGGERS[key]["label"], key)
        self.trigger_box.currentIndexChanged.connect(self.trigger_changed)
        form.addRow("Name", self.name_box)
        form.addRow("Priority", self.priority_box)
        form.addRow("When", self.trigger_box)
        layout.addLayout(form)

        # Step 2: an area for the trigger's own boxes (filled in by
        #         build_trigger_fields, because they change with the trigger).
        self.trigger_area = QWidget()
        self.trigger_form = QFormLayout(self.trigger_area)
        self.trigger_form.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.trigger_area)

        # Step 3: the messages box.
        layout.addWidget(label("Messages (one per line)", "Heading"))
        self.messages_box = QPlainTextEdit()
        layout.addWidget(self.messages_box, 1)
        return box

    def trigger_changed(self, index):
        # When you pick a different trigger, make new boxes with the default values.
        self.build_trigger_fields({})

    def build_trigger_fields(self, values):
        # Makes an input box for each setting the chosen trigger needs,
        # filled in from `values` (or the default values).

        # Step 1: remove the old boxes.
        while self.trigger_form.rowCount() > 0:
            self.trigger_form.removeRow(0)
        self.field_boxes = {}
        # Step 2: one box per field in the trigger's TRIGGERS entry.
        trigger = TRIGGERS[self.trigger_box.currentData()]
        for field in trigger["fields"]:
            key = field[0]
            text = field[1]
            kind = field[2]
            default = field[3]
            # Step 2a: the saved value, or the default.
            if key in values:
                value = values[key]
            else:
                value = default

            # Step 2b: the right kind of box: a number, a time, or a date and time.
            if kind == "number":
                box = QSpinBox()
                box.setRange(0, 100000)
                box.setValue(int(value))
            elif kind == "time":
                box = QTimeEdit(QTime.fromString(value, "HH:mm"))
            else:
                # kind is "datetime"
                if value:
                    moment = datetime.fromisoformat(value)
                else:
                    moment = datetime.now()
                box = QDateTimeEdit(QDateTime(moment))
                box.setDisplayFormat("ddd MMM d, h:mm AP")
                box.setCalendarPopup(True)
            # Step 2c: add it, and remember it so read_trigger_fields can find it.
            self.trigger_form.addRow(text, box)
            self.field_boxes[key] = [kind, box]

    def read_trigger_fields(self):
        # Gives back the numbers and times from the trigger boxes, as a dictionary.
        values = {}
        for key in self.field_boxes:
            kind = self.field_boxes[key][0]
            box = self.field_boxes[key][1]
            if kind == "number":
                values[key] = box.value()
            elif kind == "time":
                values[key] = box.time().toString("HH:mm")
            else:
                values[key] = box.dateTime().toPython().isoformat(timespec="minutes")
        return values

    # ---------------- the list ----------------

    def refresh(self):
        # Redraws the list of alerts.

        # Step 1: refill the list (with its signals off, so refilling doesn't
        #         count as ticking boxes). Each line is "name" over "when",
        #         with a tick box for on/off.
        self.alert_list.blockSignals(True)
        self.alert_list.clear()
        for alert in self.alerts.alerts.items:
            item = QListWidgetItem(alert["name"] + "\n" + describe(alert))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            if alert["enabled"]:
                item.setCheckState(Qt.CheckState.Checked)
            else:
                item.setCheckState(Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, alert["id"])
            self.alert_list.addItem(item)
            if alert["id"] == self.current_id:
                self.alert_list.setCurrentItem(item)
        self.alert_list.blockSignals(False)
        # Step 2: if nothing is picked yet, pick the first alert.
        if self.current_id is None and self.alert_list.count() > 0:
            self.alert_list.setCurrentRow(0)

    def on_box_ticked(self, item):
        # Runs when you tick or untick an alert: turns it on or off.
        alert_id = item.data(Qt.ItemDataRole.UserRole)
        if item.checkState() == Qt.CheckState.Checked:
            self.alerts.set_enabled(alert_id, True)
        else:
            self.alerts.set_enabled(alert_id, False)

    def open_selected(self, item, previous=None):
        # Puts the alert you clicked into the editor (Qt also passes the one
        # selected before, which isn't needed).

        # Step 1: find the clicked alert.
        if item is None:
            return
        alert = self.alerts.alerts.find(item.data(Qt.ItemDataRole.UserRole))
        # Step 2: fill in the editor.
        self.current_id = alert["id"]
        self.name_box.setText(alert["name"])
        self.priority_box.setCurrentText(alert["priority"])
        # (signals off, so changing the trigger doesn't reset the boxes to defaults)
        self.trigger_box.blockSignals(True)
        self.trigger_box.setCurrentIndex(self.trigger_box.findData(alert["trigger"]))
        self.trigger_box.blockSignals(False)
        self.build_trigger_fields(alert["settings"])
        self.messages_box.setPlainText("\n".join(alert["messages"]))

    # ---------------- buttons ----------------

    def editor_contents(self):
        # Gives back an alert dictionary made from what's in the editor.

        # Step 1: the messages: one per line, skipping empty lines.
        messages = []
        for line in self.messages_box.toPlainText().splitlines():
            line = line.strip()
            if line != "":
                messages.append(line)
        # Step 2: keep an existing alert on or off as it was (new ones start on).
        enabled = True
        if self.current_id:
            existing = self.alerts.alerts.find(self.current_id)
            if existing:
                enabled = existing["enabled"]
        # Step 3: put it all together.
        name = self.name_box.text().strip()
        if name == "":
            name = "Alert"
        alert = {}
        alert["id"] = self.current_id
        alert["name"] = name
        alert["enabled"] = enabled
        alert["priority"] = self.priority_box.currentText()
        alert["trigger"] = self.trigger_box.currentData()
        alert["settings"] = self.read_trigger_fields()
        alert["messages"] = messages
        return alert

    def new_alert(self):
        # The New alert button: empties the editor for a new alert.
        self.current_id = None
        self.alert_list.clearSelection()
        self.name_box.setText("New alert")
        self.messages_box.setPlainText("")
        self.build_trigger_fields({})
        self.name_box.setFocus()

    def save_alert(self):
        # The Save button: saves the alert in the editor.
        alert = self.alerts.save(self.editor_contents())
        self.current_id = alert["id"]
        self.refresh()

    def test_alert(self):
        # The Test button: shows the alert in the editor right now.
        self.alerts.test(self.editor_contents())

    def delete_alert(self):
        # The Delete button: asks, then deletes the alert in the editor.
        if not self.current_id:
            return
        if ask_yes_no(self, "Delete the alert \"" + self.name_box.text() + "\"?"):
            self.alerts.delete(self.current_id)
            self.current_id = None
            self.refresh()
