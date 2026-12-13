# Delta Help

## Talking to the pet

Click the pet and type. Some things to try:

- `Add dentist tomorrow at 3pm` · `Schedule a meeting with Sam friday at 2pm`
- `What's on today?` · `Mark dentist done` · `Delete the dentist task`
- `Remind me in 20 minutes to stretch` · `Remind me every day at 9am to take vitamins`
- `Urgent reminder at 5pm call mom` (urgent = high priority, critical = critical)
- `Note: Groceries: eggs, milk` · `Add bread to my groceries note` · `Find notes about eggs`
- `Show my notes` · `Open my groceries note` · `Pull up the note about the party`
- `Delete my groceries note` (Delta asks first; answer `Yes`)
- `Set a timer for 10 minutes` · `I'm done with the laundry` · `What do I have friday?`
- `Recent files` · `Find pictures named beach`
- `Remember that I prefer mornings` · `What do you remember` · `Forget mornings`
- `Turn off the water alert` · `List alerts` · `How hot is my cpu`

Drag the pet to move it. Right-click it for the dashboard or to quit.

Delta doesn't need exact titles: "Open my shoping list" still finds
"Shopping List". If it can't find a note, it lists the ones you have.

**Opening a note.** "Open my groceries note" shows the note in the speech
bubble and opens it in the **Quick Add** window, where you can change it and
press **Save**, or press **Delete note**. You can also switch the window to
*Note* and pick any note under *Which note*.

**When Delta needs a Hand.** If Delta can't fully work something out (no
title, a repeating task, a reminder without a time), it opens a small
**Quick Add** window next to itself, filled in with what it understood. Fix
it and press **Save**, or **Cancel** (Esc). Nothing is saved until you press
Save.

## Alerts

| Priority | What the pet does |
|---|---|
| Trivial | Pings and hops. Click it within the waiting time to see the message; otherwise it is dropped. |
| Low | A quiet speech bubble that fades away. |
| Normal | A ping and a bubble that fades away. |
| High | A ping and a bubble that stays until you click. |
| Critical | Alarm sound; the pet jumps to the middle of the screen, grows and shakes until you click it. |

Clicking the pet or its bubble always dismisses an alert.

**The five standard alerts** (edit, switch off or delete them on the Alerts page):

| Alert | Goes off |
|---|---|
| Take a Break | after 60 minutes of work without a 10 minute break |
| CPU Running Hot | when the CPU is above 85 °C (At most every 5 minutes) |
| Drink Water | 2 hours after Delta starts, once a day |
| Stay on Task | at 2 PM, if more than half of today's tasks are unfinished |
| Positive Message | 30 minutes after Delta starts, once a day (Trivial) |

**Alerts page.** Tick or untick an alert to switch it on or off. Pick one to
edit it on the right: Name, Priority, *When* (the trigger) and its numbers,
and the messages, one per line (one is chosen at random). 

**Test** shows the alert right away. 

**Restore standard alerts** puts the five standard alerts
back as they first were.

Messages can contain these, which are filled in when the alert goes off:
`{minutes}` (minutes worked), `{temp}` (CPU temperature), `{total}`,
`{remaining}` (today's tasks) and `{name}` (your name).

**CPU Temperature.** Windows doesn't offer a reliable CPU temperature by
itself. Delta reads it from LibreHardwareMonitor if that is running
(accurate), otherwise from Windows' thermal zone (rough, missing on some
PCs). If neither works, the CPU alert simply never goes off. The current
reading shows at the bottom of the dashboard menu.

## Dashboard Pages

**Planner.** Type a task in the top row, pick a day (and a time, if you
tick *at*), and press **Add**. Use **Today / Upcoming / Past / All** to choose
what the list shows. Tick a task to mark it done; double-click it to edit it
in the top row. Past tasks are deleted after a few days (Settings).

**Notes.** Notes are written in markdown: `# Heading`, `**bold**`,
`*italic*`, `- list item`. **Preview** shows the formatted note, **Edit** goes
back. Save with the **Save** button or Ctrl+S. **Cover picture…** adds a
picture at the top of a note (a copy is kept, so you can delete the original).
Notes are ordinary `.md` files in `data\notes\`.

**Files.** *Recent* shows the files you opened most recently in any program.
*Search* looks in the folders you add under *Search in these folders*, by
file name. Double-click any file to open
it. Searching a whole drive can take a while; it stops at 200 results.

**Appearance.** Pick a theme and press **Use this theme** (or double-click).
Pick a character (Triangle or Crow) to see it move; choose a *Preview state* to see how it
acts each state out, then press **Use this character**. Below that: the
pet's size, opacity, volume, staying on top, floating and sounds.

**Assistant.** Choose how Delta understands you (see below), and see what it
remembers. Facts can be added, deleted, or all forgotten. **Clear
conversation** makes the AI model forget the recent chat.

**Settings.** Your name, the pet's name, how long past tasks are kept,
and switching all alerts off. **Timers** lists every
timer in Delta; **Restore default timers** resets them. **Open data folder** shows where everything is saved.

## The AI Model

Delta always understands the phrases above, offline, with no AI. An AI model
lets it understand much freer wording. Turn one on on the **Assistant** page:

**Ollama (on this computer, private).**

1. Install Ollama from https://ollama.com/download (or press **Get Ollama…**).
2. Make sure you ran **setup.bat** (it installs the `ollama` Python package).
3. Choose *Ollama* on the Assistant page. Delta starts Ollama for you if it
   isn't running (or press **Start Ollama**; it takes up to 30 seconds).
4. Type a model name and press **Download**, e.g. `llama3.2` (2 GB) or
   `qwen2.5:3b`. Browse models at https://ollama.com/library. Small models
   answer faster. A downloaded model becomes the one in use.
5. Press **Test**.

The line under *Ollama* always says what's wrong, if anything: not
installed, not running, the Python package missing, or the chosen model not
downloaded. The line below it shows the result of the last button you
pressed. The first answer after starting can be slow while the model loads.
If the model fails while you're talking to the pet, the pet says so once and
uses its built-in rules instead.

The model can only choose from Delta's own list of actions, and if it fails
or is unreachable Delta falls back to its built-in rules.

## Where Your Things Are Saves

Everything is in the `data` folder next to the program: settings, tasks,
alerts, memory, notes, themes and sounds. Copy that
folder to back up Delta. Replace `data\sounds\ping.wav` or `alarm.wav` with
your own `.wav` files to change the sounds.
