# =====================================================================
# assistant/ollama_manager.py  -  running and managing Ollama
# =====================================================================
# Ollama (https://ollama.com) is a free program that runs AI models on
# YOUR computer, so nothing you type leaves the PC.
#
# Ollama works as a small "server": a program that waits in the
# background at http://localhost:11434 for requests. This file can:
#   * check whether Ollama is installed and whether its server is running
#   * start it if it isn't (and stop it again when Delta quits)
#   * list the models you have, download new ones, and remove them
#
# HOW DELTA TALKS TO OLLAMA
#   * Checking and listing models: a plain web request to
#     http://localhost:11434/api/tags, using Python's built-in urllib.
#     This works even before anything extra is installed, so the status
#     line can always tell you what is wrong.
#   * Chatting, downloading and removing models: the official "ollama"
#     Python package (installed by setup.bat).
#
# Model names look like "llama3.2" or "qwen2.5:3b". Browse them at
# https://ollama.com/library. Small models (1-4 GB) answer quickly.
#
# Everything slow runs on a worker thread (core/background.py), and the
# results come back through the doorbells (signals) below.
# =====================================================================

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from core.background import run_in_background

DOWNLOAD_PAGE = "https://ollama.com/download"
NO_PACKAGE = "The \"ollama\" Python package isn't installed. Close Delta and run setup.bat."

# How long Ollama keeps a model in memory after its last use. Ollama's own
# default is 5 minutes, after which the next question has to wait for the
# whole model to load from disk again (often 10-60 seconds).
KEEP_LOADED = "30m"

# Loading a model from disk can be slow on the first try, so the warm-up
# (see OllamaManager.warm_up) is allowed to wait this long.
LOAD_SECONDS = 300


def ollama_client(settings, timeout=None):
    # Gives back a connection to Ollama, using the official "ollama" package.
    # `timeout` is how many seconds to wait for an answer; normally the
    # "Wait for an answer" setting on the Assistant page.

    # Step 1: load the package here (not at the top of the file), so Delta
    #         still starts even if it isn't installed.
    try:
        import ollama
    except ImportError:
        raise RuntimeError(NO_PACKAGE)

    # Step 2: make the connection.
    if timeout is None:
        timeout = float(settings.get("ai.timeout_seconds", 180))
    address = settings.get("ai.ollama_url", "http://localhost:11434")
    return ollama.Client(host=address, timeout=timeout)


def model_names(settings):
    # Gives back the names of the models you have downloaded, in A-Z order,
    # e.g. ["llama3.2:latest"]. Raises an error if Ollama isn't answering.

    # Step 1: ask Ollama's /api/tags address for its list of models. (Only
    #         wait 3 seconds, so a server that isn't running fails quickly.)
    url = settings.get("ai.ollama_url", "http://localhost:11434").rstrip("/") + "/api/tags"
    with urllib.request.urlopen(url, timeout=3) as answer:
        data = json.loads(answer.read().decode("utf-8"))

    # Step 2: collect the names.
    names = []
    for model in data.get("models", []):
        names.append(model["name"])
    names.sort()
    return names


def same_model(name_a, name_b):
    # Gives back True if two names are the same model: 'llama3.2' and
    # 'llama3.2:latest' are the same, because ":latest" is the default.
    if ":" not in name_a:
        name_a = name_a + ":latest"
    if ":" not in name_b:
        name_b = name_b + ":latest"
    return name_a == name_b


def find_ollama_programs():
    # Gives back where Ollama is installed: (the tray app, the ollama.exe tool).
    # Either can be None. On Windows the tray app runs the server for you.

    # Step 1: Ollama's normal install folder.
    folder = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama"

    # Step 2: the tray app, if it's there.
    tray_app = None
    if (folder / "ollama app.exe").exists():
        tray_app = str(folder / "ollama app.exe")

    # Step 3: the "ollama" tool: on the PATH, or else in the install folder.
    tool = shutil.which("ollama")
    if tool is None and (folder / "ollama.exe").exists():
        tool = str(folder / "ollama.exe")
    return tray_app, tool


class OllamaManager(QObject):
    # Checks on, starts, and manages the models of Ollama.

    status_changed = Signal(str)       # a one-line status for the Assistant page
    models_changed = Signal(list)      # the list of model names
    progress = Signal(str, int)        # (what is happening, percent 0-100)
    job_finished = Signal(str, bool)   # (message, did it work?)

    def __init__(self, settings):
        # Sets up the starting state.
        super().__init__()
        self.settings = settings
        self.server_process = None     # set if WE started the server
        self.busy = False              # starting or downloading right now
        self.loaded_model = None       # the model we last loaded into memory
        # When a different model is picked, check that it's available.
        settings.changed.connect(self.on_setting_changed)

    def on_setting_changed(self, key, value):
        # Runs after any setting changes. If it was the chosen model, check again.
        if key == "ai.ollama_model":
            self.check()

    # ---------------- is it there? ----------------

    def check(self):
        # Finds out (on a worker thread) whether Ollama is running and which
        # models it has. report_check shows the answer.
        run_in_background(lambda: model_names(self.settings), self.report_check)

    def report_check(self, names, error):
        # Runs when check() is finished: updates the status line and model list.

        if error is None:
            # Step 1: Ollama answered. Show its models and a status line.
            self.models_changed.emit(names)
            status = self.describe_running(names)
            self.status_changed.emit(status)

            # Step 2: if everything is ready, load the model now (see warm_up).
            if status.startswith("Ready") and self.settings.get("ai.mode") == "ollama":
                self.warm_up()
            return

        # Step 3: Ollama didn't answer. Is it installed at all?
        self.models_changed.emit([])
        tray_app, tool = find_ollama_programs()
        if tray_app is None and tool is None:
            self.status_changed.emit("Ollama is not installed. Press \"Get Ollama…\".")
        else:
            self.status_changed.emit("Ollama is installed but not running. "
                                     "Press \"Start Ollama\".")

    def describe_running(self, names):
        # Gives back the status line to show when Ollama is running.

        # Step 1: no models downloaded yet.
        chosen = self.settings.get("ai.ollama_model", "")
        if len(names) == 0:
            return "Ollama is running, but has no models yet. Download one below."

        # Step 2: the chosen model isn't one of the downloaded ones.
        found = False
        for name in names:
            if same_model(name, chosen):
                found = True
        if not found:
            return (f"Ollama is running, but the model \"{chosen}\" isn't downloaded. "
                    "Pick one under \"Use model\" or download it below.")

        # Step 3: the Python package is missing.
        if importlib.util.find_spec("ollama") is None:
            return NO_PACKAGE

        # Step 4: all good.
        return f"Ready: Ollama is running with \"{chosen}\"."

    # ---------------- loading the model ----------------

    def warm_up(self):
        # Loads the chosen model into memory now, before you chat.
        # Ollama only loads a model (a few GB read from disk) the first time
        # it is asked something. Doing that now, in the background, means
        # your first message doesn't have to wait for it.

        # Step 1: nothing to do if no model is chosen, or it's already loaded.
        model = self.settings.get("ai.ollama_model", "")
        if not model or model == self.loaded_model:
            return
        self.loaded_model = model        # set now so we don't load it twice
        self.status_changed.emit(f"Loading \"{model}\" into memory… "
                                 "(chats may be slow until this finishes)")

        # Step 2: the loading job. An empty prompt makes Ollama load the
        #         model without answering anything.
        def load():
            # Runs on a worker thread: loads the model.
            ollama_client(self.settings, timeout=LOAD_SECONDS).generate(
                model=model, prompt="", keep_alive=KEEP_LOADED)
            return f"Ready: \"{model}\" is loaded."

        # Step 3: what to show when loading is finished.
        def when_done(message, error):
            # Runs back on the main thread: shows how loading went.
            if error:
                self.loaded_model = None     # let a later check try again
                message = f"Couldn't load \"{model}\": {error}"
            self.status_changed.emit(message)

        # Step 4: start it on a worker thread.
        run_in_background(load, when_done)

    # ---------------- starting and stopping ----------------

    def start_server(self):
        # Starts Ollama (the "Start Ollama" button), waits until it answers,
        # then checks it again.

        # Step 1: not twice at once, and only if Ollama is installed.
        if self.busy:
            return
        tray_app, tool = find_ollama_programs()
        if tray_app is None and tool is None:
            self.job_finished.emit("Ollama isn't installed. Press \"Get Ollama…\" first.", False)
            return

        # Step 2: start it on a worker thread (it can take a while).
        self.busy = True
        self.status_changed.emit("Starting Ollama…")
        run_in_background(lambda: self.start_and_wait(tray_app, tool), self.end_start)

    def start_and_wait(self, tray_app, tool):
        # Runs on a worker thread: launches Ollama if it isn't running yet,
        # then waits (up to 30 seconds) for it to answer.

        # Step 1: maybe it's already running.
        try:
            model_names(self.settings)
            return "Ollama was already running."
        except Exception:
            pass

        # Step 2: launch it without a console window. The tray app is the
        #         normal Windows way; otherwise run "ollama serve" ourselves.
        hidden = 0
        if sys.platform.startswith("win"):
            hidden = subprocess.CREATE_NO_WINDOW
        if tray_app:
            subprocess.Popen([tray_app], creationflags=hidden)
        else:
            self.server_process = subprocess.Popen(
                [tool, "serve"], creationflags=hidden,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        # Step 3: ask once a second whether it's answering yet.
        for second in range(30):
            time.sleep(1)
            try:
                model_names(self.settings)
                return "Ollama started."
            except Exception:
                continue
        raise RuntimeError("Ollama didn't answer after 30 seconds. Try opening the "
                           "Ollama app from the Start menu, then press \"Check again\".")

    def end_start(self, message, error):
        # Runs when start_and_wait is finished: reports how it went, and checks again.
        self.busy = False
        if error:
            self.job_finished.emit(error, False)
        else:
            self.job_finished.emit(message, True)
        self.check()

    def start_if_needed(self):
        # Called when Delta starts with the AI mode set to "ollama": starts
        # Ollama if it's installed but not running.

        def when_done(names, error):
            # Runs when we know whether Ollama answered.
            if error is None:
                self.check()             # already running: load the model
            else:
                tray_app, tool = find_ollama_programs()
                if tray_app or tool:
                    self.start_server()  # installed: start it

        run_in_background(lambda: model_names(self.settings), when_done)

    def stop_server(self):
        # Called when Delta quits: stops Ollama, but only if Delta started it.
        if self.server_process is not None:
            self.server_process.terminate()
            self.server_process = None

    # ---------------- models ----------------

    def download(self, name):
        # Downloads a model by name, reporting progress as it goes.

        # Step 1: not twice at once, and a name is needed.
        name = name.strip()
        if self.busy or not name:
            return
        self.busy = True
        self.status_changed.emit(f"Downloading {name}…")

        # Step 2: the download job. Ollama sends progress updates as it goes;
        #         each one is turned into a percent for the progress bar.
        def pull():
            # Runs on a worker thread: downloads the model.
            for step in ollama_client(self.settings).pull(name, stream=True):
                percent = 0
                if step.total:
                    percent = int((step.completed or 0) * 100 / step.total)
                self.progress.emit(step.status or "", percent)
            return f"Downloaded {name}."

        # Step 3: when it's done, use the new model.
        def when_done(message, error):
            # Runs back on the main thread when the download ends.
            if error is None:
                self.settings.set("ai.ollama_model", name)
            self.end_job(message, error)

        # Step 4: start it on a worker thread.
        run_in_background(pull, when_done)

    def remove(self, name):
        # Deletes a downloaded model from this computer (on a worker thread).

        def delete():
            # Runs on a worker thread: deletes the model.
            ollama_client(self.settings).delete(name)
            return f"Removed {name}."

        run_in_background(delete, self.end_job)

    def end_job(self, message, error):
        # Runs when a download or removal is finished: reports it, and checks again.
        self.busy = False
        self.progress.emit("", 0)
        if error:
            self.job_finished.emit(f"That didn't work: {error}", False)
        else:
            self.job_finished.emit(message, True)
        self.check()
