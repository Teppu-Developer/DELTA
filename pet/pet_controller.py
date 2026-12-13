# =====================================================================
# pet/pet_controller.py  -  decides what the pet does
# =====================================================================
# The controller owns the pet's pieces (the pet window, speech bubble,
# chat box, Quick Add window and sounds) and reacts to:
#
#   YOU         clicking the pet, typing in the chat box, dragging
#   THE BRAIN   a reply to what you typed (maybe with a draft to fix)
#   ALERTS      an alert went off
#
# CLICKING THE PET
#   * an alert is showing          -> the click dismisses it
#   * a trivial alert is waiting   -> the click shows its message
#   * otherwise                    -> the chat box opens or closes
#
# HOW EACH ALERT PRIORITY IS SHOWN
#   trivial   a ping and little hops. The message only appears if you
#             click the pet in time (Settings -> Timers), else it's dropped.
#   low       a quiet bubble that fades by itself
#   normal    a ping and a bubble that fades by itself
#   high      a ping and a bubble that stays until you click
#   critical  the alarm sound; the pet jumps to the middle of the screen,
#             grows and shakes until you click it
#
# WHICH POSE THE PET SHOWS (most important first, see choose_state):
#   alarm > alert > thinking > the reply's mood > attention > listening > idle
# =====================================================================

import time

from PySide6.QtCore import QObject, QTimer, Signal

from pet.chat_box import ChatBox
from pet.characters import make_character
from pet.pet_window import PetWindow
from pet.quick_add import QuickAddWindow
from pet.sounds import Sounds
from pet.speech_bubble import SpeechBubble


def get_message(pair):
    # Gives back the message from a (message, give-up time) pair.
    return pair[0]


class PetController(QObject):
    # Decides what the pet does and says, and keeps its popups beside it.

    dashboard_requested = Signal()
    quit_requested = Signal()

    def __init__(self, settings, colors, brain, planner, notes, alerts):
        # Makes the pet's pieces and connects them up.

        # Step 1: set up the Qt part of this object, and remember helpers.
        super().__init__()
        self.settings = settings
        self.colors = colors
        self.brain = brain

        # Step 2: the visible pieces.
        character = make_character(settings.get("pet.character"))
        self.pet = PetWindow(settings, colors, character)
        self.bubble = SpeechBubble(colors)
        self.chat = ChatBox(settings.get("pet.name", "Delta"))
        self.quick_add = QuickAddWindow(planner, notes, alerts)
        self.sounds = Sounds(settings)

        # Step 3: what is going on right now.
        self.thinking = False          # waiting for the AI model
        self.mood = None               # mood of the reply in the bubble
        self.bubble_is_alert = False   # the bubble shows a low/normal alert
        self.sticky_alert = None       # a high/critical alert waiting for a click
        self.waiting_alerts = []       # alerts queued behind the sticky one
        self.trivial_alerts = []       # [(message, give-up time), ...]

        # Step 4: every 30 seconds, choose the pose again (so a trivial
        #         alert nobody clicked stops the pet hopping in time).
        self.recheck_timer = QTimer(self)
        self.recheck_timer.timeout.connect(self.choose_state)
        self.recheck_timer.start(30_000)

        # Step 5: connect everything.
        self.connect_everything(alerts)

    def connect_everything(self, alerts):
        # Connects each doorbell (signal) to the function that answers it.

        # Step 1: the pet window.
        self.pet.clicked.connect(self.on_pet_clicked)
        self.pet.moved.connect(self.place_popups)
        self.pet.dashboard_requested.connect(self.dashboard_requested)
        self.pet.quit_requested.connect(self.quit_requested)

        # Step 2: the bubble, chat box and Quick Add window.
        self.bubble.clicked.connect(self.on_bubble_clicked)
        self.bubble.hidden.connect(self.on_bubble_hidden)
        self.chat.sent.connect(self.brain.hear)
        self.chat.visibility_changed.connect(self.choose_state)
        self.quick_add.visibility_changed.connect(self.choose_state)
        self.quick_add.finished.connect(self.say_happily)

        # Step 3: the brain, the alerts and the settings.
        self.brain.replied.connect(self.on_reply)
        self.brain.thinking.connect(self.on_thinking)
        alerts.fired.connect(self.show_alert)
        self.settings.changed.connect(self.on_setting_changed)

    def start(self):
        # Shows the pet. The very first time, it introduces itself.

        # Step 1: show the pet.
        self.pet.setWindowOpacity(float(self.settings.get("pet.opacity", 1.0)))
        self.pet.show()

        # Step 2: first time only: say hello after a moment (1.2 seconds).
        if not self.settings.get("general.first_run_done"):
            self.settings.set("general.first_run_done", True)
            QTimer.singleShot(1200, self.say_hello)

    def say_hello(self):
        # The pet introduces itself (only the first time Delta runs).
        self.say("Hi, I'm Delta! Click me to talk, drag me anywhere, "
                 "and right-click me for the dashboard.", "happy")

    def shutdown(self):
        # Hides all of the pet's windows (Delta is closing).
        self.bubble.hide()
        self.chat.hide()
        self.quick_add.hide()
        self.pet.hide()

    # ---------------- talking ----------------

    def say(self, text, mood="talking", seconds=None, outline=None):
        # Shows text in the speech bubble, with the pet in a mood.

        # Step 1: how long to show it. Long messages stay up longer.
        if seconds is None:
            normal_time = float(self.settings.get("timers.bubble_seconds", 12))
            reading_time = len(text) / 14 + 3
            seconds = max(normal_time, reading_time)

        # Step 2: show it, and update the pet's pose.
        self.mood = mood
        self.bubble_is_alert = False
        self.bubble.show_text(text, seconds, outline)
        self.place_popups()
        self.choose_state()

    def say_happily(self, text):
        # Says something in a happy mood (when Quick Add saves something).
        self.say(text, "happy")

    def on_reply(self, reply):
        # The brain answered: show it.

        # Step 1: never cover an alert that is waiting for a click.
        if self.sticky_alert is not None:
            return

        # Step 2: say the reply.
        self.say(reply.text, reply.mood)

        # Step 3: if it came with a draft, open it in the Quick Add window.
        if reply.draft is not None:
            self.chat.hide()
            self.quick_add.open_draft(reply.draft)
            self.place_popups()

    def on_thinking(self, busy):
        # The AI model started or stopped thinking: update the pose.
        self.thinking = busy
        self.choose_state()

    def on_bubble_hidden(self):
        # The bubble went away: back to the normal pose.
        self.mood = None
        self.bubble_is_alert = False
        self.choose_state()

    # ---------------- clicking ----------------

    def on_pet_clicked(self):
        # The pet was clicked (not dragged). What it does depends on what's
        # going on, most important first.

        if self.sticky_alert is not None:
            # 1: a high/critical alert is showing: dismiss it.
            self.dismiss_sticky_alert()
        elif self.bubble_is_alert and self.bubble.isVisible():
            # 2: a normal alert is showing: dismiss it.
            self.bubble.hide()
        elif self.unexpired_trivial_alerts():
            # 3: trivial alerts are waiting: show their messages.
            messages = []
            for pair in self.trivial_alerts:
                messages.append(get_message(pair))
            self.trivial_alerts = []
            self.show_fading_alert("\n\n".join(messages), self.colors["accent"])
        elif self.chat.isVisible():
            # 4: the chat box is open: close it.
            self.chat.hide()
        else:
            # 5: otherwise open the chat box.
            self.chat.open()
            self.place_popups()

    def on_bubble_clicked(self):
        # The bubble was clicked: dismiss a sticky alert, or just hide it.
        if self.sticky_alert is not None:
            self.dismiss_sticky_alert()
        else:
            self.bubble.hide()

    # ---------------- alerts ----------------

    def show_alert(self, event):
        # An alert went off. `event` = {"message", "priority", "alert"}.
        # How it's shown depends on its priority (see the top of this file).
        priority = event["priority"]
        message = event["message"]

        if priority == "trivial":
            # Trivial: ping, and wait for a click until the give-up time.
            wait = float(self.settings.get("timers.trivial_wait_minutes", 15)) * 60
            self.trivial_alerts.append((message, time.monotonic() + wait))
            self.sounds.play("ping")
        elif self.sticky_alert is not None:
            # Another alert is waiting for a click: this one waits its turn.
            self.waiting_alerts.append(event)
        elif priority == "high" or priority == "critical":
            # High or critical: stays until clicked.
            self.show_sticky_alert(event)
        else:
            # Low or normal: a bubble that fades (normal also pings).
            if priority == "normal":
                self.sounds.play("ping")
            self.show_fading_alert(message, self.colors["warning"])
        self.choose_state()

    def show_fading_alert(self, message, outline):
        # Shows an alert in a bubble that fades by itself.
        self.say(message, "talking", outline=outline)
        self.bubble_is_alert = True
        self.choose_state()

    def show_sticky_alert(self, event):
        # Shows a high or critical alert that stays until you click.

        # Step 1: remember it.
        self.sticky_alert = event

        # Step 2: critical sounds the alarm and makes the pet shake; high just pings.
        if event["priority"] == "critical":
            self.sounds.play("alarm")
            self.pet.start_alarm()
            outline = self.colors["danger"]
        else:
            self.sounds.play("ping")
            outline = self.colors["warning"]

        # Step 3: show it (0 seconds means "don't fade").
        self.bubble.show_text(event["message"] + "\n(click to dismiss)", 0, outline)
        self.place_popups()

    def dismiss_sticky_alert(self):
        # Clears the sticky alert (you clicked it), then shows the next waiting one.

        # Step 1: clear it and calm the pet.
        self.sticky_alert = None
        self.pet.stop_alarm()
        self.bubble.hide()

        # Step 2: show the next alert that was waiting, if any.
        if self.waiting_alerts:
            self.show_alert(self.waiting_alerts.pop(0))
        self.choose_state()

    def unexpired_trivial_alerts(self):
        # Drops the trivial alerts nobody clicked in time, and gives back the rest.
        now = time.monotonic()
        still_waiting = []
        for pair in self.trivial_alerts:
            give_up_time = pair[1]
            if give_up_time > now:
                still_waiting.append(pair)
        self.trivial_alerts = still_waiting
        return self.trivial_alerts

    # ---------------- the pet's pose ----------------

    def choose_state(self):
        # Picks the most important thing going on, and shows that pose.
        if self.sticky_alert is not None:
            if self.sticky_alert["priority"] == "critical":
                state = "alarm"
            else:
                state = "alert"
        elif self.bubble_is_alert and self.bubble.isVisible():
            state = "alert"
        elif self.thinking:
            state = "thinking"
        elif self.mood and self.bubble.isVisible():
            state = self.mood
        elif self.unexpired_trivial_alerts():
            state = "attention"
        elif self.chat.isVisible() or self.quick_add.isVisible():
            state = "listening"
        else:
            state = "idle"
        self.pet.set_state(state)
        self.place_popups()

    # ---------------- keeping popups next to the pet ----------------

    def place_popups(self):
        # Moves the bubble, chat box and Quick Add window next to the pet.
        pet_rect = self.pet.geometry()
        area = self.pet.screen_area()
        if self.bubble.isVisible():
            self.bubble.place_above(pet_rect, area)
        if self.chat.isVisible():
            self.chat.place_below(pet_rect, area)
        if self.quick_add.isVisible():
            self.quick_add.place_beside(pet_rect, area)

    # ---------------- settings and theme ----------------

    def on_setting_changed(self, key, value):
        # Runs after any setting changes, and updates the pet if needed.
        if key == "pet.character":
            self.pet.set_character(make_character(value))
        elif key == "pet.name":
            self.chat.typing.setPlaceholderText(f"Tell {value} something…")
        elif key in ("pet.scale", "pet.opacity", "pet.always_on_top"):
            self.pet.apply_setting(key)
        self.place_popups()

    def set_colors(self, colors):
        # A new theme was chosen: give the pet and bubble the new colors.
        self.colors = colors
        self.pet.colors = colors
        self.bubble.colors = colors
