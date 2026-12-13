# =====================================================================
# dashboard/files_page.py
# The Files page.
# =====================================================================
# It has two tabs:
#   Recent   the files you opened most recently
#   Search   look for files by name in the
#            folders listed under "Search in these folders"
# Double-click a file to open it.
#
#   * Recent loads on a worker thread, so the page never freezes. It
#     reloads whenever the page is shown, every 20 seconds while you are
#     looking at it, and when you press Refresh. A line above the list
#     says where the files come from.
#   * Search shows results WHILE it is still searching (the page checks
#     for new ones about 6 times a second), says which folder it is in,
#     and can be stopped. Starting a new search stops the old one.
# =====================================================================

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QComboBox, QFileDialog, QLineEdit, QListWidget,
                               QListWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from core.background import run_in_background
from dashboard.widgets import Page, button, label, row
from services import files

RECENT_RELOAD_SECONDS = 20        # how often Recent reloads while you look at it
SEARCH_UPDATE_MS = 150            # how often new search results are shown

TURN_ON_HISTORY = ("Windows isn't keeping a list of the files you open, so these are the "
                   "files changed most recently instead. To see opened files here, turn on "
                   "Settings → Personalization → Start → \"Show recently opened items in "
                   "Start, Jump Lists, and File Explorer\".")


def open_clicked_file(item):
    # Opens the file that was double-clicked. Its path is saved in the item.
    files.open_file(item.data(Qt.ItemDataRole.UserRole))


def file_list():
    # Makes and gives back a list where double-clicking a file opens it.
    widget = QListWidget()
    widget.itemDoubleClicked.connect(open_clicked_file)
    return widget


def add_items(widget, found):
    # Adds files to a list. Each line shows the name, with the full path under it.
    for file in found:
        item = QListWidgetItem(file["name"] + "\n" + file["path"])
        item.setData(Qt.ItemDataRole.UserRole, file["path"])     # saved for double-clicking
        item.setToolTip(file["path"])
        widget.addItem(item)


class FilesPage(Page):
    # The Files page: recent files, and searching for files.

    title = "Files"

    def build(self):
        # Makes the page's widgets and timers.

        # Step 1: the two tabs.
        tabs = QTabWidget()
        tabs.addTab(self.build_recent_tab(), "Recent")
        tabs.addTab(self.build_search_tab(), "Search")
        self.content.addWidget(tabs, 1)

        # Step 2: Recent: a timer that reloads it while the page is showing.
        self.recent_loading = False        # a load is running on a worker thread
        self.recent_shown = None           # the paths on screen now (to skip redraws)
        self.reload_timer = QTimer(self)
        self.reload_timer.timeout.connect(self.load_recent)

        # Step 3: Search: a timer that shows new results while it runs.
        self.active_search = None          # the files.Search running now (or None)
        self.shown_results = 0             # how many of its results are on screen
        self.search_timer = QTimer(self)
        self.search_timer.timeout.connect(self.show_search_progress)

    # ---------------- building the tabs ----------------

    def build_recent_tab(self):
        # Makes the Recent tab: a status line, the list, and a Refresh button.
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.recent_status = label("Loading…", "Muted")
        layout.addWidget(self.recent_status)
        self.recent_list = file_list()
        layout.addWidget(self.recent_list, 1)
        layout.addLayout(row([None, button("Refresh", self.load_recent)]))
        return tab

    def build_search_tab(self):
        # Makes the Search tab: the search row, the results, and the folders.

        # Step 1: words box, type box, Search and Stop.
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.words_box = QLineEdit()
        self.words_box.setPlaceholderText("Words in the file name…")
        self.words_box.returnPressed.connect(self.search)
        self.type_box = QComboBox()
        for type_name in files.FILE_TYPES:
            self.type_box.addItem(type_name)
        search_button = button("Search", self.search, "Primary")
        self.stop_button = button("Stop", self.stop_search)
        self.stop_button.setEnabled(False)
        search_row = row([self.words_box, self.type_box, search_button, self.stop_button])
        search_row.setStretch(0, 1)
        layout.addLayout(search_row)

        # Step 2: the result count and the results.
        self.result_count = label("", "Muted")
        self.results = file_list()
        layout.addWidget(self.result_count)
        layout.addWidget(self.results, 2)

        # Step 3: the folders to search in, with Add and Remove buttons.
        layout.addWidget(label("Search in these folders", "Heading"))
        self.folder_list = QListWidget()
        self.folder_list.setMaximumHeight(110)
        layout.addWidget(self.folder_list)
        layout.addLayout(row([button("Add folder…", self.add_folder),
                              button("Remove folder", self.remove_folder), None]))
        return tab

    # ---------------- showing and hiding the page ----------------

    def refresh(self):
        # Called by the dashboard when this page is shown: show the folders.
        self.show_folders()

    def showEvent(self, event):
        # Qt calls this when the page appears: load Recent, and keep
        # reloading it every 20 seconds.
        super().showEvent(event)
        self.load_recent()
        self.reload_timer.start(RECENT_RELOAD_SECONDS * 1000)

    def hideEvent(self, event):
        # Qt calls this when the page disappears: stop reloading Recent.
        super().hideEvent(event)
        self.reload_timer.stop()

    # ---------------- recent files ----------------

    def load_recent(self):
        # Starts loading the Recent list on a worker thread (it can be slow).

        # Step 1: only one load at a time.
        if self.recent_loading:
            return
        self.recent_loading = True

        # Step 2: start it; show_recent runs when it's done.
        count = int(self.delta.settings.get("files.recent_count", 10))
        folders = list(self.delta.settings.get("files.search_folders", []))
        run_in_background(lambda: files.recent_report(count, folders), self.show_recent)

    def show_recent(self, report, error):
        # Runs back on the main thread when loading is done: shows the files.
        self.recent_loading = False

        # Step 1: something went wrong.
        if error:
            self.recent_status.setText("Couldn't read the recent files: " + error)
            return

        # Step 2: redraw the list, but only if it changed (so it doesn't
        #         flicker every 20 seconds).
        found = report["files"]
        paths = []
        for file in found:
            paths.append(file["path"])
        if paths != self.recent_shown:
            self.recent_shown = paths
            self.recent_list.clear()
            add_items(self.recent_list, found)

        # Step 3: say where the files came from.
        if not found:
            self.recent_status.setText("No recent files to show yet.")
        elif report["source"] == "opened":
            self.recent_status.setText("Files you opened recently, newest first "
                                       "(from File Explorer's history).")
        else:
            self.recent_status.setText(TURN_ON_HISTORY)

    # ---------------- searching ----------------

    def search(self):
        # The Search button (or Enter): starts a search on a worker thread.

        # Step 1: there must be folders to search.
        folders = self.delta.settings.get("files.search_folders", [])
        if len(folders) == 0:
            self.result_count.setText("Add a folder below first.")
            return

        # Step 2: stop any search that's still running (one at a time).
        self.stop_search(quietly=True)

        # Step 3: make the search, and clear the old results.
        search = files.Search(folders, self.words_box.text(), self.type_box.currentText())
        self.active_search = search
        self.shown_results = 0
        self.results.clear()
        self.result_count.setText("Searching…")
        self.stop_button.setEnabled(True)

        # Step 4: start the timer that shows results as they come in.
        self.search_timer.start(SEARCH_UPDATE_MS)

        # Step 5: run the search on a worker thread.
        def when_done(found, error):
            # Runs back on the main thread when the search ends.
            self.search_finished(search, error)

        run_in_background(search.run, when_done)

    def show_search_progress(self):
        # Runs about 6 times a second: puts new results on screen, and says
        # where the search is looking.

        # Step 1: nothing to do if no search is running.
        search = self.active_search
        if search is None:
            return

        # Step 2: add the results we haven't shown yet.
        new = search.results[self.shown_results:]
        if new:
            add_items(self.results, new)
            self.shown_results = self.shown_results + len(new)

        # Step 3: say how it's going.
        if not search.finished:
            self.result_count.setText(f"Searching… {self.shown_results} found so far "
                                      f"(looking in {search.folder})")

    def search_finished(self, search, error):
        # Runs when a search has ended (or was stopped): shows the final count.

        # Step 1: ignore an old search that was replaced by a newer one.
        if search is not self.active_search:
            return

        # Step 2: show the last few results, and stop the timer.
        self.show_search_progress()
        self.search_timer.stop()
        self.stop_button.setEnabled(False)
        self.active_search = None

        # Step 3: say how it ended.
        if error:
            self.result_count.setText("The search stopped with a problem: " + error)
            return
        text = f"{self.shown_results} file(s) found"
        if search.hit_limit:
            text = text + f" (stopped at the limit of {files.MAX_RESULTS})"
        elif search.cancelled():
            text = text + " (stopped)"
        self.result_count.setText(text + ".")

    def stop_search(self, quietly=False):
        # Stops the running search (the Stop button, or a new search starting).
        # quietly=True also forgets it at once, so its results are ignored.
        if self.active_search is not None:
            self.active_search.cancel()
            if quietly:
                self.active_search = None
                self.search_timer.stop()
                self.stop_button.setEnabled(False)

    # ---------------- folders ----------------

    def show_folders(self):
        # Shows the list of folders to search in.
        self.folder_list.clear()
        for folder in self.delta.settings.get("files.search_folders", []):
            self.folder_list.addItem(folder)

    def add_folder(self):
        # The Add folder button: asks for a folder and adds it to the list.
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder to search")
        folders = self.delta.settings.get("files.search_folders", [])
        if folder and folder not in folders:
            new_folders = list(folders)
            new_folders.append(folder)
            self.delta.settings.set("files.search_folders", new_folders)
            self.show_folders()

    def remove_folder(self):
        # The Remove folder button: takes the selected folder off the list.
        item = self.folder_list.currentItem()
        if item is None:
            return
        folders = self.delta.settings.get("files.search_folders", [])
        new_folders = []
        for folder in folders:
            if folder != item.text():
                new_folders.append(folder)
        self.delta.settings.set("files.search_folders", new_folders)
        self.show_folders()
