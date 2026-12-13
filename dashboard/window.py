# =====================================================================
# dashboard/window.py
# The dashboard window.
# =====================================================================
# It has a menu on the left and the page you picked on the right.
# Each menu button shows one page. The pages are in a QStackedWidget,
# which is like a stack of cards where you only see the top one.
# At the bottom of the menu there's a status line and a Help button.
#
# Closing the window just hides it. The pet keeps running and you can
# open the dashboard again by right-clicking the pet.
# =====================================================================

from PySide6.QtWidgets import (QButtonGroup, QDialog, QHBoxLayout, QMainWindow, QPushButton,
                               QStackedWidget, QTextBrowser, QVBoxLayout, QWidget)

from core import paths
from dashboard.alerts_page import AlertsPage
from dashboard.appearance_page import AppearancePage
from dashboard.assistant_page import AssistantPage
from dashboard.files_page import FilesPage
from dashboard.notes_page import NotesPage
from dashboard.planner_page import PlannerPage
from dashboard.settings_page import SettingsPage
from dashboard.widgets import button, label

# The menu buttons: (text on the button, the page it opens), in order.
PAGES = [
    ("📅  Planner", PlannerPage),
    ("📝  Notes", NotesPage),
    ("🔔  Alerts", AlertsPage),
    ("📁  Files", FilesPage),
    ("🎨  Appearance", AppearancePage),
    ("🧠  Assistant", AssistantPage),
    ("⚙  Settings", SettingsPage),
]


class DashboardWindow(QMainWindow):
    # The dashboard: a menu on the left, and the chosen page on the right.

    def __init__(self, delta):
        # Builds the window and shows the first page.

        # Step 1: the window's title and size.
        super().__init__()
        self.delta = delta
        self.setWindowTitle("Delta")
        self.resize(940, 640)
        self.setMinimumSize(820, 560)

        # Step 2: the stack of pages, and the menu (which also makes the pages).
        self.stack = QStackedWidget()
        self.pages = []
        self.menu_buttons = QButtonGroup(self)    # only one menu button can be pressed at a time
        sidebar = self.build_sidebar()

        # Step 3: the menu on the left, the pages on the right.
        middle = QWidget()
        layout = QHBoxLayout(middle)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(sidebar)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(middle)

        # Step 4: keep the status line up to date, and show the first page.
        delta.planner.changed.connect(self.update_status)
        self.show_page(0)

    def build_sidebar(self):
        # Makes the menu on the left, and makes every page. Gives back the menu.

        # Step 1: the menu's box and its "Delta" title.
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(200)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 16, 12, 12)
        layout.setSpacing(4)
        layout.addWidget(label("Delta", "AppTitle"))

        # Step 2: for each page: make the page, and a menu button with the
        #         same number as the page.
        number = 0
        for page_info in PAGES:
            text = page_info[0]
            page_class = page_info[1]
            page = page_class(self.delta)
            self.pages.append(page)
            self.stack.addWidget(page)
            menu_button = QPushButton(text)
            menu_button.setObjectName("NavButton")
            menu_button.setCheckable(True)
            # give the button the same number as its page
            self.menu_buttons.addButton(menu_button, number)
            layout.addWidget(menu_button)
            number = number + 1
        # Step 3: clicking a menu button shows the page with its number.
        self.menu_buttons.idClicked.connect(self.show_page)

        # Step 4: the status line and Help button at the bottom.
        layout.addStretch()
        self.status = label("", "StatusLine")
        layout.addWidget(self.status)
        layout.addWidget(button("❔  Help", self.show_help))
        return sidebar

    def show_page(self, number):
        # Shows a page and refreshes it.
        self.menu_buttons.button(number).setChecked(True)
        self.stack.setCurrentIndex(number)
        self.pages[number].refresh()
        self.update_status()

    def update_status(self):
        # Updates the little status line at the bottom of the menu.
        total, done = self.delta.planner.today_progress()
        temp = self.delta.monitor.cpu_temp
        text = "Today: " + str(done) + " of " + str(total) + " done"
        if temp is not None:
            text = text + "\nCPU: " + str(round(temp)) + "°C"
        self.status.setText(text)

    def show_help(self):
        # Opens HELP.md in a window so you can read it.

        # Step 1: a window with a viewer that understands markdown.
        dialog = QDialog(self)
        dialog.setWindowTitle("Delta Help")
        dialog.resize(640, 560)
        viewer = QTextBrowser()
        viewer.setOpenExternalLinks(True)
        # Step 2: show HELP.md (or say it's missing).
        help_file = paths.program_folder() / "HELP.md"
        if help_file.exists():
            viewer.setMarkdown(help_file.read_text(encoding="utf-8"))
        else:
            viewer.setMarkdown("HELP.md is missing from the program folder.")
        layout = QVBoxLayout(dialog)
        layout.addWidget(viewer)
        dialog.show()
