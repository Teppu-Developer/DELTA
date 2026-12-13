# =====================================================================
# dashboard/notes_page.py
# The Notes page.
# =====================================================================
#   left:   a search box and the list of notes (newest at the top)
#   right:  the note you picked: cover picture, title and text.
#           "Edit" lets you type the markdown and "Preview" shows it
#           formatted (headings, bold, lists...).
#   bottom: New, Save (or Ctrl+S), Cover picture, Delete
# =====================================================================

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QFileDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPlainTextEdit, QStackedWidget, QTextBrowser, QVBoxLayout)

from dashboard.widgets import Page, ask_yes_no, button, row


class NotesPage(Page):
    # The Notes page: a list of notes on the left, the open note on the right.

    title = "Notes"

    def build(self):
        # Makes the page's widgets.

        # Step 1: the starting state.
        self.notes = self.delta.notes
        self.current_id = None                  # the id of the note that is showing

        # Step 2: the left side: a search box over the list of notes.
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Search notes…")
        self.search_box.textChanged.connect(self.refresh)
        self.note_list = QListWidget()
        self.note_list.setFixedWidth(220)
        self.note_list.currentItemChanged.connect(self.open_selected)
        left = QVBoxLayout()
        left.addWidget(self.search_box)
        left.addWidget(self.note_list, 1)

        # Step 3: the right side: cover picture, title, Edit/Preview buttons,
        #         and the text area. The text area is a "stacked widget"
        #         that shows either the editor or the formatted preview.
        self.cover = QLabel()
        self.cover.setFixedHeight(110)
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover.hide()
        self.title_box = QLineEdit()
        self.title_box.setPlaceholderText("Title")
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText("Write in markdown: # Heading, **bold**, - list")
        self.preview = QTextBrowser()
        self.text_area = QStackedWidget()
        self.text_area.addWidget(self.editor)
        self.text_area.addWidget(self.preview)
        right = QVBoxLayout()
        right.addWidget(self.cover)
        right.addWidget(self.title_box)
        right.addLayout(row([button("Edit", self.show_editor),
                             button("Preview", self.show_preview), None]))
        right.addWidget(self.text_area, 1)

        # Step 4: the two sides next to each other.
        both = row([])
        both.addLayout(left)
        both.addLayout(right, 1)
        self.content.addLayout(both, 1)

        # Step 5: the buttons along the bottom, and Ctrl+S to save.
        bottom_buttons = []
        bottom_buttons.append(button("New note", self.new_note))
        bottom_buttons.append(button("Save", self.save_note, "Primary"))
        bottom_buttons.append(None)
        bottom_buttons.append(button("Cover picture…", self.choose_cover))
        bottom_buttons.append(button("Remove cover", self.remove_cover))
        bottom_buttons.append(button("Delete", self.delete_note, "Danger"))
        self.content.addLayout(row(bottom_buttons))
        QShortcut(QKeySequence("Ctrl+S"), self, self.save_note)

        # Step 6: redraw the list whenever a note changes.
        self.notes.changed.connect(self.refresh)

    # ---------------- the list ----------------

    def refresh(self):
        # Redraws the list. If there's something in the search box, only
        # matching notes are shown.

        # Step 1: which notes to show.
        words = self.search_box.text()
        if words:
            notes = self.notes.search(words)
        else:
            notes = self.notes.all()

        # Step 2: refill the list (with its signals off, so refilling
        #         doesn't count as clicking a note). Each line keeps its
        #         note's id, and the open note stays selected.
        self.note_list.blockSignals(True)
        self.note_list.clear()
        for note in notes:
            item = QListWidgetItem(note["title"])
            item.setData(Qt.ItemDataRole.UserRole, note["id"])
            self.note_list.addItem(item)
            if note["id"] == self.current_id:
                self.note_list.setCurrentItem(item)
        self.note_list.blockSignals(False)

    def open_selected(self, item, previous=None):
        # Shows the note you clicked in the list (Qt also passes the one
        # selected before, which isn't needed).

        # Step 1: find the clicked note.
        note = None
        if item is not None:
            note = self.notes.get(item.data(Qt.ItemDataRole.UserRole))
        # Step 2: show it (or empty boxes if there isn't one).
        if note is None:
            self.current_id = None
            self.title_box.setText("")
            self.editor.setPlainText("")
        else:
            self.current_id = note["id"]
            self.title_box.setText(note["title"])
            self.editor.setPlainText(note["text"])

        # Step 3: start in the editor, and show its cover.
        self.text_area.setCurrentIndex(0)
        self.show_cover(note)

    def show_cover(self, note):
        # Shows the note's cover picture, or hides it if there isn't one.
        picture = ""
        if note is not None:
            picture = self.notes.cover_path(note)
        if picture == "":
            self.cover.hide()
            return
        image = QPixmap(picture).scaledToHeight(110, Qt.TransformationMode.SmoothTransformation)
        self.cover.setPixmap(image)
        self.cover.show()

    def show_editor(self):
        # The Edit button: shows the editor.
        self.text_area.setCurrentIndex(0)

    def show_preview(self):
        # The Preview button: shows the note formatted (headings, bold, lists).
        self.preview.setMarkdown(self.editor.toPlainText())
        self.text_area.setCurrentIndex(1)

    # ---------------- buttons ----------------

    def new_note(self):
        # The New note button: makes a note called "New note" and opens it,
        # with the title selected so you can type over it.
        note = self.notes.create("New note")
        self.current_id = note["id"]
        self.refresh()
        self.open_selected(self.note_list.currentItem())
        self.title_box.selectAll()
        self.title_box.setFocus()

    def save_note(self):
        # The Save button (or Ctrl+S): saves the open note.

        # Step 1: if no note is open, make a new one from what's typed.
        if self.current_id is None:
            note = self.notes.create(self.title_box.text(), self.editor.toPlainText())
            self.current_id = note["id"]
            return

        # Step 2: otherwise copy the title (if not empty) and text into it, and save.
        note = self.notes.get(self.current_id)
        new_title = self.title_box.text().strip()
        if new_title != "":
            note["title"] = new_title
        note["text"] = self.editor.toPlainText()
        self.notes.save(note)

    def choose_cover(self):
        # The Cover picture button: lets you pick a picture for the open note.

        # Step 1: a note must be open.
        if self.current_id is None:
            return

        # Step 2: ask for a picture file.
        result = QFileDialog.getOpenFileName(self, "Choose a cover picture", "",
                                             "Pictures (*.png *.jpg *.jpeg *.gif *.webp *.bmp)")
        picture = result[0]          # the file you picked ("" if you pressed Cancel)
        # Step 3: save what you typed first, then set the cover and show it.
        if picture:
            self.save_note()
            note = self.notes.set_cover(self.current_id, picture)
            self.show_cover(note)

    def remove_cover(self):
        # The Remove cover button: takes the open note's cover away.
        if self.current_id is not None:
            note = self.notes.remove_cover(self.current_id)
            self.show_cover(note)

    def delete_note(self):
        # The Delete button: asks, then deletes the open note.
        if not self.current_id:
            return
        if ask_yes_no(self, "Delete the note \"" + self.title_box.text() + "\"?"):
            self.notes.delete(self.current_id)
            self.current_id = None
            self.open_selected(None)
