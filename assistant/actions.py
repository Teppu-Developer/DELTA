# =====================================================================
# assistant/actions.py  -  the list of things Delta can DO
# =====================================================================
# Whether a request is understood by the built-in rules (rules.py) or by
# an AI model (ai.py), it always ends up here as:
#
#     actions.run("add_task", {"title": "Dentist", "when": "tomorrow 3pm"})
#
# Every action returns a Reply: the text the pet will say, the pet's mood
# while saying it, and sometimes a DRAFT. A draft means "I couldn't finish
# this by myself": the pet opens a small Quick Add window next to itself,
# filled in with what Delta understood, so you can fix it and press Save.
#
# TO ADD A NEW ACTION
#   1. Write a method here called do_<name>(self, args) that returns a Reply.
#   2. Add a line for it to ACTION_LIST (the AI model reads this list).
#   3. Optionally teach rules.py a sentence that leads to it.
# =====================================================================

from datetime import date, datetime

from core.background import run_in_background
from core.timeparse import When, find_when, friendly_date, friendly_minutes, friendly_time
from services import files
from services.alerts import PRIORITIES

# name: (what it does, {argument: hint}). Shown to the AI model.
ACTION_LIST = {
    "add_task":      ("Add a task to the planner", {"title": "what", "when": "day and/or time"}),
    "complete_task": ("Mark a planner task as done", {"title": "part of its title"}),
    "delete_task":   ("Remove a planner task", {"title": "part of its title"}),
    "list_tasks":    ("Say what is on the planner", {"when": "which day, default today"}),
    "add_note":      ("Save a note", {"title": "short title", "text": "the note"}),
    "add_to_note":   ("Add text to an existing note", {"title": "which note", "text": "what to add"}),
    "find_notes":    ("List notes, or look for notes containing some words",
                      {"words": "optional words to look for"}),
    "open_note":     ("Open an existing note to read or edit it", {"title": "which note"}),
    "delete_note":   ("Delete an existing note (Delta asks you to confirm)",
                      {"title": "which note"}),
    "add_reminder":  ("Set a reminder", {"message": "what to say",
                      "when": "'in 20 minutes', 'at 5pm', 'every day at 9am', 'every 30 minutes'",
                      "priority": "optional: " + ", ".join(PRIORITIES)}),
    "list_alerts":   ("List all alerts", {}),
    "switch_alert":  ("Turn an alert on or off", {"name": "alert name", "on": "true or false"}),
    "delete_alert":  ("Delete an alert", {"name": "alert name"}),
    "recent_files":  ("List recently opened files", {}),
    "find_files":    ("Search for files", {"words": "part of the name", "type": "e.g. pdf, pictures"}),
    "remember":      ("Remember a fact about the user", {"fact": "the fact"}),
    "forget":        ("Forget remembered facts", {"words": "what to forget"}),
    "list_memory":   ("Say what you remember", {}),
    "status":        ("Report CPU temperature and today's progress", {}),
    "help":          ("Explain what Delta can do", {}),
}

HELP_TEXT = ("Try things like:\n"
             "• add dentist tomorrow at 3pm\n• what's on today?\n• mark dentist done\n"
             "• remind me in 20 minutes to stretch\n• note: ideas for the garden\n"
             "• open my groceries note\n• delete my groceries note\n"
             "• find pdf files about taxes\n• remember that I like mornings\n"
             "Right-click me for the dashboard.")


class Reply:
    # What an action reports back to the pet.

    def __init__(self, text, mood="talking", draft=None, confirm=None):
        # Stores the answer's parts.
        self.text = text          # what the pet says
        self.mood = mood          # happy | talking | confused (the pet's pose)
        self.draft = draft        # if set, the Quick Add window opens with it
        self.confirm = confirm    # if set, (action, args) to run only if you say "yes" next


def bullet_list(lines, most=6):
    # Gives back a short bulleted list for the speech bubble. Only the
    # first `most` lines are shown, so the bubble stays small.

    # Step 1: a bullet in front of each of the first few lines.
    text_lines = []
    for line in lines[:most]:
        text_lines.append("• " + line)
    text = "\n".join(text_lines)

    # Step 2: say how many more there are, if any were left out.
    if len(lines) > most:
        text = text + f"\n…and {len(lines) - most} more in the dashboard."
    return text


def capitalize(text):
    # Gives back the text with a capital first letter: 'dentist' -> 'Dentist'.
    return text[:1].upper() + text[1:]


def read_when(args):
    # Gives back the "when" argument as a When object. The built-in rules
    # pass a ready-made When; an AI model passes words like "tomorrow at 3pm".
    value = args.get("when")
    if isinstance(value, When):
        return value
    if value is None:
        value = ""
    return find_when(str(value))


def get_text(args, key):
    # Gives back one argument as tidy text ("" if it's missing).
    value = args.get(key)
    if value is None:
        return ""
    return str(value).strip()


class Actions:
    # Does the things Delta can do. Each do_<name> method is one action.

    def __init__(self, settings, planner, notes, alerts, monitor, memory):
        # Remembers the parts of Delta the actions work with.
        self.settings = settings
        self.planner = planner
        self.notes = notes
        self.alerts = alerts
        self.monitor = monitor
        self.memory = memory        # a JsonList of {"id", "fact"}
        # For answers that arrive later (e.g. a file search). The brain
        # sets this to its own reply() function.
        self.say_later = print

    def run(self, name, args):
        # Runs the action called `name` and gives back its Reply.

        # Step 1: find the method called do_<name> (e.g. do_add_task).
        method = getattr(self, "do_" + name, None)
        if method is None:
            return Reply("I don't know how to do that yet.", "confused")

        # Step 2: run it. If it has a bug, say so instead of crashing the pet.
        if args is None:
            args = {}
        try:
            return method(args)
        except Exception as problem:
            return Reply(f"Something went wrong doing that ({problem}).", "confused")

    def needs_help(self, kind, text):
        # Used when a sentence is clearly about a task, note or reminder but
        # couldn't be fully understood: opens the Quick Add window with the
        # sentence filled in, so you can fix it.
        when = find_when(text)
        draft = {"kind": kind, "title": when.rest, "text": "", "when": when}
        return Reply("I couldn't work all of that out. Check it over and press Save.",
                     "confused", draft)

    # ---------------- planner ----------------

    def do_add_task(self, args):
        # Adds a task to the planner.

        # Step 1: read the day/time and the title.
        when = read_when(args)
        title = get_text(args, "title")
        if title == "":
            title = when.rest
        title = capitalize(title.strip())

        # Step 2: no title, or a repeating task (the planner can't repeat):
        #         open the Quick Add window so you can finish it.
        if title == "":
            return Reply("What should I call it?", "confused",
                         {"kind": "task", "title": title, "when": when})
        if when.every_minutes or when.every_day:
            return Reply("The planner can't repeat tasks, so I set up the first one.",
                         "confused", {"kind": "task", "title": title, "when": when})

        # Step 3: no day means today. Save the time as "HH:MM" (or None).
        day = when.day
        if day is None:
            day = date.today()
        time = None
        if when.time:
            time = when.time.strftime("%H:%M")

        # Step 4: add it, and say when it's for.
        self.planner.add(title, day, time)
        spoken = friendly_date(day)
        if time:
            spoken = spoken + " at " + friendly_time(time)
        return Reply(f"Added \"{title}\" for {spoken}.", "happy")

    def do_complete_task(self, args):
        # Marks a task as done.
        task = self.planner.find(get_text(args, "title"))
        if task is None:
            return Reply("I couldn't find that task.", "confused")
        self.planner.update(task["id"], done=True)
        return Reply(f"Nice! \"{task['title']}\" is done.", "happy")

    def do_delete_task(self, args):
        # Removes a task from the planner.
        task = self.planner.find(get_text(args, "title"))
        if task is None:
            return Reply("I couldn't find that task.", "confused")
        self.planner.delete(task["id"])
        return Reply(f"Removed \"{task['title']}\".", "happy")

    def do_list_tasks(self, args):
        # Says what's on the planner for a day (today if no day was given).

        # Step 1: which day, and its tasks.
        day = read_when(args).day
        if day is None:
            day = date.today()
        tasks = self.planner.on_day(day)
        if len(tasks) == 0:
            return Reply(f"Nothing on the planner for {friendly_date(day)}.")

        # Step 2: one line per task: a tick if done, the title, and the time.
        lines = []
        for task in tasks:
            line = task["title"]
            if task["done"]:
                line = "✓ " + line
            if task["time"]:
                line = line + " (" + friendly_time(task["time"]) + ")"
            lines.append(line)
        return Reply(f"For {friendly_date(day)}:\n" + bullet_list(lines))

    # ---------------- notes ----------------

    def do_add_note(self, args):
        # Saves a new note.

        # Step 1: read the title and text. No title? Use the first few words.
        title = get_text(args, "title")
        text = get_text(args, "text")
        if title == "":
            title = " ".join(text.split()[:6])
        title = capitalize(title)

        # Step 2: nothing at all to save: open the Quick Add window.
        if text == "" and title == "":
            return Reply("What should the note say?", "confused",
                         {"kind": "note", "title": "", "text": ""})

        # Step 3: save it.
        self.notes.create(title, text)
        return Reply(f"Saved the note \"{title}\".", "happy")

    def do_open_note(self, args):
        # Shows a note in the bubble AND opens it in the Quick Add window,
        # where it can be edited or deleted.

        # Step 1: find the note.
        note = self.notes.find_by_title(get_text(args, "title"))
        if note is None:
            return self.no_such_note(args)

        # Step 2: a short preview for the bubble.
        preview = note["text"].strip()
        if preview == "":
            preview = "(this note is empty)"
        if len(preview) > 300:
            preview = preview[:300] + "…"

        # Step 3: the draft makes the pet open the note in Quick Add.
        return Reply(f"{note['title']}:\n{preview}", "talking",
                     {"kind": "note", "note_id": note["id"]})

    def do_delete_note(self, args):
        # Deletes a note, but asks first. The brain runs this again with
        # confirmed=True after you say "yes".

        # Step 1: find the note.
        note = self.notes.find_by_title(get_text(args, "title"))
        if note is None:
            return self.no_such_note(args)

        # Step 2: not confirmed yet: ask.
        if not args.get("confirmed"):
            return Reply(f"Delete the note \"{note['title']}\"? Say yes to delete it.",
                         "talking", confirm=("delete_note", {"title": note["title"]}))

        # Step 3: confirmed: delete it.
        self.notes.delete(note["id"])
        return Reply(f"Deleted the note \"{note['title']}\".", "happy")

    def no_such_note(self, args):
        # The answer when a note can't be found: lists the notes there are.
        titles = []
        for note in self.notes.all():
            titles.append(note["title"])
        if len(titles) == 0:
            return Reply("You don't have any notes yet.", "confused")
        return Reply(f"I couldn't find a note like \"{get_text(args, 'title')}\". "
                     "Your notes:\n" + bullet_list(titles), "confused")

    def do_add_to_note(self, args):
        # Adds text to the end of an existing note.
        note = self.notes.find_by_title(get_text(args, "title"))
        if note is None:
            return self.no_such_note(args)
        self.notes.append(note["id"], get_text(args, "text"))
        return Reply(f"Added that to \"{note['title']}\".", "happy")

    def do_find_notes(self, args):
        # Lists the notes (or only the ones containing some words).

        # Step 1: search for the words, or take every note if there are none.
        words = get_text(args, "words")
        if words:
            found = self.notes.search(words)
        else:
            found = self.notes.all()
        if len(found) == 0:
            return Reply("I don't have any notes like that.")

        # Step 2: list their titles.
        titles = []
        for note in found:
            titles.append(note["title"])
        return Reply("Your notes:\n" + bullet_list(titles)
                     + "\nSay \"open\" and a title to read one.")

    # ---------------- alerts ----------------

    def do_add_reminder(self, args):
        # Sets up a reminder (an alert) from a message and a time.

        # Step 1: read the time, the message and the priority.
        when = read_when(args)
        message = get_text(args, "message")
        if message == "":
            message = when.rest
        message = capitalize(message.strip())
        priority = args.get("priority")
        if priority not in PRIORITIES:
            priority = "normal"

        # Step 2: start the alert.
        alert = {"name": message[:40], "enabled": True, "priority": priority,
                 "messages": [message]}

        # Step 3: pick the trigger from the kind of time that was given.
        moment = when.moment(datetime.now())
        if when.every_minutes:                         # every 30 minutes
            alert["trigger"] = "every"
            alert["settings"] = {"minutes": when.every_minutes}
            spoken = "every " + friendly_minutes(when.every_minutes)
        elif when.every_day and when.time:             # every day at 9am
            alert["trigger"] = "daily"
            alert["settings"] = {"time": when.time.strftime("%H:%M")}
            spoken = "every day at " + friendly_time(when.time)
        elif moment and message:                       # in 20 minutes / at 5pm
            alert["trigger"] = "once"
            alert["settings"] = {"when": moment.isoformat(timespec="minutes")}
            spoken = friendly_date(moment.date()) + " at " + friendly_time(moment.time())
        else:
            # Step 4: the message or the time is missing: let you finish it.
            return Reply("I need a little help with that reminder.", "confused",
                         {"kind": "reminder", "title": message, "when": when})

        # Step 5: save it.
        self.alerts.save(alert)
        return Reply(f"Okay, I'll remind you {spoken}: \"{message}\".", "happy")

    def do_list_alerts(self, args):
        # Lists every alert and whether it's on or off.
        lines = []
        for alert in self.alerts.alerts.items:
            if alert["enabled"]:
                lines.append(alert["name"] + " (on)")
            else:
                lines.append(alert["name"] + " (off)")
        if len(lines) == 0:
            return Reply("There are no alerts.")
        return Reply("Alerts:\n" + bullet_list(lines))

    def do_switch_alert(self, args):
        # Turns an alert on or off.

        # Step 1: find the alert.
        alert = self.alerts.find(get_text(args, "name"))
        if alert is None:
            return Reply("I couldn't find that alert.", "confused")

        # Step 2: "on" may come as True, "true", "on", "yes" or "1".
        on = str(args.get("on", True)).lower() in ("true", "1", "on", "yes")

        # Step 3: switch it.
        self.alerts.set_enabled(alert["id"], on)
        if on:
            return Reply(f"\"{alert['name']}\" is now on.", "happy")
        return Reply(f"\"{alert['name']}\" is now off.", "happy")

    def do_delete_alert(self, args):
        # Deletes an alert.
        alert = self.alerts.find(get_text(args, "name"))
        if alert is None:
            return Reply("I couldn't find that alert.", "confused")
        self.alerts.delete(alert["id"])
        return Reply(f"Deleted the alert \"{alert['name']}\".", "happy")

    # ---------------- files ----------------

    def do_recent_files(self, args):
        # Lists the files you opened most recently.
        count = int(self.settings.get("files.recent_count", 10))
        recent = files.recent_files(count)
        if len(recent) == 0:
            return Reply("I can't see any recently opened files.")
        names = []
        for file in recent:
            names.append(file["name"])
        return Reply("Recently opened:\n" + bullet_list(names))

    def do_find_files(self, args):
        # Searches the search folders for files. Searching is slow, so the
        # pet says "Searching…" now and gives the answer later.

        # Step 1: there must be folders to search.
        folders = self.settings.get("files.search_folders", [])
        if len(folders) == 0:
            return Reply("Add some folders on the Files page first, then I can search them.")

        # Step 2: what to look for.
        words = get_text(args, "words")
        type_word = get_text(args, "type")
        if type_word == "":
            type_word = "any"

        # Step 3: what to do when the search is finished.
        def when_done(found, error):
            # Runs when the search ends: the pet gives the answer.
            if error or not found:
                self.say_later(Reply("I didn't find any files like that."))
                return
            names = []
            for file in found:
                names.append(file["name"])
            self.say_later(Reply(f"Found {len(found)}:\n" + bullet_list(names)))

        # Step 4: start the search on a worker thread, and answer straight away.
        run_in_background(lambda: files.search_files(folders, words, type_word), when_done)
        return Reply("Searching…")

    # ---------------- memory ----------------

    def do_remember(self, args):
        # Saves a fact about you.
        self.memory.add({"fact": get_text(args, "fact")})
        return Reply("Got it, I'll remember that.", "happy")

    def do_forget(self, args):
        # Forgets every remembered fact that contains some words.

        # Step 1: find the facts with the words in them.
        words = get_text(args, "words").lower()
        doomed = []
        if words:
            for item in self.memory.items:
                if words in item["fact"].lower():
                    doomed.append(item)

        # Step 2: remove them.
        for item in doomed:
            self.memory.remove(item["id"])
        if len(doomed) == 0:
            return Reply("I don't remember anything like that.")
        return Reply(f"Forgotten ({len(doomed)}).")

    def do_list_memory(self, args):
        # Says every fact Delta remembers.
        facts = []
        for item in self.memory.items:
            facts.append(item["fact"])
        if len(facts) == 0:
            return Reply("Nothing in particular yet.")
        return Reply("I remember:\n" + bullet_list(facts))

    # ---------------- status, help ----------------

    def do_status(self, args):
        # Reports the CPU temperature and today's planner progress.

        # Step 1: the CPU temperature (some PCs don't report it).
        temp = self.monitor.cpu_temp
        if temp is None:
            cpu = "unknown on this PC"
        else:
            cpu = f"{temp:.0f}°C"

        # Step 2: today's tasks: done, left, and the percent done.
        total, done = self.planner.today_progress()
        left = total - done
        if total > 0:
            percent = round(done * 100 / total)
        else:
            percent = 0
        return Reply(f"CPU temperature: {cpu}\n"
                     f"Today's planner: {done} done, {left} left ({percent}% done)")

    def do_help(self, args):
        # Lists some things you can type.
        return Reply(HELP_TEXT)
