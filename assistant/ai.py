# =====================================================================
# assistant/ai.py  -  asking an AI model what you meant
# =====================================================================
# Delta works fine WITHOUT an AI model (see assistant/rules.py). Turning
# one on (Assistant page) lets Delta understand much freer wording.
#
# The model runs on this computer through Ollama (setting "ai.mode" = "ollama").
#
# THE MODEL NEVER ACTS BY ITSELF
# We show it the list of things Delta can do (assistant/actions.py) and
# ask it to answer with a tiny JSON object naming ONE action, e.g.
#     {"action": "add_task", "args": {"title": "Dentist", "when": "tomorrow 3pm"},
#      "say": "Added!"}
# Delta then runs that action itself, exactly as if the built-in rules had
# understood the sentence. If the answer makes no sense, Delta falls back
# to the built-in rules.
#
# ask_model() is slow (it waits for the model), so the brain always calls
# it through run_in_background.
# =====================================================================

import json

from assistant.ollama_manager import KEEP_LOADED, ollama_client


# A few worked examples. Small local models follow examples much better
# than rules, so these do a lot of the work.
EXAMPLES = """Examples:
User: put dentist on my calendar for tomorrow at 3
{"action": "add_task", "args": {"title": "Dentist", "when": "tomorrow at 3pm"}, "say": "Added!"}
User: can you pull up my shopping list
{"action": "open_note", "args": {"title": "shopping list"}, "say": "Here it is."}
User: get rid of the groceries note
{"action": "delete_note", "args": {"title": "groceries"}, "say": ""}
User: what notes have I got?
{"action": "find_notes", "args": {}, "say": ""}
User: nudge me to stretch in half an hour
{"action": "add_reminder", "args": {"message": "Stretch", "when": "in 30 minutes"}, "say": "Will do!"}
User: I'm done with the laundry
{"action": "complete_task", "args": {"title": "laundry"}, "say": "Nice!"}
User: how are you today?
{"action": "chat", "args": {}, "say": "Doing great, thanks! What can I do for you?"}"""


def build_instructions(settings, action_list, context, now):
    # Gives back the "system message" for the model: who Delta is, what
    # it can do, and how to answer.
    #
    # context = {"facts": [...], "notes": [note titles], "alerts": [alert names]}
    # Knowing the real note titles helps the model pick the right note.
    #
    # ORDER MATTERS FOR SPEED: Ollama remembers the start of the last message
    # it read and skips re-reading it if the next message starts the same way.
    # So the parts that never change (who Delta is, the action list, the
    # examples) come FIRST, and the parts that change often (the clock, notes,
    # alerts) come LAST. With the clock at the top, every message would be
    # read from scratch, which is very slow on a computer without a big GPU.

    # Step 1: who Delta is.
    name = settings.get("pet.name", "Delta")
    lines = [
        f"You are {name}, a desktop assistant that lives on the user's screen as a "
        f"small desktop pet. {settings.get('ai.personality', '')}",
    ]
    # Step 2: who you are.
    if settings.get("general.user_name"):
        lines.append(f"The user's name is {settings.get('general.user_name')}.")
    # Step 3: the actions it may choose from, one line each, like
    #         "- add_note: Save a note. Args: title (short title), text (the note)."
    lines.append("\nYou can ONLY act through these actions:")
    for action_name in action_list:
        description, arguments = action_list[action_name]
        line = f"- {action_name}: {description}."
        arg_parts = []
        for arg in arguments:
            arg_parts.append(f"{arg} ({arguments[arg]})")
        if arg_parts:
            line = line + " Args: " + ", ".join(arg_parts) + "."
        lines.append(line)

    # Step 4: how to answer, and the worked examples.
    lines.append(
        '\nAnswer with ONE JSON object and nothing else:\n'
        '{"action": "<action name or chat>", "args": {...}, "say": "<short reply>"}\n'
        '- When the user asks you to DO something, pick the matching action. '
        'Use "chat" only for small talk or questions you can simply answer.\n'
        '- "Pull up", "show", "open" or "read" a note means open_note. '
        '"Delete", "remove" or "get rid of" a note means delete_note.\n'
        '- Write dates and times in "when" in plain words, e.g. "tomorrow at 3pm".\n'
        '- Never make up an action that is not listed.\n\n' + EXAMPLES)
    # Step 5: the parts that change, kept at the end (see above).
    lines.append(f"\nRight now it is {now:%A %B %d %Y, %H:%M}.")
    if context["facts"]:
        lines.append("Things you remember about the user: " + "; ".join(context["facts"]))
    lines.append("The user's notes are titled: " + (", ".join(context["notes"]) or "(none)"))
    lines.append("The user's alerts are: " + (", ".join(context["alerts"]) or "(none)"))
    return "\n".join(lines)


# Words models sometimes use instead of ours: theirs -> ours.
ARGUMENT_NAMES = {"name": "title", "note": "title", "task": "title", "note_title": "title",
                  "content": "text", "body": "text", "query": "words", "search": "words",
                  "time": "when", "date": "when", "datetime": "when", "reminder": "message"}


def clean_choice(choice):
    # Tidies the model's answer and gives back (action name, arguments).
    # It fixes small slips, such as "Open_Note" or {"note": "groceries"}.

    # Step 1: the action name, in lower case.
    action = str(choice.get("action") or choice.get("command") or "").strip().lower()

    # Step 2: the arguments must be a dictionary; anything else means none.
    args = choice.get("args")
    if not isinstance(args, dict):
        args = {}

    # Step 3: rename arguments the model named differently ("note" -> "title").
    fixed = {}
    for key in args:
        new_key = ARGUMENT_NAMES.get(key, key)
        if new_key == "title" and action in ("switch_alert", "delete_alert"):
            new_key = "name"        # alerts use "name", not "title"
        if new_key not in fixed:    # keep the first one if two get the same name
            fixed[new_key] = args[key]
    return action, fixed


def read_json(text):
    # Finds the {...} object in the model's answer and gives it back as a
    # dictionary, or None. (Models sometimes add extra words around it.)

    # Step 1: find the first "{" and the last "}".
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end <= start:
        return None

    # Step 2: read just that part as JSON.
    try:
        value = json.loads(text[start:end + 1])
    except ValueError:
        return None

    # Step 3: only a JSON object (a dictionary) is a valid answer.
    if isinstance(value, dict):
        return value
    return None


def ask_model(settings, messages):
    # Sends the conversation to the Ollama model and gives back its answer
    # text. messages = [{"role": "system"|"user"|"assistant", "content": "..."}, ...]
    try:
        return ask_ollama(settings, messages)
    except Exception as problem:
        # A time-out only says "timed out", which doesn't tell you what to
        # do. Say it more helpfully.
        if "timed out" in str(problem).lower() or "timeout" in type(problem).__name__.lower():
            seconds = int(float(settings.get("ai.timeout_seconds", 180)))
            raise RuntimeError(
                f"it took longer than {seconds} seconds. The model may still be loading; "
                "try again in a moment, or raise \"Wait for an answer\" on the "
                "Assistant page") from problem
        raise          # any other problem is passed on as it is


# Settings sent to Ollama with every question:
#   temperature  lower = more predictable answers
#   num_ctx      how much text the model can read at once (our instructions
#                plus the conversation need about 2,000-3,000 "tokens")
#   num_predict  the longest answer allowed. Our answers are one small JSON
#                object, so this stops a confused model rambling for minutes.
OLLAMA_OPTIONS = {"temperature": 0.3, "num_ctx": 4096, "num_predict": 200}


def ask_ollama(settings, messages):
    # Asks the model running in Ollama on this computer, and gives back its
    # answer. format="json" makes the model answer in JSON, and keep_alive
    # keeps the model loaded between messages so the next answer is faster.
    answer = ollama_client(settings).chat(
        model=settings.get("ai.ollama_model"), messages=messages,
        format="json", options=OLLAMA_OPTIONS, keep_alive=KEEP_LOADED)
    return answer.message.content


def test_connection(settings):
    # Sends a tiny question to check the model works (the Assistant page's
    # Test button). Any answer at all means it's working.
    reply = ask_model(settings, [
        {"role": "system", "content": 'Answer with the JSON {"ok": true} and nothing else.'},
        {"role": "user", "content": "Are you there?"}])
    if reply:
        return "It works! The model answered."
    return "The model sent an empty answer."
