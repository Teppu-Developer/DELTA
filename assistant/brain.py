# =====================================================================
# assistant/brain.py  -  from a typed sentence to an action and a reply
# =====================================================================
#
#   you type "remind me in 20 minutes to stretch"
#        |
#        v
#   Brain.hear()
#        |-- waiting for a "yes"?   (e.g. "Delete the note X? Say yes")
#        |-- AI model switched on?  ask it which action to run  (ai.py)
#        |       If it fails, or only chats when the rules can see a
#        |       clear request, use the built-in rules instead.
#        |-- otherwise              use the built-in rules        (rules.py)
#        v
#   actions.run("add_reminder", {...})  ->  Reply                (actions.py)
#        |
#        v
#   the `replied` doorbell rings; the pet shows the Reply in its bubble
#
# The brain also keeps:
#   * MEMORY: facts you asked it to remember (data/memory.json)
#   * the CONVERSATION: the last few lines said, so an AI model has
#     context. This is only kept while Delta is running.
# =====================================================================

import re
from datetime import datetime

from PySide6.QtCore import QObject, Signal

from assistant import ai, rules
from assistant.actions import ACTION_LIST, Actions, Reply
from core import paths
from core.background import run_in_background
from core.storage import JsonList

CONVERSATION_LENGTH = 10       # how many recent lines the AI model sees
# Answers that mean "yes" (to confirm something, like deleting a note).
YES = re.compile(r"^(yes|yeah|yep|yup|sure|ok|okay|do it|go ahead|delete it|confirm)\b", re.I)
# Answers that mean "no".
NO = re.compile(r"^(no|nope|cancel|never ?mind|don't)\b", re.I)


class Brain(QObject):
    # Decides what to do with what you type: the built-in rules, or the
    # AI model if one is switched on.

    replied = Signal(object)    # rings with a Reply for the pet to show
    thinking = Signal(bool)     # True while waiting for the AI model, False when done

    def __init__(self, settings, planner, notes, alerts, monitor):
        # Sets up the brain's memory, its actions and its starting state.

        # Step 1: set up the Qt part of this object (needed for signals).
        super().__init__()
        self.settings = settings
        self.notes = notes
        self.alerts = alerts

        # Step 2: load the remembered facts, and make the actions.
        self.memory = JsonList(paths.data_file("memory.json"))
        self.actions = Actions(settings, planner, notes, alerts, monitor, self.memory)
        self.actions.say_later = self.reply     # for answers that arrive later

        # Step 3: the starting state.
        self.conversation = []      # [{"role": "user"/"assistant", "content": ...}]
        self.busy = False           # waiting for an AI answer
        self.waiting_for_yes = None # (action, args) to run if you say "yes"
        self.ai_problem = None      # the last AI error (shown to you only once)

    def hear(self, sentence):
        # Handles one sentence typed to the pet.

        # Step 1: ignore empty sentences.
        sentence = sentence.strip()
        if sentence == "":
            return

        # Step 2: only one thing at a time while the AI model is thinking.
        if self.busy:
            self.reply(Reply("One moment, I'm still thinking about the last thing."))
            return

        # Step 3: add the sentence to the conversation.
        self.remember_line("user", sentence)

        # Step 4: if Delta asked a yes/no question, is this the answer?
        if self.waiting_for_yes is not None:
            action, args = self.waiting_for_yes
            self.waiting_for_yes = None
            if YES.match(sentence):
                # "yes": run the waiting action, marked as confirmed.
                confirmed_args = dict(args)
                confirmed_args["confirmed"] = True
                self.reply(self.actions.run(action, confirmed_args))
                return
            if NO.match(sentence):
                self.reply(Reply("Okay, I won't."))
                return
            # anything else: forget the question and treat it as a new sentence

        # Step 5: understand it with the rules, or with the AI model.
        if self.settings.get("ai.mode", "off") == "ollama":
            self.ask_ai(sentence)
        else:
            self.use_rules(sentence)

    # ---------------- the built-in rules ----------------

    def use_rules(self, sentence, note=""):
        # Understands the sentence with rules.py and replies. `note` is put
        # in front of the reply (used to say the AI model didn't answer).

        # Step 1: ask the rules what the sentence means.
        result = rules.understand(sentence)

        if result is None:
            # Step 2a: not understood. If it's about a task, note or
            #          reminder, open the Quick Add window for help.
            kind = rules.guess_kind(sentence)
            if kind:
                answer = self.actions.needs_help(kind, sentence)
            else:
                answer = Reply("I'm not sure what you mean. Say \"help\" for examples.",
                               "confused")
        elif result[0] == "say":
            # Step 2b: just something to say (like "Hi!").
            answer = Reply(result[1]["text"], result[1].get("mood", "talking"))
        else:
            # Step 2c: an action: run it with the arguments the rules found.
            action_name = result[0]
            args = result[1]
            answer = self.actions.run(action_name, args)

        # Step 3: add the note in front and reply.
        answer.text = note + answer.text
        self.reply(answer)

    # ---------------- the AI model ----------------

    def ask_ai(self, sentence):
        # Asks the AI model what the sentence means (on a worker thread,
        # so the pet doesn't freeze while it waits).

        # Step 1: give the model some context: remembered facts, up to 30
        #         note titles, and the alert names.
        facts = []
        for item in self.memory.items:
            facts.append(item["fact"])
        note_titles = []
        for note in self.notes.all()[:30]:
            note_titles.append(note["title"])
        alert_names = []
        for alert in self.alerts.alerts.items:
            alert_names.append(alert["name"])
        context = {"facts": facts, "notes": note_titles, "alerts": alert_names}

        # Step 2: the instructions (who Delta is, what it can do), then
        #         the recent conversation.
        instructions = ai.build_instructions(self.settings, ACTION_LIST, context, datetime.now())
        messages = [{"role": "system", "content": instructions}] + self.conversation

        # Step 3: show the pet thinking.
        self.busy = True
        self.thinking.emit(True)

        # Step 4: what to do when the model answers (or fails).
        def when_answered(answer, error):
            # Runs back on the main thread: stop thinking and use the answer.
            self.busy = False
            self.thinking.emit(False)
            self.use_ai_answer(sentence, answer, error)

        # Step 5: ask the model on a worker thread.
        run_in_background(lambda: ai.ask_model(self.settings, messages), when_answered)

    def use_ai_answer(self, sentence, answer, error):
        # Runs the action the model chose, or falls back to the rules.

        # Step 1: pull the JSON choice out of the model's answer.
        choice = None
        if answer:
            choice = ai.read_json(answer)

        # Step 2: no usable answer: use the rules, and say what went wrong
        #         (but only once, not on every message).
        if error or choice is None:
            problem = error or "it sent an answer I couldn't read"
            note = ""
            if problem != self.ai_problem:
                note = (f"(My AI model didn't answer properly: {problem}. "
                        "I used my built-in rules instead.)\n\n")
            self.ai_problem = problem
            self.use_rules(sentence, note)
            return
        self.ai_problem = None

        # Step 3: tidy the model's choice into (action, arguments).
        action, args = ai.clean_choice(choice)

        # Step 4: if the model only chatted, but the rules see a clear
        #         request in the sentence, trust the rules instead.
        if action not in ACTION_LIST:
            rules_result = rules.understand(sentence)
            if rules_result and rules_result[0] not in ("say", "add_task"):
                self.use_rules(sentence)
                return
            # Otherwise say the model's chat reply (or use the rules if it gave none).
            text = str(choice.get("say") or "").strip()
            if text:
                self.reply(Reply(text))
            else:
                self.use_rules(sentence)
            return

        # Step 5: run the action the model chose.
        self.reply(self.actions.run(action, args))

    # ---------------- replies and conversation ----------------

    def reply(self, answer):
        # Sends a Reply to the pet (and remembers it in the conversation).

        # Step 1: if the reply asks a yes/no question, wait for the answer.
        if answer.confirm is not None:
            self.waiting_for_yes = answer.confirm

        # Step 2: add it to the conversation, and ring the doorbell.
        self.remember_line("assistant", answer.text)
        self.replied.emit(answer)

    def remember_line(self, role, text):
        # Adds a line to the conversation, keeping only the most recent ones.
        self.conversation.append({"role": role, "content": text})
        self.conversation = self.conversation[-CONVERSATION_LENGTH:]
