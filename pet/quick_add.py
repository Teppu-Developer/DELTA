# =====================================================================
# pet/quick_add.py  -  the small window Delta opens when it needs help
# =====================================================================
# Most requests are simply done. But when Delta can't fully work one out
# , it opens this window right next to the pet, already filled in with 
# what it DID understand. You fix what's wrong and press Save, or press 
# Cancel. Nothing is saved until you press Save.
#
# It has three forms, one for each kind of feature:
#     Task       title, day, optional time
#     Note       a new note, or one of your existing notes (pick it at the
#                top) to read, change, or delete
#     Reminder   message, when (once / every day / every N minutes), priority
#
# Saying "open my groceries note" also opens this window, with that note
# loaded.
#
# The draft it opens with comes from assistant/actions.py and looks like:
#     {"kind": "task" | "note" | "reminder",
#      "title": "...", "text": "...", "when": <When from core/timeparse.py>,
#      "note_id": "..."}    <- only when an existing note should be opened
# =====================================================================

from datetime import datetime

from PySide6.QtCore import QDate, QDateTime, Qt, QTime, Signal
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDateEdit, QDateTimeEdit, QFormLayout,
                               QFrame, QHBoxLayout, QLineEdit, QMessageBox, QPlainTextEdit,
                               QPushButton, QSpinBox, QStackedWidget, QTimeEdit, QVBoxLayout,
                               QWidget)

from services.alerts import PRIORITIES

KINDS = ["task", "note", "reminder"]


class QuickAddWindow(QWidget):
    # The small window beside the pet for finishing a task, note or reminder.

    finished = Signal(str)            # what the pet should say afterwards
    visibility_changed = Signal()

    def __init__(self, planner, notes, alerts):
        # Builds the window: a kind picker, the three forms, and the buttons.

        # Step 1: remember where to save things.
        super().__init__()
        self.planner = planner
        self.notes = notes
        self.alerts = alerts

        # Step 2: no frame, on top, no taskbar button, so it floats beside the pet.
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
                            | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setFixedWidth(330)

        # Step 3: the visible rounded box (styled as #PopupFrame in core/theme.py).
        frame = QFrame()
        frame.setObjectName("PopupFrame")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(14, 12, 14, 12)

        # Step 4: the Task / Note / Reminder picker. A "stacked widget"
        #         shows one form at a time; the picker chooses which.
        self.kind_choice = QComboBox()
        self.kind_choice.addItems(["Task", "Note", "Reminder"])
        self.forms = QStackedWidget()
        self.forms.addWidget(self.build_task_form())
        self.forms.addWidget(self.build_note_form())
        self.forms.addWidget(self.build_reminder_form())
        self.kind_choice.currentIndexChanged.connect(self.forms.setCurrentIndex)
        self.kind_choice.currentIndexChanged.connect(self.show_delete_button)

        # Step 5: put it all together.
        layout.addWidget(self.kind_choice)
        layout.addWidget(self.forms)
        layout.addLayout(self.build_buttons())
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)

    # ---------------- building the three forms ----------------

    def build_task_form(self):
        # Builds the Task form: title, day, and an optional time.
        form_widget = QWidget()
        form = QFormLayout(form_widget)
        self.task_title = QLineEdit()
        self.task_day = QDateEdit(QDate.currentDate())
        self.task_day.setCalendarPopup(True)
        self.task_has_time = QCheckBox("At a set time")
        self.task_time = QTimeEdit(QTime(9, 0))
        self.task_has_time.toggled.connect(self.task_time.setEnabled)   # time box works only when ticked
        form.addRow("Title", self.task_title)
        form.addRow("Day", self.task_day)
        form.addRow(self.task_has_time, self.task_time)
        return form_widget

    def build_note_form(self):
        # Builds the Note form: which note, its title, and its text.
        form_widget = QWidget()
        form = QFormLayout(form_widget)
        self.note_choice = QComboBox()            # "New note" or an existing one
        self.note_choice.currentIndexChanged.connect(self.load_chosen_note)
        self.note_title = QLineEdit()
        self.note_text = QPlainTextEdit()
        self.note_text.setFixedHeight(160)
        form.addRow("Which note", self.note_choice)
        form.addRow("Title", self.note_title)
        form.addRow("Text", self.note_text)
        return form_widget

    def fill_note_choice(self, select_id=None):
        # Fills the "Which note" list with "New note" plus every existing
        # note, and picks one (select_id, or "New note").

        # Step 1: stop the list's signals while we refill it, so it doesn't
        #         load a note for every item we add.
        self.note_choice.blockSignals(True)
        self.note_choice.clear()

        # Step 2: "New note" first (its data is None), then every note,
        #         each carrying its id.
        self.note_choice.addItem("New note", None)
        for note in self.notes.all():
            self.note_choice.addItem(note["title"], note["id"])

        # Step 3: pick the wanted note (or "New note" if it isn't there).
        index = 0
        if select_id:
            index = max(0, self.note_choice.findData(select_id))
        self.note_choice.setCurrentIndex(index)
        self.note_choice.blockSignals(False)

    def load_chosen_note(self):
        # A note was picked in the list: show its title and text
        # (or empty boxes for "New note").
        note_id = self.note_choice.currentData()
        note = None
        if note_id:
            note = self.notes.get(note_id)
        if note:
            self.note_title.setText(note["title"])
            self.note_text.setPlainText(note["text"])
        else:
            self.note_title.setText("")
            self.note_text.setPlainText("")
        self.show_delete_button()

    def show_delete_button(self):
        # Shows the Delete button only on the Note form, for an existing note.
        is_note_form = self.kind_choice.currentIndex() == KINDS.index("note")
        is_existing_note = self.note_choice.currentData() is not None
        self.delete_button.setVisible(is_note_form and is_existing_note)

    def build_reminder_form(self):
        # Builds the Reminder form: message, repeat, when, every, priority.
        form_widget = QWidget()
        form = QFormLayout(form_widget)
        self.reminder_message = QLineEdit()
        self.reminder_repeat = QComboBox()
        self.reminder_repeat.addItems(["Once", "Every day", "Every few minutes"])
        self.reminder_when = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.reminder_when.setCalendarPopup(True)
        self.reminder_when.setDisplayFormat("ddd MMM d, h:mm AP")
        self.reminder_minutes = QSpinBox()
        self.reminder_minutes.setRange(1, 1440)
        self.reminder_minutes.setValue(30)
        self.reminder_minutes.setSuffix(" minutes")
        self.reminder_priority = QComboBox()
        self.reminder_priority.addItems(PRIORITIES)
        self.reminder_priority.setCurrentText("normal")
        form.addRow("Message", self.reminder_message)
        form.addRow("Repeat", self.reminder_repeat)
        form.addRow("When", self.reminder_when)
        form.addRow("Every", self.reminder_minutes)
        form.addRow("Priority", self.reminder_priority)
        return form_widget

    def build_buttons(self):
        # Builds the bottom row: Delete note (hidden at first), Cancel, Save.
        row = QHBoxLayout()
        self.delete_button = QPushButton("Delete note")
        self.delete_button.setObjectName("Danger")
        self.delete_button.clicked.connect(self.delete_note)
        self.delete_button.hide()
        row.addWidget(self.delete_button)
        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.cancel)
        save = QPushButton("Save")
        save.setObjectName("Primary")
        save.clicked.connect(self.save)
        row.addStretch()
        row.addWidget(cancel)
        row.addWidget(save)
        return row

    # ---------------- filling in a draft ----------------

    def open_draft(self, draft):
        # Shows the right form, filled in with what Delta understood.

        # Step 1: the title goes in every form's first box.
        self.task_title.setText(draft.get("title", ""))
        self.reminder_message.setText(draft.get("title", ""))

        # Step 2: the note form: an existing note, or a new one.
        self.fill_note_choice(draft.get("note_id"))
        if draft.get("note_id"):
            self.load_chosen_note()
        else:
            self.note_title.setText(draft.get("title", ""))
            self.note_text.setPlainText(draft.get("text", ""))

        # Step 3: show the form for this kind.
        self.kind_choice.setCurrentIndex(KINDS.index(draft["kind"]))
        self.show_delete_button()

        # Step 4: fill in the day and time, if any were understood.
        when = draft.get("when")
        if when is not None:
            if when.day:
                self.task_day.setDate(QDate(when.day.year, when.day.month, when.day.day))
            self.task_has_time.setChecked(when.time is not None)
            self.task_time.setEnabled(when.time is not None)
            if when.time:
                self.task_time.setTime(QTime(when.time.hour, when.time.minute))
            moment = when.moment(datetime.now())
            if moment:
                self.reminder_when.setDateTime(QDateTime(moment))
            if when.every_minutes:
                self.reminder_repeat.setCurrentIndex(2)       # Every few minutes
                self.reminder_minutes.setValue(when.every_minutes)
            elif when.every_day:
                self.reminder_repeat.setCurrentIndex(1)       # Every day

        # Step 5: show the window, ready for typing.
        self.show()
        self.raise_()
        self.activateWindow()

    # ---------------- saving ----------------

    def save(self):
        # The Save button: saves the form that is showing.

        # Step 1: save it with the right function for its kind.
        kind = KINDS[self.kind_choice.currentIndex()]
        if kind == "task":
            message = self.save_task()
        elif kind == "note":
            message = self.save_note()
        else:
            message = self.save_reminder()

        # Step 2: None means a needed box was empty, so stay open.
        #         Otherwise close, and let the pet say what was saved.
        if message:
            self.hide()
            self.finished.emit(message)

    def save_task(self):
        # Adds the task. Gives back what the pet should say (None if no title).
        title = self.task_title.text().strip()
        if not title:
            return None
        time = None
        if self.task_has_time.isChecked():
            time = self.task_time.time().toString("HH:mm")
        self.planner.add(title, self.task_day.date().toPython(), time)
        return f"Added \"{title}\" to the planner."

    def save_note(self):
        # Saves changes to the chosen note, or makes a new one.
        # Gives back what the pet should say (None if there's no title).
        title = self.note_title.text().strip()
        if not title:
            return None
        note_id = self.note_choice.currentData()
        if note_id is None:
            self.notes.create(title, self.note_text.toPlainText())
        else:
            note = self.notes.get(note_id)
            note["title"] = title
            note["text"] = self.note_text.toPlainText()
            self.notes.save(note)
        return f"Saved the note \"{title}\"."

    def delete_note(self):
        # The Delete button: asks once, then deletes the chosen note.
        note_id = self.note_choice.currentData()
        if note_id is None:
            return
        title = self.note_title.text()
        answer = QMessageBox.question(self, "Delta", f"Delete the note \"{title}\"?")
        if answer == QMessageBox.StandardButton.Yes:
            self.notes.delete(note_id)
            self.hide()
            self.finished.emit(f"Deleted the note \"{title}\".")

    def save_reminder(self):
        # Saves the reminder as an alert. Gives back what the pet should say
        # (None if there's no message).

        # Step 1: a reminder needs a message.
        message = self.reminder_message.text().strip()
        if not message:
            return None

        # Step 2: pick the trigger from the Repeat box.
        repeat = self.reminder_repeat.currentIndex()
        if repeat == 0:                                    # Once
            trigger = "once"
            moment = self.reminder_when.dateTime().toPython()
            settings = {"when": moment.isoformat(timespec="minutes")}
        elif repeat == 1:                                  # Every day
            trigger = "daily"
            settings = {"time": self.reminder_when.time().toString("HH:mm")}
        else:                                              # Every few minutes
            trigger = "every"
            settings = {"minutes": self.reminder_minutes.value()}

        # Step 3: save it.
        self.alerts.save({"name": message[:40], "enabled": True, "trigger": trigger,
                          "settings": settings, "messages": [message],
                          "priority": self.reminder_priority.currentText()})
        return "Okay, reminder saved."

    def cancel(self):
        # The Cancel button (or Esc): closes without saving.
        self.hide()
        self.finished.emit("Okay, never mind.")

    # ---------------- placing and showing ----------------

    def place_beside(self, pet_rect, screen_area):
        # Moves the window to the left of the pet (or the right, if there's no room).
        self.adjustSize()
        x = pet_rect.left() - self.width() - 6
        if x < screen_area.left():
            x = pet_rect.right() + 6
        y = max(screen_area.top() + 4, min(pet_rect.top(), screen_area.bottom() - self.height()))
        self.move(x, y)

    def keyPressEvent(self, event):
        # Qt calls this when a key is pressed. Esc cancels.
        if event.key() == Qt.Key.Key_Escape:
            self.cancel()

    def showEvent(self, event):
        # Qt calls this when the window appears: tell the pet.
        self.visibility_changed.emit()

    def hideEvent(self, event):
        # Qt calls this when the window disappears: tell the pet.
        self.visibility_changed.emit()
