# =====================================================================
# dashboard/planner_page.py
# The Planner page.
# =====================================================================
#   top:     a row to add a task (title, day, time if you want one, Add)
#   middle:  Today / Upcoming / Past / All buttons and the list of tasks.
#            Tick the box to mark a task done, double-click to edit it.
#   bottom:  Delete
#
# All changes go through delta.planner. It emits changed, and this page
# redraws the list when that happens (so it updates when the pet adds a task too).
# =====================================================================

from datetime import date

from PySide6.QtCore import QDate, Qt, QTime
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QDateEdit, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QTimeEdit)

from core.timeparse import friendly_date, friendly_time
from dashboard.widgets import Page, ask_yes_no, button, row

VIEWS = ["Today", "Upcoming", "Past", "All"]


class PlannerPage(Page):
    # The Planner page: add, tick off, edit and delete tasks.

    title = "Planner"

    def build(self):
        # Makes the page's widgets.

        # Step 1: the starting state.
        self.planner = self.delta.planner
        self.editing_id = None           # the id of the task being edited (None = adding a new one)
        self.view = "Today"

        # Step 2: the row for adding a task: title, day, "at" tick box, time, Add.
        self.title_box = QLineEdit()
        self.title_box.setPlaceholderText("Add a task…")
        self.title_box.returnPressed.connect(self.save_task)
        self.day_box = QDateEdit(QDate.currentDate())
        self.day_box.setCalendarPopup(True)
        self.day_box.setDisplayFormat("ddd MMM d")
        self.has_time = QCheckBox("at")
        self.time_box = QTimeEdit(QTime(9, 0))
        self.time_box.setDisplayFormat("h:mm AP")
        self.time_box.setEnabled(False)
        self.has_time.toggled.connect(self.time_box.setEnabled)   # the time box only works when ticked
        self.add_button = button("Add", self.save_task, "Primary")
        add_row = row([self.title_box, self.day_box, self.has_time, self.time_box, self.add_button])
        add_row.setStretch(0, 1)                  # make the title box the widest
        self.content.addLayout(add_row)

        # Step 3: the Today / Upcoming / Past / All buttons, and the task list.
        self.content.addLayout(self.build_view_buttons())
        self.task_list = QListWidget()
        self.task_list.itemChanged.connect(self.on_box_ticked)
        self.task_list.itemDoubleClicked.connect(self.start_editing)
        self.content.addWidget(self.task_list, 1)

        # Step 4: the Delete button, and redraw whenever the planner changes.
        delete_button = button("Delete", self.delete_selected, "Danger")
        self.content.addLayout(row([delete_button, None]))
        self.planner.changed.connect(self.refresh)

    def build_view_buttons(self):
        # Makes the Today / Upcoming / Past / All buttons. They work like
        # tabs: only one can be pressed. Gives back the row of buttons.

        # Step 1: one button per view, each with a number.
        self.view_buttons = QButtonGroup(self)
        buttons = []
        number = 0
        for name in VIEWS:
            view_button = QPushButton(name)
            view_button.setCheckable(True)
            if name == self.view:
                view_button.setChecked(True)
            self.view_buttons.addButton(view_button, number)
            buttons.append(view_button)
            number = number + 1
        # Step 2: clicking a button shows that view (idClicked gives its number).
        self.view_buttons.idClicked.connect(self.show_view)
        buttons.append(None)
        return row(buttons)

    def show_view(self, number):
        # Shows the view with this number (0 = Today ... 3 = All).
        self.view = VIEWS[number]
        self.refresh()

    # ---------------- the list ----------------

    def refresh(self):
        # Redraws the list of tasks.

        # Step 1: stop the list's signals, so redrawing doesn't count as
        #         ticking boxes, and empty it.
        self.task_list.blockSignals(True)
        self.task_list.clear()

        # Step 2: add one line per task: "Title — day time", with a tick box.
        for task in self.planner.view(self.view):
            when = friendly_date(date.fromisoformat(task["date"]))
            if task["time"]:
                when = when + "  " + friendly_time(task["time"])
            item = QListWidgetItem(task["title"] + "    —  " + when)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            if task["done"]:
                item.setCheckState(Qt.CheckState.Checked)
            else:
                item.setCheckState(Qt.CheckState.Unchecked)
            item.setData(Qt.ItemDataRole.UserRole, task["id"])   # save the task id in the item
            self.task_list.addItem(item)

        # Step 3: turn the signals back on.
        self.task_list.blockSignals(False)

    def on_box_ticked(self, item):
        # Runs when you tick or untick a task: saves it as done or not done.
        task_id = item.data(Qt.ItemDataRole.UserRole)
        if item.checkState() == Qt.CheckState.Checked:
            self.planner.update(task_id, done=True)
        else:
            self.planner.update(task_id, done=False)

    def selected_task(self):
        # Gives back the task that is selected in the list, or None.
        item = self.task_list.currentItem()
        if item is None:
            return None
        return self.planner.tasks.find(item.data(Qt.ItemDataRole.UserRole))

    # ---------------- adding and editing ----------------

    def save_task(self):
        # Adds a new task, or saves the task you're editing.

        # Step 1: a task needs a title.
        title = self.title_box.text().strip()
        if title == "":
            return

        # Step 2: read the day, and the time (only if "at" is ticked).
        day = self.day_box.date().toPython()
        if self.has_time.isChecked():
            time = self.time_box.time().toString("HH:mm")
        else:
            time = None

        # Step 3: add a new task, or change the one being edited.
        if self.editing_id is None:
            self.planner.add(title, day, time)
        else:
            self.planner.update(self.editing_id, title=title, date=day.isoformat(), time=time)

        # Step 4: back to "adding" mode, with an empty title box.
        self.editing_id = None
        self.add_button.setText("Add")
        self.title_box.clear()

    def start_editing(self, item):
        # Runs when you double-click a task: puts it in the top row so you
        # can edit it (the Add button becomes Save).
        task = self.planner.tasks.find(item.data(Qt.ItemDataRole.UserRole))
        self.editing_id = task["id"]
        self.title_box.setText(task["title"])
        self.day_box.setDate(QDate.fromString(task["date"], "yyyy-MM-dd"))
        if task["time"] is not None:
            self.has_time.setChecked(True)
        else:
            self.has_time.setChecked(False)
        if task["time"]:
            self.time_box.setTime(QTime.fromString(task["time"], "HH:mm"))
        self.add_button.setText("Save")
        self.title_box.setFocus()

    def delete_selected(self):
        # The Delete button: asks, then deletes the selected task.
        task = self.selected_task()
        if task is None:
            return
        if ask_yes_no(self, "Delete \"" + task["title"] + "\"?"):
            self.planner.delete(task["id"])
