# How Delta works

## The Big Picture

```
   User Entry/Prompt   ──► assistant/brain.py ──► assistant/actions.py  ──┐
                                                                          │
   Dashboard Pages ───────────────────────────────────────────────────────┼──► services/ ──► data/
                                                                          │    (planner, notes,
   Alert Timer (services/alerts.py) ──────────────────────────────────────┘     alerts, files...)
                                                                          
   the pet (pet/) shows replies and alerts in its speech bubble
```

There are three ways in (typing, the dashboard, alert timers), and they all
use the same **services** to do the actual work. That means a task added by
the pet shows up on the dashboard straight away, and vice versa.

## Modules

| Module | Content |
|---|---|
| `Core` | Small Tools: `settings.py` (options), `storage.py` (saving lists as JSON), `background.py` (slow jobs), `theme.py` (colors), `timeparse.py` (reading dates in sentences), `matching.py` (finding a title even with typos), `paths.py` (where files go). |
| `Services` | The Features and Functions in Delta. One file each: `planner.py`, `notes.py`, `alerts.py`, `files.py`, `monitor.py` (idle time, CPU heat). |
| `Assistant` | Turning a sentence into an Executable Function: `rules.py` (no AI), `ai.py` (asking the Ollama model), `ollama_manager.py` (start Ollama, download models), `actions.py` (the list of things Delta can do), `brain.py` (puts them together). |
| `Pet` | Rendered Character and Interactions: `pet_window.py`, `speech_bubble.py`, `chat_box.py`, `quick_add.py`, `sounds.py`, and `pet_controller.py` |
| `Dashboard` | The control panel: `window.py` plus one file per page, and `widgets.py` (small helpers the pages share). |

## Five Ideas You Need

**1. Signals ("doorbells").** A Qt `Signal` is a doorbell. Code *connects* a
function to it; when the signal is *emitted*, every connected function runs.
Example: `planner.changed` rings whenever a task changes, and the Planner page
is connected to it, so its list redraws itself.

```python
self.planner.changed.connect(self.refresh)   # "when this rings, run refresh"
self.changed.emit()                           # ring it
```

**2. Settings.** Every option lives in `data/settings.json` and is read with a
dotted name: `settings.get("pet.scale")`. Changing one with `settings.set(...)`
saves the file and rings `settings.changed`.

**3. Saving data.** Tasks, alerts and memories are lists of dictionaries saved
as JSON files (`core/storage.py`). Notes are `.md` files. You can open all of
them in Notepad.

**4. Background jobs.** Anything slow (AI models, searching the disk,
reading the CPU temperature) runs with `run_in_background(work, when_done)`
from `core/background.py`, so the pet never freezes. `when_done(result,
error)` is called back on the main thread when the work is finished.

**5. Timers.** A `QTimer` calls a function every so often. The alert checker
uses one to look at every alert every few seconds; the pet uses one to redraw
itself about 30 times a second.

## Following One Sentence

"Remind me in 20 minutes to stretch":

1. `pet/chat_box.py` rings `sent` with the text.
2. `assistant/brain.py` `hear()` receives it.
3. AI off: `assistant/rules.py` `reminder()` recognizes it and
   `core/timeparse.py` turns "in 20 minutes" into a real time.
   AI on: `assistant/ai.py` asks the model, which answers with JSON naming
   the `add_reminder` action. (If that fails, the rules are used instead.)
4. `assistant/actions.py` `do_add_reminder()` saves a "once" alert through
   `services/alerts.py` and returns a `Reply`.
5. The brain rings `replied`; `pet/pet_controller.py` shows the text in the
   speech bubble with a happy pose.
6. 20 minutes later, the alert checker's timer finds the alert is due and
   rings `fired`; the pet controller shows it.

If Delta can't finish a request (no title, no time...), the `Reply` carries a
*draft*, and the pet opens `pet/quick_add.py` filled in with what it
understood. "Open my groceries note" works the same way: the draft names an
existing note, so the window opens with it loaded.

**Asking "are you sure?"** A `Reply` can also carry `confirm=(action, args)`
(see `do_delete_note`). The brain remembers it, and if your next sentence is
"yes" it runs that action again with `confirmed=True`.

**Finding the right title.** `core/matching.py` gives every note, task or
alert title a score for how well it matches what you typed, so small typos
and missing words still find the right one.

## The AI model

Delta works with **no AI model** using its own rules. On the Assistant page
you can turn on:

- **Ollama** (on this computer): `assistant/ollama_manager.py` finds Ollama,
  starts it if needed (the Ollama tray app, or `ollama serve`), and lists,
  downloads and removes models. Checking and listing use a plain web request
  to Ollama, so the status line works even if a package is missing;
  chatting, downloading and removing use the official `ollama` package.

The model only *chooses* an action from `ACTION_LIST` in
`assistant/actions.py`; Delta then does the work itself. The instructions
sent to the model (`build_instructions` in `assistant/ai.py`) include a few
worked examples and your note titles, which helps small models a lot, and
`clean_choice` fixes small slips in its answer. If the model only chats but
the rules see a clear request in your sentence, the rules win.

## Outside of Qt

Almost everything is PySide6. The exceptions, all in `services/monitor.py`:
idle time uses one Windows function through Python's built-in `ctypes`, and
the CPU temperature comes from a short PowerShell command. Delta only reads
these; it never controls other programs.
