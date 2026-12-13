# =====================================================================
# Alerts
# This file decides WHEN an alert should go off.
# (The pet decides HOW to show it, see pet/pet_controller.py.)
# =====================================================================
# Alerts are saved in data/alerts.json. Each one looks like this:
#
#   { "id": 3,
#     "name": "Drink water",
#     "enabled": true,
#     "priority": "normal",            trivial, low, normal, high or critical
#     "trigger": "after_start",        which rule to use (see TRIGGERS)
#     "settings": {"minutes": 120},    numbers the rule needs
#     "messages": ["Water break!"],    one of these gets picked at random
#     "last_fired": "2026-12-11T14:00:00" }
#
# Every few seconds the AlertChecker gets some facts (the time, how long
# you've been idle, the CPU temperature...) and checks every alert's rule.
# If the rule says yes, it emits the fired signal and the pet shows it.
#
# The 5 standard alerts are normal alerts too, so you can edit or delete them.
# =====================================================================

import random
from datetime import datetime, timedelta

from PySide6.QtCore import QObject, QTimer, Signal

from core import paths
from core.matching import best_match
from core.storage import JsonList

PRIORITIES = ["trivial", "low", "normal", "high", "critical"]

# All the kinds of trigger and the settings they need.
# Each setting is (key, label in the editor, kind of input, default value).
TRIGGERS = {
    "once":        {"label": "Once, at a date and time",
                    "fields": [("when", "Date and time", "datetime", "")]},
    "daily":       {"label": "Every day at a time",
                    "fields": [("time", "Time", "time", "09:00")]},
    "every":       {"label": "Every so many minutes",
                    "fields": [("minutes", "Every (minutes)", "number", 60)]},
    "after_start": {"label": "Some minutes after Delta starts (once a day)",
                    "fields": [("minutes", "Minutes after start", "number", 30)]},
    "no_break":    {"label": "Working too long without a break",
                    "fields": [("work_minutes", "Minutes of work", "number", 60),
                               ("break_minutes", "A break lasts (minutes)", "number", 10)]},
    "cpu_hot":     {"label": "CPU temperature too high",
                    "fields": [("degrees", "Above (°C)", "number", 85)]},
    "planner":     {"label": "Planner behind at a time of day",
                    "fields": [("time", "Check at", "time", "14:00"),
                               ("percent", "If more than this % is unfinished", "number", 50)]},
}

# The 5 alerts that get added the first time Delta runs.
STANDARD_ALERTS = [
    {"name": "Take a break", "priority": "normal", "trigger": "no_break",
     "settings": {"work_minutes": 60, "break_minutes": 10},
     "messages": ["You've been going for {minutes} minutes. Step away for ten?"]},
    {"name": "CPU running hot", "priority": "critical", "trigger": "cpu_hot",
     "settings": {"degrees": 85},
     "messages": ["Your CPU is at {temp}°C! Close something heavy or check the fans!"]},
    {"name": "Drink water", "priority": "normal", "trigger": "after_start",
     "settings": {"minutes": 120},
     "messages": ["Water break! Go grab a glass."]},
    {"name": "Stay on task", "priority": "normal", "trigger": "planner",
     "settings": {"time": "14:00", "percent": 50},
     "messages": ["{remaining} of today's {total} tasks are still open. Pick one!"]},
    {"name": "Positive message", "priority": "trivial", "trigger": "after_start",
     "settings": {"minutes": 30},
     "messages": ["You're doing better than you think you are.",
                  "Small steps still move you forward.",
                  "You showed up today. That counts for a lot."]},
]


def describe(alert):
    # Gives back a short description of when an alert goes off,
    # like "every day at 09:00" (shown in the Alerts page list).
    s = alert["settings"]
    trigger = alert["trigger"]
    if trigger == "once":
        return "once, " + s.get("when", "").replace("T", " at ")[:19]
    if trigger == "daily":
        return "every day at " + str(s["time"])
    if trigger == "every":
        return "every " + str(s["minutes"]) + " min"
    if trigger == "after_start":
        return str(s["minutes"]) + " min after Delta starts"
    if trigger == "no_break":
        return "after " + str(s["work_minutes"]) + " min without a break"
    if trigger == "cpu_hot":
        return "CPU above " + str(s["degrees"]) + "°C"
    if trigger == "planner":
        return "at " + str(s["time"]) + " if over " + str(s["percent"]) + "% unfinished"
    return trigger


def time_today(now, hhmm):
    # Gives back today's date at a clock time like "14:00".
    parts = hhmm.split(":")
    hour = int(parts[0])
    minute = int(parts[1])
    return now.replace(hour=hour, minute=minute, second=0, microsecond=0)


def fired_today(alert, now):
    # Gives back True if the alert already went off today.

    # Step 1: an alert that never went off hasn't gone off today.
    last = alert.get("last_fired")
    if not last:
        return False

    # Step 2: the first 10 letters of the saved time are the date
    #         ("2026-12-11T14:00:00" -> "2026-12-11"). Is it today?
    return last[:10] == now.date().isoformat()


# ---------------------------------------------------------------------
# The rules. Each one gives back True if the alert should go off now.
#   alert   the alert dictionary
#   memory  a dictionary the alert can use to remember things while Delta runs
#   facts   the facts about right now (see gather_facts)
# ---------------------------------------------------------------------

def rule_once(alert, memory, facts):
    # "Once, at a date and time": goes off one time, when that time comes.

    # Step 1: not if it already went off, or has no time set.
    if alert.get("last_fired"):
        return False
    if not alert["settings"].get("when"):
        return False

    # Step 2: go off once the time has come, but not if we missed it by
    #         more than a day (Delta might have been closed).
    when = datetime.fromisoformat(alert["settings"]["when"])
    latest = when + timedelta(hours=24)
    return when <= facts["now"] <= latest


def rule_daily(alert, memory, facts):
    # "Every day at a time": goes off once a day at that time.

    # Step 1: today's alert time, and how late it may still go off.
    target = time_today(facts["now"], alert["settings"]["time"])
    latest = target + facts["late_limit"]

    # Step 2: it's time (and not too late), and it hasn't gone off today.
    if target <= facts["now"] <= latest:
        if not fired_today(alert, facts["now"]):
            return True
    return False


def rule_every(alert, memory, facts):
    # "Every so many minutes": goes off again and again.

    # Step 1: when did it last go off? (Never: count from when Delta started.)
    if "last" in memory:
        last = memory["last"]
    else:
        last = facts["started"]

    # Step 2: have enough minutes gone by since then?
    minutes = float(alert["settings"]["minutes"])
    return facts["now"] - last >= timedelta(minutes=minutes)


def rule_after_start(alert, memory, facts):
    # "Some minutes after Delta starts": goes off once a day, that long after start.

    # Step 1: how long has Delta been running?
    waited = facts["now"] - facts["started"]

    # Step 2: long enough, and it hasn't gone off today?
    minutes = float(alert["settings"]["minutes"])
    if waited >= timedelta(minutes=minutes):
        if not fired_today(alert, facts["now"]):
            return True
    return False


def rule_no_break(alert, memory, facts):
    # "Working too long without a break": goes off after working for some
    # minutes without stopping for a break.

    # Step 1: if you've been idle long enough, that's a break. Reset.
    break_seconds = float(alert["settings"]["break_minutes"]) * 60
    if facts["idle_seconds"] >= break_seconds:
        memory["work_started"] = None
        return False

    # Step 2: if we weren't counting, you just started working again.
    if memory.get("work_started") is None:
        memory["work_started"] = facts["now"]

    # Step 3: how long have you worked? (saved so the message can say it)
    worked = facts["now"] - memory["work_started"]
    memory["minutes"] = int(worked.total_seconds() // 60)

    # Step 4: too long?
    work_minutes = float(alert["settings"]["work_minutes"])
    return worked >= timedelta(minutes=work_minutes)


def rule_cpu_hot(alert, memory, facts):
    # "CPU temperature too high": goes off when the CPU is too hot, but
    # at most once every 5 minutes.

    # Step 1: no reading, or not hot enough, means no alert.
    temp = facts["cpu_temp"]
    if temp is None:
        return False
    if temp < float(alert["settings"]["degrees"]):
        return False

    # Step 2: it's hot. Go off if it never has, or if 5 minutes have passed.
    last = memory.get("last")
    if last is None:
        return True
    return facts["now"] - last >= timedelta(minutes=5)


def rule_planner(alert, memory, facts):
    # "Planner behind at a time of day": at that time, goes off if too
    # much of today's planner is still unfinished.

    # Step 1: only at the chosen time, once a day (the daily rule does this).
    if not rule_daily(alert, memory, facts):
        return False

    # Step 2: no tasks today means nothing to be behind on.
    if facts["today_total"] == 0:
        return False

    # Step 3: what percent of today's tasks are unfinished?
    unfinished = facts["today_total"] - facts["today_done"]
    percent_unfinished = unfinished * 100 / facts["today_total"]
    return percent_unfinished > float(alert["settings"]["percent"])


# Which rule function goes with which trigger.
RULES = {"once": rule_once, "daily": rule_daily, "every": rule_every,
         "after_start": rule_after_start, "no_break": rule_no_break,
         "cpu_hot": rule_cpu_hot, "planner": rule_planner}


def get_name(alert):
    # Gives back an alert's name (best_match needs a function like this).
    return alert["name"]


# ---------------------------------------------------------------------
# The checker
# ---------------------------------------------------------------------

class AlertChecker(QObject):
    # Keeps the list of alerts and checks them every few seconds.

    # emitted with {"alert": ..., "message": ..., "priority": ...}
    fired = Signal(object)
    changed = Signal()        # emitted when the alerts list is edited

    def __init__(self, settings, planner, monitor):
        # Loads the alerts and sets up the checking timer.

        # Step 1: set up the Qt part of this object, and remember helpers.
        super().__init__()
        self.settings = settings
        self.planner = planner
        self.monitor = monitor
        self.started = datetime.now()
        self.memories = {}                   # alert id -> that alert's memory

        # Step 2: no alerts file yet means this is the first time Delta runs.
        first_run = not paths.data_file("alerts.json").exists()

        # Step 3: load the alerts (and add the standard ones the first time).
        self.alerts = JsonList(paths.data_file("alerts.json"))
        if first_run:
            self.add_standard_alerts()

        # Step 4: the timer that checks the alerts.
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_all)

        # Step 5: notice when the check timer setting is changed.
        settings.changed.connect(self.on_setting_changed)

    def start(self):
        # Starts checking the alerts every few seconds.
        seconds = int(self.settings.get("timers.alert_check_seconds", 5))
        self.timer.start(seconds * 1000)

    def on_setting_changed(self, key, value):
        # Runs after any setting changes. If it was the check timer, use the new time.
        if key == "timers.alert_check_seconds":
            self.timer.setInterval(int(value) * 1000)

    # ---------------- editing (the dashboard and the pet use these) ----------------

    def add_standard_alerts(self):
        # Adds the 5 standard alerts. If one with the same name is already
        # there, it gets put back to how it first was instead.
        for standard in STANDARD_ALERTS:
            # Step 1: make a fresh copy (so STANDARD_ALERTS itself never changes).
            fresh = dict(standard)
            fresh["enabled"] = True
            fresh["last_fired"] = None

            # Step 2: is there already an alert with this name?
            existing = None
            for alert in self.alerts.items:
                if alert["name"] == standard["name"]:
                    existing = alert
                    break

            # Step 3: reset that one, or add a new one.
            if existing is not None:
                existing.update(fresh)
            else:
                self.alerts.add(fresh)

        # Step 4: save, and tell the screen.
        self.alerts.save()
        self.changed.emit()

    def save(self, alert):
        # Saves an alert from the editor. (A new alert has no id yet.)

        # Step 1: a new alert has never gone off.
        if "last_fired" not in alert:
            alert["last_fired"] = None

        # Step 2: add it if it's new, or copy the changes onto the old one.
        if alert.get("id") is None:
            self.alerts.add(alert)
        else:
            old = self.alerts.find(alert["id"])
            old.update(alert)
            self.alerts.save()

        # Step 3: forget what the alert remembered, so it starts fresh.
        if alert["id"] in self.memories:
            del self.memories[alert["id"]]

        # Step 4: tell the screen.
        self.changed.emit()
        return alert

    def delete(self, alert_id):
        # Deletes an alert, and tells the screen.
        self.alerts.remove(alert_id)
        self.changed.emit()

    def set_enabled(self, alert_id, on):
        # Turns an alert on or off, saves, and tells the screen.
        alert = self.alerts.find(alert_id)
        alert["enabled"] = on
        self.alerts.save()
        self.changed.emit()

    def find(self, words):
        # Gives back the alert whose name is closest to `words` (or None).
        return best_match(words, self.alerts.items, get_name)

    # ---------------- checking ----------------

    def gather_facts(self):
        # Gives back everything the rules might need to know about right now.
        total, done = self.planner.today_progress()
        late = float(self.settings.get("timers.late_alert_minutes", 60))
        facts = {}
        facts["now"] = datetime.now()
        facts["started"] = self.started
        facts["idle_seconds"] = self.monitor.idle_seconds()
        facts["cpu_temp"] = self.monitor.cpu_temp
        facts["today_total"] = total
        facts["today_done"] = done
        facts["late_limit"] = timedelta(minutes=late)
        return facts

    def check_all(self):
        # Runs every few seconds: fires every alert whose rule says yes.

        # Step 1: do nothing if alerts are switched off in Settings.
        if not self.settings.get("pet.deliver_alerts", True):
            return

        # Step 2: get the facts once for all the alerts.
        facts = self.gather_facts()

        # Step 3: check each alert. (We loop over a copy of the list in
        #         case an alert gets changed while we're looping.)
        for alert in list(self.alerts.items):
            # Step 3a: skip alerts that are off or have an unknown trigger.
            if not alert["enabled"]:
                continue
            if alert["trigger"] not in RULES:
                continue

            # Step 3b: get this alert's memory (empty the first time).
            if alert["id"] not in self.memories:
                self.memories[alert["id"]] = {}
            memory = self.memories[alert["id"]]

            # Step 3c: ask its rule, and fire it if the rule says yes.
            rule = RULES[alert["trigger"]]
            if rule(alert, memory, facts):
                self.fire(alert, memory, facts)

    def fire(self, alert, memory, facts):
        # Saves that the alert went off, and sends it to the pet.

        # Step 1: remember when it went off.
        memory["last"] = facts["now"]
        memory["work_started"] = facts["now"]    # for no_break: start counting again
        alert["last_fired"] = facts["now"].isoformat(timespec="seconds")

        # Step 2: one-time alerts switch themselves off.
        if alert["trigger"] == "once":
            alert["enabled"] = False
            self.changed.emit()
        self.alerts.save()

        # Step 3: send the alert to the pet through the fired signal.
        event = {}
        event["alert"] = alert
        event["message"] = self.make_message(alert, memory, facts)
        event["priority"] = alert["priority"]
        self.fired.emit(event)

    def make_message(self, alert, memory, facts):
        # Gives back the alert's message, with {temp}, {minutes},
        # {remaining}, {total} and {name} filled in.

        # Step 1: pick one of the alert's messages at random (or use its name).
        if alert["messages"]:
            message = random.choice(alert["messages"])
        else:
            message = alert["name"]

        # Step 2: work out the values that can go in the message.
        temp = facts["cpu_temp"]
        if temp is None:
            temp = 0
        name = self.settings.get("general.user_name")
        if not name:
            name = "friend"
        values = {}
        values["temp"] = str(round(temp))
        values["minutes"] = memory.get("minutes", "")
        values["total"] = facts["today_total"]
        values["remaining"] = facts["today_total"] - facts["today_done"]
        values["name"] = name

        # Step 3: swap each {key} in the message for its value.
        for key in values:
            message = message.replace("{" + key + "}", str(values[key]))
        return message

    def test(self, alert):
        # Shows an alert right away (the Test button on the Alerts page).
        facts = self.gather_facts()
        event = {}
        event["alert"] = alert
        event["message"] = self.make_message(alert, {}, facts)
        event["priority"] = alert["priority"]
        self.fired.emit(event)
