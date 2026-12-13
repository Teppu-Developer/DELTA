# =====================================================================
# dashboard/assistant_page.py
# The Assistant page (the AI model and Delta's memory).
# =====================================================================
#   AI model   Off (just the built-in rules) or Ollama (a model on this
#              computer). Also the personality,
#              how long to wait for an answer, and a Test button.
#   Ollama     only shows in Ollama mode: is it running, which models you
#              have, download a new one or remove one.
#   Memory     the facts Delta remembers about you. You can add, delete,
#              or forget everything.
#
# The slow Ollama stuff (starting it, downloading) happens in the
# OllamaManager (assistant/ollama_manager.py). It emits signals when
# something happens and this page updates.
# =====================================================================

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QFormLayout, QLineEdit, QListWidget,
                               QListWidgetItem, QProgressBar, QRadioButton, QScrollArea,
                               QVBoxLayout, QWidget)

from assistant import ai
from assistant.ollama_manager import DOWNLOAD_PAGE, same_model
from core.background import run_in_background
from dashboard.widgets import (Page, SettingNumberBox, ask_yes_no, button, card, label,
                               row)

# The two AI modes: (the value saved in settings, the text on the button)
MODES = [("off", "Off: use Delta's built-in rules (works offline)"),
         ("ollama", "Ollama: a model on this computer (private)")]


class AssistantPage(Page):
    # The Assistant page: the AI model, Ollama, and Delta's memory.

    title = "Assistant"

    def build(self):
        # Makes the page's sections and connects them to the OllamaManager.

        # Step 1: the three sections, in a scroll area in case the window is small.
        self.settings = self.delta.settings
        self.ollama = self.delta.ollama
        inside = QWidget()
        inside.setObjectName("Page")
        sections = QVBoxLayout(inside)
        sections.setContentsMargins(0, 0, 8, 0)
        self.ollama_card = self.build_ollama_card()
        sections.addWidget(self.build_mode_card())
        sections.addWidget(self.ollama_card)
        sections.addWidget(self.build_memory_card())
        sections.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(inside)
        self.content.addWidget(scroll, 1)

        # Step 2: update the page when the OllamaManager rings its doorbells.
        self.ollama.status_changed.connect(self.ollama_status.setText)
        self.ollama.models_changed.connect(self.show_models)
        self.ollama.progress.connect(self.show_progress)
        self.ollama.job_finished.connect(self.show_job_result)

        # Step 3: only show the Ollama section in Ollama mode.
        self.show_mode_cards()

    # ---------------- which model ----------------

    def build_mode_card(self):
        # Makes the "AI model" section: Off / Ollama, personality, wait time, Test.

        # Step 1: one round button per mode, in a group so only one can be picked.
        box, layout = card()
        layout.addWidget(label("AI model", "Heading"))
        self.mode_buttons = QButtonGroup(self)
        number = 0
        for mode_info in MODES:
            mode = mode_info[0]
            text = mode_info[1]
            choice = QRadioButton(text)
            if self.settings.get("ai.mode") == mode:
                choice.setChecked(True)
            self.mode_buttons.addButton(choice, number)
            layout.addWidget(choice)
            number = number + 1
        # idToggled gives the button's number and whether it was turned on or off
        self.mode_buttons.idToggled.connect(self.mode_toggled)

        # Step 2: the personality, and how long to wait for an answer.
        self.personality = QLineEdit(self.settings.get("ai.personality"))
        self.personality.editingFinished.connect(self.save_personality)
        self.wait_seconds = SettingNumberBox(self.settings, "ai.timeout_seconds", 15, 600,
                                             " seconds")
        self.wait_seconds.setSingleStep(15)
        form = QFormLayout()
        form.addRow("Personality", self.personality)
        form.addRow("Wait for an answer", self.wait_seconds)
        layout.addLayout(form)

        # Step 3: the Test button and its result.
        self.test_result = label("", "Muted")
        layout.addLayout(row([button("Test", self.test_model), self.test_result, None]))
        return box

    def save_personality(self):
        # Saves the personality text when you finish typing it.
        self.settings.set("ai.personality", self.personality.text())

    def mode_toggled(self, number, on):
        # Runs when a mode button is turned on or off. Only the one turned on matters.
        if on:
            self.choose_mode(MODES[number][0])

    def choose_mode(self, mode):
        # Saves the chosen mode, and checks Ollama if that was chosen.
        self.settings.set("ai.mode", mode)
        self.show_mode_cards()
        if mode == "ollama":
            self.ollama.check()

    def show_mode_cards(self):
        # Only show the Ollama box in Ollama mode.
        mode = self.settings.get("ai.mode")
        if mode == "ollama":
            self.ollama_card.setVisible(True)
        else:
            self.ollama_card.setVisible(False)

    def test_model(self):
        # The Test button: asks the model a tiny question.

        # Step 1: the built-in rules need no test.
        if self.settings.get("ai.mode") == "off":
            self.test_result.setText("The built-in rules are always ready.")
            return
        # Step 2: ask on a worker thread so the dashboard doesn't freeze.
        self.test_result.setText("Testing…")
        run_in_background(self.run_test, self.show_test_result)

    def run_test(self):
        # Runs on the worker thread: asks the model, and gives back the result text.
        return ai.test_connection(self.settings)

    def show_test_result(self, result, error):
        # Runs back on the main thread: shows how the test went.
        if error:
            self.test_result.setText(error)
        else:
            self.test_result.setText(result)

    # ---------------- Ollama ----------------

    def build_ollama_card(self):
        # Makes the Ollama section.

        # Step 1: the status lines, and the Start / Get / Check buttons.
        box, layout = card()
        layout.addWidget(label("Ollama", "Heading"))
        self.ollama_status = label("Checking…")
        self.job_result = label("", "Muted")      # shows how the last button press went
        layout.addWidget(self.ollama_status)
        layout.addWidget(self.job_result)
        layout.addLayout(row([button("Start Ollama", self.ollama.start_server),
                              button("Get Ollama…", self.open_download_page),
                              button("Check again", self.ollama.check), None]))
        # Step 2: the model in use (with Remove).
        self.model_choice = QComboBox()
        self.model_choice.currentTextChanged.connect(self.model_picked)
        layout.addLayout(row([label("Use model"), self.model_choice,
                              button("Remove", self.remove_model, "Danger"), None]))
        # Step 3: downloading a new model, with a progress bar.
        self.new_model = QLineEdit()
        self.new_model.setPlaceholderText("Model name, e.g. llama3.2 or qwen2.5:3b")
        self.progress_bar = QProgressBar()
        self.progress_bar.hide()                  # only shows while downloading
        download_row = row([self.new_model, button("Download", self.download_model, "Primary")])
        download_row.setStretch(0, 1)
        layout.addLayout(download_row)
        layout.addWidget(self.progress_bar)
        return box

    def open_download_page(self):
        # The "Get Ollama…" button: opens Ollama's download page in your browser.
        QDesktopServices.openUrl(QUrl(DOWNLOAD_PAGE))

    def model_picked(self, name):
        # Saves the model you picked in the list.
        if name:
            self.settings.set("ai.ollama_model", name)

    def show_models(self, names):
        # Fills the model list and selects the model in the settings.
        # If that model isn't downloaded, it uses the first one instead.

        # Step 1: refill the list (signals off, so refilling doesn't save anything).
        chosen = self.settings.get("ai.ollama_model")
        self.model_choice.blockSignals(True)
        self.model_choice.clear()
        self.model_choice.addItems(names)

        # Step 2: find the chosen model in the list.
        match = None
        for name in names:
            if same_model(name, chosen):
                match = name
                break
        # Step 3: select it, or switch to the first model if it isn't there.
        if match is not None:
            self.model_choice.setCurrentText(match)
        elif len(names) > 0:
            self.settings.set("ai.ollama_model", names[0])
            self.ollama.check()                   # update the status line
        self.model_choice.blockSignals(False)

    def show_job_result(self, message, ok):
        # Shows how Start / Download / Remove went.
        if ok:
            self.job_result.setText("✔ " + message)
        else:
            self.job_result.setText("✖ " + message)

    def download_model(self):
        # The Download button: starts downloading the typed model name.
        if self.new_model.text().strip() == "":
            self.job_result.setText("Type a model name first, e.g. llama3.2")
            return
        self.job_result.setText("")
        self.ollama.download(self.new_model.text())
        self.progress_bar.show()

    def show_progress(self, status, percent):
        # Updates the download bar and status. An empty status means it's finished.
        if status:
            self.progress_bar.setVisible(True)
        else:
            self.progress_bar.setVisible(False)
        self.progress_bar.setValue(percent)
        if status:
            self.ollama_status.setText("Downloading: " + status + " (" + str(percent) + "%)")

    def remove_model(self):
        # The Remove button: asks, then deletes the selected model.
        name = self.model_choice.currentText()
        if name == "":
            return
        if ask_yes_no(self, "Remove the model \"" + name + "\" from this computer?"):
            self.ollama.remove(name)

    # ---------------- memory ----------------

    def build_memory_card(self):
        # Makes the Memory section: the facts list, an Add row, and buttons.
        box, layout = card()
        layout.addWidget(label("Memory", "Heading"))
        self.fact_list = QListWidget()
        self.fact_list.setFixedHeight(140)
        layout.addWidget(self.fact_list)
        self.new_fact = QLineEdit()
        self.new_fact.setPlaceholderText("Something Delta should remember about you…")
        self.new_fact.returnPressed.connect(self.add_fact)
        add_row = row([self.new_fact, button("Add", self.add_fact)])
        add_row.setStretch(0, 1)
        layout.addLayout(add_row)
        layout.addLayout(row([button("Delete selected", self.delete_fact),
                              button("Clear conversation", self.clear_conversation), None,
                              button("Forget everything", self.forget_everything, "Danger")]))
        return box

    def add_fact(self):
        # The Add button (or Enter): remembers the typed fact.
        fact = self.new_fact.text().strip()
        if fact != "":
            self.delta.brain.memory.add({"fact": fact})
            self.new_fact.clear()
            self.refresh()

    def delete_fact(self):
        # The "Delete selected" button: forgets the selected fact.
        item = self.fact_list.currentItem()
        if item is not None:
            # the fact's id is saved in the list item
            self.delta.brain.memory.remove(item.data(Qt.ItemDataRole.UserRole))
            self.refresh()

    def clear_conversation(self):
        # The "Clear conversation" button: forgets the recent lines the AI sees.
        self.delta.brain.conversation = []

    def forget_everything(self):
        # The "Forget everything" button: asks, then forgets all facts and the conversation.
        if ask_yes_no(self, "Forget every remembered fact and the conversation?"):
            self.delta.brain.memory.items = []
            self.delta.brain.memory.save()
            self.clear_conversation()
            self.refresh()

    def refresh(self):
        # Redraws the list of facts, and checks Ollama again if it's being used.
        self.fact_list.clear()
        for item in self.delta.brain.memory.items:
            entry = QListWidgetItem(item["fact"])
            entry.setData(Qt.ItemDataRole.UserRole, item["id"])
            self.fact_list.addItem(entry)
        if self.settings.get("ai.mode") == "ollama":
            self.ollama.check()
