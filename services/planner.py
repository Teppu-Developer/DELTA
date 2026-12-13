# =====================================================================
# Planner
# The planner keeps track of your tasks.
# =====================================================================
# Tasks are saved in data/tasks.json. Each task is a dictionary like this:
#
#   { "id": 4,
#     "title": "Dentist",
#     "date": "2026-12-05",        (year-month-day)
#     "time": "15:00",             (or None if there is no time)
#     "details": "",
#     "done": false }
#
# Because the dates are written as year-month-day, sorting them as text
# also puts them in the right order.
#
# Old tasks get deleted after a few days (you can change how many in Settings).
# When something changes we emit the changed signal so the screen updates.
# =====================================================================

from datetime import date, timedelta

from PySide6.QtCore import QObject, QTimer, Signal

from core import paths
from core.matching import best_match
from core.storage import JsonList


def sort_key(task):
    # Gives back what tasks are sorted by: first the date, then tasks with
    # a time before tasks without one, then the time itself.

    # Step 1: Does this task have a time?
    if task["time"] is None:
        has_no_time = True
        time_text = ""
    else:
        has_no_time = False
        time_text = task["time"]

    # Step 2: Python sorts these three values one after another.
    return (task["date"], has_no_time, time_text)


def get_title(task):
    # Gives back a task's title (best_match needs a function like this).
    return task["title"]


class Planner(QObject):
    # Keeps the list of tasks, and changes it when asked.

    changed = Signal()        # Emitted when a task is added, edited or removed

    def __init__(self, settings):
        # Loads the tasks and starts the hourly clean-up.

        # Step 1: Set up the Qt part of this object (needed for signals).
        super().__init__()
        self.settings = settings

        # Step 2: Load the tasks from data/tasks.json.
        self.tasks = JsonList(paths.data_file("tasks.json"))

        # Step 3: Remove old tasks now...
        self.remove_old_tasks()

        # Step 4: ... And every hour, in case Delta stays open past midnight.
        self.hourly_timer = QTimer(self)
        self.hourly_timer.timeout.connect(self.remove_old_tasks)
        self.hourly_timer.start(60 * 60 * 1000)   # one hour in milliseconds

    # ---------------- changing tasks ----------------

    def add(self, title, day, time=None, details=""):
        # Adds a new task. day is a date; time is "HH:MM" or None.

        # Step 1: Build the task dictionary.
        new_task = {}
        new_task["title"] = title.strip()
        new_task["date"] = day.isoformat()
        new_task["time"] = time
        new_task["details"] = details
        new_task["done"] = False

        # Step 2: Add it to the list (this gives it an id and saves).
        task = self.tasks.add(new_task)

        # Step 3: Tell the screen something changed.
        self.changed.emit()
        return task

    def update(self, task_id, **changes):
        # Changes some parts of a task, for example update(4, done=True).
        # (**changes collects all the name=value pairs into a dictionary.)

        # Step 1: Find the task. Stop if it doesn't exist.
        task = self.tasks.find(task_id)
        if task is None:
            return None

        # Step 2: Copy each change into the task.
        for key in changes:
            task[key] = changes[key]

        # Step 3: Save, and tell the screen something changed.
        self.tasks.save()
        self.changed.emit()
        return task

    def delete(self, task_id):
        # Deletes a task, and tells the screen something changed.
        self.tasks.remove(task_id)
        self.changed.emit()

    def remove_old_tasks(self):
        # Deletes tasks older than the "keep past tasks" setting.

        # Step 1: Work out the oldest date we still keep.
        keep_days = int(self.settings.get("general.keep_past_days", 3))
        oldest_day = date.today() - timedelta(days=keep_days)
        oldest_allowed = oldest_day.isoformat()

        # Step 2: Keep only the tasks on or after that date.
        count_before = len(self.tasks.items)
        tasks_to_keep = []
        for task in self.tasks.items:
            if task["date"] >= oldest_allowed:
                tasks_to_keep.append(task)
        self.tasks.items = tasks_to_keep

        # Step 3: Only save if something was actually removed.
        if len(self.tasks.items) != count_before:
            self.tasks.save()
            self.changed.emit()

    # ---------------- looking tasks up ----------------

    def on_day(self, day):
        # Gives back all the tasks on one day, sorted by time.

        # Step 1: Collect the tasks with that date.
        day_text = day.isoformat()
        found = []
        for task in self.tasks.items:
            if task["date"] == day_text:
                found.append(task)

        # Step 2: Put them in order.
        found.sort(key=sort_key)
        return found

    def view(self, which):
        # Gives back the tasks for one of the planner's buttons:
        # "Today", "Upcoming", "Past" or "All".

        # Step 1: Today's date as text, to compare with each task's date.
        today = date.today().isoformat()

        # Step 2: Collect the tasks that belong in this view.
        found = []
        for task in self.tasks.items:
            if which == "Today":
                if task["date"] == today:
                    found.append(task)
            elif which == "Upcoming":
                if task["date"] > today:
                    found.append(task)
            elif which == "Past":
                if task["date"] < today:
                    found.append(task)
            else:
                found.append(task)

        # Step 3: Put them in order.
        found.sort(key=sort_key)
        return found

    def today_progress(self):
        # Gives back two numbers: how many tasks today, and how many are done.

        # Step 1: Get today's tasks.
        todays_tasks = self.on_day(date.today())

        # Step 2: Count the finished ones.
        done_count = 0
        for task in todays_tasks:
            if task["done"]:
                done_count = done_count + 1
        return len(todays_tasks), done_count

    def find_order(self, task):
        # Gives back what tasks are sorted by before searching, so the most
        # likely ones come first: not done before done, then today, then
        # upcoming, then past.
        today = date.today().isoformat()
        if task["date"] == today:
            when = 0
        elif task["date"] > today:
            when = 1
        else:
            when = 2
        return (task["done"], when, task["date"])

    def find(self, words):
        # Gives back the task whose title is closest to `words` (or None).
        # Small typos still work because of core/matching.py.

        # Step 1: Put the most likely tasks first (ties go to the first one).
        in_order = list(self.tasks.items)
        in_order.sort(key=self.find_order)

        # Step 2: Find the best match.
        return best_match(words, in_order, get_title)
