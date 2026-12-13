# =====================================================================
# core/paths.py  -  where Delta keeps its files
# =====================================================================
# Every file Delta saves lives in ONE folder called "data", right next to
# the program. That makes Delta easy to back up or move: copy the folder.
#
#   data/settings.json        all your settings
#   data/tasks.json           planner tasks
#   data/alerts.json          alerts
#   data/memory.json          things the assistant remembers
#   data/theme.json           which color theme is in use
#   data/notes/               one markdown (.md) file per note
#   data/notes/covers/        cover pictures for notes
#   data/sounds/              ping.wav and alarm.wav
#   data/delta.log            error messages, if anything goes wrong
#
# No other file in Delta builds a folder path by hand. It asks here.
# =====================================================================

import sys
from pathlib import Path


def program_folder():
    # Gives back the folder Delta is running from.

    # Step 1: when Delta is packed into Delta.exe, Python sets sys.frozen.
    #         In that case the program folder is wherever the .exe is.
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent

    # Step 2: otherwise this file is inside "core", so the program
    #         folder is one level up from the "core" folder.
    return Path(__file__).resolve().parent.parent


def data_folder():
    # Gives back the "data" folder, and makes it if it isn't there yet.

    # Step 1: the data folder sits inside the program folder.
    folder = program_folder() / "data"

    # Step 2: make it (does nothing if it already exists).
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def sub_folder(*names):
    # Gives back a folder inside "data", e.g. sub_folder("notes", "covers"),
    # and makes it if it isn't there yet.

    # Step 1: join the names onto the data folder: data/notes/covers.
    folder = data_folder().joinpath(*names)

    # Step 2: make it (does nothing if it already exists).
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def data_file(name):
    # Gives back the path of a file directly inside "data",
    # e.g. data_file("tasks.json"). The file itself is not created.
    return data_folder() / name
