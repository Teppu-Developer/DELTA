# =====================================================================
# assistant/rules.py  -  understanding sentences WITHOUT an AI model
# =====================================================================
# understand(sentence) looks at what you typed and returns:
#     ("add_task", {"title": "Dentist", "when": <When>})    an action to run
#     ("say", {"text": "Hi!"})                              just a reply
#     None                                                  not understood
#
# It works by trying a list of small "recognizer" functions, one per
# topic, in order. Each uses regular expressions (search patterns, see the
# top of core/timeparse.py) to spot its kind of sentence. The first one
# that recognizes the sentence wins.
#
# guess_kind() is the last resort: when nothing matched, it only checks
# whether the sentence was ABOUT a task, a note or a reminder, so the pet
# can open the Quick Add window instead of just saying "huh?".
# =====================================================================

import re
from datetime import datetime

from core.timeparse import find_when

I = re.IGNORECASE      # "upper or lower case doesn't matter"

# Polite or filler words at the start of a sentence that we can ignore:
# "hey delta, could you please ...", "I want you to ...", "I'd like to ..."
POLITE_START = re.compile(
    r"^((hey|hi|ok|okay|so|um|uh|yo)[,!]?\s+)?(delta[,:!]?\s+)?(please\s+)?"
    r"((can|could|would|will) you\s+|i (want|need|would like|'d like) (you )?to\s+|"
    r"go ahead and\s+|help me\s+|let's\s+)?(please\s+)?", I)


def clean(text):
    # Gives back the text with spaces, quotes and punctuation trimmed
    # off both ends.
    return text.strip().strip(" \"'.,;:!?").strip()


# ---------------------------------------------------------------------
# The recognizers. Each takes the sentence and gives back
# (action name, arguments), or None if it isn't its kind of sentence.
# ---------------------------------------------------------------------

def small_talk(text):
    # Recognizes greetings, thanks, "help" and "what time is it".
    low = text.lower()

    # Step 1: hello / hi there / good morning delta
    if re.fullmatch(r"(hi|hello|hey|howdy|good (morning|afternoon|evening))( there| delta)?", low):
        return "say", {"text": "Hi! Say \"help\" to see what I can do.", "mood": "happy"}

    # Step 2: thanks / thank you
    if re.match(r"(thanks|thank you|thx)", low):
        return "say", {"text": "Anytime!", "mood": "happy"}

    # Step 3: help / what can you do
    if re.fullmatch(r"(help|what can you do|commands)", low):
        return "help", {}

    # Step 4: what time is it (" 03:05 PM" becomes " 3:05 PM")
    if re.match(r"what time is it|what's the time", low):
        return "say", {"text": f"It's {datetime.now():%I:%M %p}.".replace(" 0", " ")}
    return None


def memory(text):
    # Recognizes remember / forget / "what do you remember".

    # Step 1: "remember (that) ..." saves a fact. The (?!to\b) part means
    #         "but not 'remember to ...'", because that's a reminder.
    match = re.match(r"remember (that )?(?!to\b)(.+)", text, I)
    if match:
        return "remember", {"fact": clean(match.group(2))}

    # Step 2: "forget (about) ..."
    match = re.match(r"forget (about |that )?(.+)", text, I)
    if match:
        return "forget", {"words": clean(match.group(2))}

    # Step 3: "what do you remember / know"
    if re.match(r"what do you (remember|know)", text, I):
        return "list_memory", {}
    return None


def reminder(text):
    # Recognizes reminders: remind me in 20 minutes to stretch /
    # set a reminder ... / urgent reminder ... / set a timer for 5 minutes.

    # Step 1: look for a priority word, remember it, and take it out of
    #         the sentence so it doesn't end up in the reminder's message.
    priority = ""
    priority_words = [("critical", "critical"), ("urgent", "high"),
                      ("important", "high"), ("gentle", "low")]
    for word, level in priority_words:
        if re.search(rf"\b{word}\b", text, I):
            priority = level
            text = re.sub(rf"\b(an? )?{word}\b\s*", "", text, count=1, flags=I)

    # Step 2: the ways of asking for a reminder. Group 5 is the kind of
    #         thing (reminder, alarm, timer...) and group 6 is the rest.
    match = re.match(r"(remind me|reminder|ping me|alert me|nudge me|tell me|"
                     r"don't let me forget|(set|add|make|create|give me) (me )?(a |an )?"
                     r"(reminder|alert|alarm|timer|nudge))\b(.*)", text, I)
    if not match:
        return None

    # Step 3: "tell me" only counts if a time word (in / at / every) follows.
    if match.group(1).lower() == "tell me" and not re.search(r"\b(in|at|every)\b", text, I):
        return None

    # Step 4: for a timer, "for 5 minutes" means "in 5 minutes".
    rest = match.group(6)
    kind = (match.group(5) or "").lower()
    if kind == "timer":
        rest = re.sub(r"^\s*for\b", "in", rest, flags=I)

    # Step 5: find the time. What's left is the message, without a joining
    #         word at the front ("to stretch" -> "stretch").
    when = find_when(rest)
    when.rest = clean(re.sub(r"^(to|that|about|for|of)\s+", "", when.rest, flags=I))

    # Step 6: a timer with no message still needs something to say.
    if when.rest == "" and kind == "timer":
        when.rest = "Time's up!"
    return "add_reminder", {"message": when.rest, "when": when, "priority": priority}


def alert_settings(text):
    # Recognizes listing, switching and deleting alerts.

    # Step 1: list / show (my) alerts
    if re.match(r"(list|show)( me)?( my| the| all)* (alerts|reminders)", text, I):
        return "list_alerts", {}

    # Step 2: turn on / off the water alert
    match = re.match(r"turn (on|off) (the |my )?(.+?)( alert| reminder)?$", text, I)
    if match:
        turn_on = match.group(1).lower() == "on"
        return "switch_alert", {"name": clean(match.group(3)), "on": turn_on}

    # Step 3: delete / remove the water alert
    match = re.match(r"(delete|remove) (the |my )?(.+?) (alert|reminder)$", text, I)
    if match:
        return "delete_alert", {"name": clean(match.group(3))}
    return None


# How people say "note" and "open" / "delete".
NOTE_WORD = r"(note|notes|memo|list)"
# Longer phrases first, so "show me" is tried before "show".
OPEN_WORDS = r"(show me|pull up|bring up|look at|open|show|read|view|display|see|get|find)"
DELETE_WORDS = r"(delete|remove|trash|erase|get rid of|throw away|bin)"


def notes(text):
    # Recognizes everything about notes: list, search, open, delete,
    # add to, and write new ones.

    # Step 1: list them: "show my notes", "what notes do I have", "notes"
    if re.match(r"((list|show|show me|see)( all)?( of)? (my |the )?notes|"
                r"what notes|which notes|notes)( do i have)?$", text, I):
        return "find_notes", {"words": ""}

    # Step 2: search: "find notes about taxes". Group 5 is the words.
    match = re.match(r"(find|search|look for)( in)?( my| the| all)* notes?"
                     r"( about| on| with| for| containing| that mention)\s+(.+)$", text, I)
    if match:
        return "find_notes", {"words": clean(match.group(5))}

    # Step 3: delete: "delete my groceries note", "get rid of the note about
    #         the party". (?P<name>...) gives part of the pattern a name we
    #         can read back. It only counts if the word "note" was used.
    match = re.match(rf"{DELETE_WORDS} (my |the |that )?(?P<lead>note (about |called |named |titled )?)?"
                     rf"(?P<title>.+?)(?P<tail> {NOTE_WORD})?$", text, I)
    if match and (match.group("lead") or match.group("tail")):
        return "delete_note", {"title": clean(match.group("title"))}

    # Step 4: open: "open my groceries note", "what's in my shopping list".
    #         It counts if the word "note" was used, or it starts "what's in".
    match = re.match(rf"(?P<verb>{OPEN_WORDS}|what's in|what is in) (my |the |that )?"
                     rf"(?P<lead>note (about |called |named |titled |on )?)?"
                     rf"(?P<title>.+?)(?P<tail> {NOTE_WORD})?$", text, I)
    if match:
        said_note = match.group("lead") or match.group("tail")
        asked_whats_in = match.group("verb").lower().startswith("what")
        if said_note or asked_whats_in:
            return "open_note", {"title": clean(match.group("title"))}

    # Step 5: adding to a note, or writing a new one.
    return add_to_or_new_note(text)


def add_to_or_new_note(text):
    # Recognizes "add bread to my groceries note" and new notes like
    # "note: groceries: eggs, milk".

    # Step 1: "add <text> to (my) <title> note/list". Group 2 is the text,
    #         group 5 the note's title.
    match = re.match(r"(add|put|append|write) (.+) (to|in|into|on) (my |the )?(.+?) "
                     r"(note|list)$", text, I)
    if match:
        # "...in a note" / "...in a new note" means a NEW note.
        if match.group(5).lower() in ("a", "an", "new", "a new"):
            return "add_note", {"title": "", "text": clean(match.group(2))}
        return "add_to_note", {"title": clean(match.group(5)), "text": clean(match.group(2))}

    # Step 2: new notes: "note down ...", "jot ...", "take a note called ...".
    #         Group 9 is everything after those words. (re.DOTALL lets it
    #         go over several lines.)
    match = re.match(r"(note( down)?|jot( down)?|write down|write (a |an )?note|"
                     r"(take|make|add|create|start|new) (a |an )?(quick |new )?note)\b"
                     r"( called| titled| named)?[\s:,-]*(.*)$", text, I | re.DOTALL)
    if not match:
        return None
    body = clean(match.group(9))

    # Step 3: "groceries: eggs, milk" -> the title is before the colon
    #         (if it's short), the text after it.
    if ":" in body:
        title, rest = body.split(":", 1)
        if rest and len(title.split()) <= 6:
            return "add_note", {"title": clean(title), "text": clean(rest)}

    # Step 4: "ideas saying buy paint" -> title "ideas", text "buy paint".
    if " saying " in body:
        title, rest = body.split(" saying ", 1)
        return "add_note", {"title": clean(title), "text": clean(rest)}

    # Step 5: otherwise it's all text (the title is made from it later).
    return "add_note", {"title": "", "text": body}


def finished_tasks(text):
    # Recognizes finishing or deleting a planner task.

    # Step 1: "mark dentist done", "I'm done with the laundry".
    #         The part named "title" is the task.
    match = re.match(r"(mark|check off|tick off|cross off|complete|finish|finished|done with|"
                     r"i('m| am) done with|i('ve| have)? (just )?(finished|completed|done|did)) "
                     r"(the |my )?(?P<title>.+?)( as)?( done| complete| completed| finished| off)?$",
                     text, I)
    if match:
        return "complete_task", {"title": clean(match.group("title"))}

    # Step 2: "remove dentist from my planner". Group 4 is the task.
    match = re.match(r"(delete|remove|cancel) (the |my )?(task |event )?(.+?)"
                     r"( task| event| from (my |the )?planner)?$", text, I)
    if match:
        return "delete_task", {"title": clean(match.group(4))}
    return None


def planner_questions(text):
    # Recognizes questions about the planner: "what's on today?",
    # "what do I have friday?".

    # Step 1: does it start like a question?
    asks = re.match(r"(what|what's|show|list|tell me|do i have|anything|am i|how busy)\b", text, I)

    # Step 2: is it about plans or a day?
    about_plans = re.search(r"\b(planner|planned|schedule|agenda|tasks?|to-?dos?|plans?|"
                            r"today|tomorrow|tonight|my day|my week|busy|up next|"
                            r"monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", text, I)

    # Step 3: both means list that day's tasks.
    if asks and about_plans:
        return "list_tasks", {"when": find_when(text)}
    return None


def file_requests(text):
    # Recognizes "recent files" and file searches.

    # Step 1: "recent files", "what did I open"
    if re.search(r"\brecent(ly opened)? (files|documents)\b|\bwhat did i open\b", text, I):
        return "recent_files", {}

    # Step 2: "find pdf files about taxes". Group 3 is the type word
    #         ("pdf"), group 4 the kind of file, group 6 the name words.
    match = re.match(r"(find|search for|look for|where is|where are) (my |the |all )?"
                     r"(\.?\w+ )?(files?|documents?|pictures?|photos?|images?)"
                     r"( about| named| called| with)?(.*)$", text, I)
    if not match:
        return None
    type_word = clean(match.group(3) or "")

    # Step 3: pictures, photos and images all mean the "pictures" type.
    if match.group(4).lower().startswith(("picture", "photo", "image")):
        type_word = "pictures"
    if type_word == "":
        type_word = "any"
    return "find_files", {"words": clean(match.group(6)), "type": type_word}


def status(text):
    # Recognizes "how hot is my cpu" and "status".
    if re.search(r"\b(cpu|computer|pc)\b.*\b(temp|temperature|hot)\b|\bhow hot\b|^status$", text, I):
        return "status", {}
    return None


def new_task(text):
    # Recognizes new tasks: "add dentist tomorrow at 3pm",
    # "schedule a meeting friday", "dentist tomorrow 3pm".

    # Step 1: does it start with "add", "schedule", "plan"...? Group 5 is the rest.
    match = re.match(r"(add|schedule|plan|book|put)( a| an)?( task| event| meeting)?"
                     r"( to| for| called)?\s+(.+)$", text, I)
    if match:
        clearly_a_task = True
        rest = match.group(5)
    else:
        clearly_a_task = False
        rest = text

    # Step 2: drop "to my planner" from the end, then find the day/time.
    rest = re.sub(r"\s+(to|on|in) (my |the )?(planner|schedule|list|agenda)$", "", rest, flags=I)
    when = find_when(rest)
    has_a_time = when.day or when.time or when.every_day or when.every_minutes

    # Step 3: questions aren't tasks, and without "add..." or a time it isn't
    #         a task either ("make me a sandwich").
    is_question = re.match(r"(what|why|how|who|where|is|are|do|does|can)\b", text, I)
    if is_question:
        return None
    if not clearly_a_task and not has_a_time:
        return None

    # Step 4: "schedule a meeting friday" -> a task called "Meeting ...".
    if match and match.group(3) and "meeting" in match.group(3).lower():
        when.rest = "Meeting " + when.rest
    return "add_task", {"title": clean(when.rest), "when": when}


# Tried in this order. new_task is last because it is the loosest match.
RECOGNIZERS = [small_talk, memory, reminder, alert_settings, notes, finished_tasks,
               planner_questions, file_requests, status, new_task]


def understand(sentence):
    # Gives back (action name, arguments) for a sentence, or None if no
    # recognizer understood it.

    # Step 1: drop polite words at the start ("hey delta, could you please").
    #         If that leaves nothing, keep the whole sentence.
    text = POLITE_START.sub("", sentence.strip(), count=1).strip()
    if text == "":
        text = sentence.strip()

    # Step 2: drop ? ! . from the end.
    text = text.rstrip("?!. ")

    # Step 3: try each recognizer in order. The first that understands wins.
    for recognizer in RECOGNIZERS:
        result = recognizer(text)
        if result is not None:
            return result
    return None


def guess_kind(sentence):
    # Gives back what a sentence was about: 'reminder', 'note', 'task' or None.
    # (Used when nothing understood it, to open the right Quick Add form.)
    if re.search(r"\b(remind|reminder|alert|alarm|timer)\b", sentence, I):
        return "reminder"
    if re.search(r"\b(note|jot|write (this|that|it) down)\b", sentence, I):
        return "note"
    if re.search(r"\b(task|to-?do|plan|planner|schedule|appointment|meeting|event)\b", sentence, I):
        return "task"
    return None
