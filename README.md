# Delta

A desktop assistant that lives on your screen as a small pet. You talk to
it by typing; it keeps your planner, notes, alerts and files in order. The
dashboard (right-click the pet) is the detailed view.

## Start it

1. Install Python 3.10 or newer from python.org (tick "Add Python to PATH").
2. Double-click **setup.bat** once. It installs what Delta needs.
3. Double-click **Delta.pyw**. The pet appears in the bottom-right corner.

If nothing appears, run **Delta (debug).bat** to see the error (it is also
saved in `data\delta.log`). To make a stand-alone **Delta.exe**, run
**build_exe.bat**.

## Use it

| Do this               | What happens                          |
|-----------------------|---------------------------------------|
| Click the pet         | A chat box opens. Type and press Enter. |
| Drag the pet          | Moves it. It remembers where.          |
| Right-click the pet   | Open Dashboard / Quit Delta            |
| Click an alert        | Dismisses it                           |

Things to type: `add dentist tomorrow at 3pm`, `what's on today?`,
`remind me in 20 minutes to stretch`, `note: ideas for the garden`,
`remember that I like mornings`, `help`.

**HELP.md** (also the Help button in the dashboard) explains every page,
the alerts and the AI model.

## AI Disclaimer
Artificial Intelligence was used in the creation of this application. In whole, this was done to accelerate an already slow proccess to meet increasingly difficult deadlines. The sum total of use is as follows:
* The file architecture was mainly generated using ClaudeAI.
* Aproxamitly 60% of the code was generative based on predefined pseudocode.
* The remaining 40% of code was debugged using ClaudeAI to ensure efficiency and at least surface level understanding of extremely new concepts and frontend programming.

> Signed by Mark Rowley

## For Programmers

Read **HOW_IT_WORKS.md** first, then start in `main.py`. Every file begins
with a comment explaining what it does, and no function is longer than
about 45 lines.

```
main.py              Builds and Connects Everything
core/                Settings, File Saving, Background Jobs, Themes, Dates
services/            Planner, Notes, Alerts, Files, System Monitor
assistant/           Understanding What You Type
pet/                 Character Renderer, Speech Bubble, Chat Box, Quick-Edit window
pet/characters/      Character Models
dashboard/           Dashboard Window, Child Pages
data/                Delta's Persistent Data
HELP.md              User Help
HOW_IT_WORKS.md      How It All Works
```
