# =====================================================================
# Notes
# Notes are saved as markdown (.md) files.
# =====================================================================
# Each note is a .md file in data/notes/. You can open them in Notepad too.
# The top of the file has the title and the cover picture between two
# lines of "---", like this:
#
#     ---
#     title: Shopping list
#     cover: covers/shopping-list.png
#     ---
#     - eggs
#     - coffee
#
# The note's id is the file name without ".md" (like "shopping-list").
# Cover pictures get copied into data/notes/covers/ so they don't get lost.
# =====================================================================

import shutil
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from core import paths
from core.matching import best_match

# letters and numbers that are allowed in a file name
ALLOWED_LETTERS = "abcdefghijklmnopqrstuvwxyz0123456789"


def make_file_name(title):
    # Turns a title into a safe file name: 'Shopping List!' -> 'shopping-list'.

    # Step 1: Go through the title letter by letter.
    name = ""
    last_was_dash = False
    for letter in title.lower():
        if letter in ALLOWED_LETTERS:
            # Step 2: Normal letters and numbers are kept.
            name = name + letter
            last_was_dash = False
        else:
            # Step 3: Anything else becomes one dash (never two in a row).
            if not last_was_dash:
                name = name + "-"
                last_was_dash = True

    # Step 4: No dashes at the ends, not too long, and never empty.
    name = name.strip("-")
    name = name[:50]
    if name == "":
        name = "note"
    return name


def read_note_file(file):
    # Reads one .md file and gives back a note dictionary made from it.

    # Step 1: Read the whole file.
    text = file.read_text(encoding="utf-8")

    # Step 2: Start with defaults, in case the file has no header.
    title = file.stem.replace("-", " ").title()
    cover = ""
    body = text

    # Step 3: If the first line is "---", there is a header.
    lines = text.splitlines()
    if len(lines) > 0 and lines[0].strip() == "---":
        # Step 4: Look for the second "---", where the header ends.
        for end in range(1, len(lines)):
            if lines[end].strip() != "---":
                continue

            # Step 5: Read each header line, like "title: Shopping list".
            for line in lines[1:end]:
                if ":" in line:
                    parts = line.split(":", 1)
                    key = parts[0]
                    value = parts[1]
                else:
                    key = line
                    value = ""
                if key.strip() == "title":
                    title = value.strip()
                elif key.strip() == "cover":
                    cover = value.strip()

            # Step 6: Everything after the header is the note's text.
            body = "\n".join(lines[end + 1:]).lstrip("\n")
            break

    # Step 7: Put it all in a dictionary.
    note = {}
    note["id"] = file.stem
    note["title"] = title
    note["text"] = body
    note["cover"] = cover
    note["changed"] = file.stat().st_mtime      # When the file was last saved
    return note


def get_changed_time(note):
    # Gives back when a note was last changed (used to sort notes).
    return note["changed"]


def get_title(note):
    # Gives back a note's title (best_match needs a function like this).
    return note["title"]


class Notes(QObject):
    # Reads, writes and deletes the note files.

    changed = Signal()      # Emitted when a note is added, edited or deleted

    def __init__(self):
        # Finds (or makes) the notes folder and its covers folder.
        super().__init__()
        self.folder = paths.sub_folder("notes")
        self.covers = paths.sub_folder("notes", "covers")

    def file_for(self, note_id):
        # Gives back the file that a note is saved in.
        return self.folder / (note_id + ".md")

    def cover_path(self, note):
        # Gives back the full path of the note's cover picture, or "" if
        # there isn't one.
        if note.get("cover"):
            picture = self.folder / note["cover"]
            if picture.exists():
                return str(picture)
        return ""

    # ---------------- reading ----------------

    def all(self):
        # Gives back every note, newest first.

        # Step 1: Read every .md file in the notes folder.
        notes = []
        for file in self.folder.glob("*.md"):
            try:
                notes.append(read_note_file(file))
            except OSError:
                continue        # Skip a file that can't be read

        # Step 2: Put the most recently changed notes first.
        notes.sort(key=get_changed_time, reverse=True)
        return notes

    def get(self, note_id):
        # Gives back one note by its id, or None if it doesn't exist.
        file = self.file_for(note_id)
        if file.exists():
            return read_note_file(file)
        return None

    def search(self, words):
        # Gives back the notes that have the words in their title or text.

        # Step 1: Compare in lower case so capitals don't matter.
        words = words.lower().strip()

        # Step 2: Collect every note with the words in it.
        found = []
        for note in self.all():
            if words in note["title"].lower():
                found.append(note)
            elif words in note["text"].lower():
                found.append(note)
        return found

    def find_by_title(self, words):
        # Gives back the note whose title is closest to `words` (or None).
        # Small typos still work because of core/matching.py.
        return best_match(words, self.all(), get_title)

    # ---------------- writing ----------------

    def save(self, note):
        # Writes a note to its file (making the file if it is new).

        # Step 1: Build the header. The title has to stay on one line.
        title = note["title"].replace("\n", " ")
        header = "---\n"
        header = header + "title: " + title + "\n"
        if note.get("cover"):
            header = header + "cover: " + note["cover"] + "\n"
        header = header + "---\n"

        # Step 2: Write the header and the text to the file.
        file_text = header + note["text"].rstrip() + "\n"
        self.file_for(note["id"]).write_text(file_text, encoding="utf-8")

        # Step 3: tTll the screen something changed.
        self.changed.emit()
        return note

    def create(self, title, text=""):
        # Makes a new note and gives it back.

        # Step 1: A note needs a title.
        title = title.strip()
        if title == "":
            title = "Untitled note"

        # Step 2: Pick a file name. If it's taken, add -2, -3 and so on.
        base = make_file_name(title)
        note_id = base
        number = 2
        while self.file_for(note_id).exists():
            note_id = base + "-" + str(number)
            number = number + 1

        # Step 3: Build the note and save it.
        new_note = {}
        new_note["id"] = note_id
        new_note["title"] = title
        new_note["text"] = text
        new_note["cover"] = ""
        return self.save(new_note)

    def append(self, note_id, more_text):
        # Adds more text to the end of a note.
        note = self.get(note_id)
        note["text"] = note["text"].rstrip() + "\n\n" + more_text.strip()
        return self.save(note)

    def set_cover(self, note_id, picture_file):
        # Uses a picture as a note's cover.

        # Step 1: Copy the picture into the covers folder, named after the
        #         note, so it isn't lost if the original is deleted.
        note = self.get(note_id)
        ending = Path(picture_file).suffix.lower()
        target = self.covers / (note_id + ending)
        shutil.copyfile(picture_file, target)

        # Step 2: Save the copy's place in the note's header.
        note["cover"] = "covers/" + target.name
        return self.save(note)

    def remove_cover(self, note_id):
        # Takes a note's cover picture away and deletes the picture file.

        # Step 1: Delete the picture file, if there is one.
        note = self.get(note_id)
        if note["cover"]:
            picture = self.folder / note["cover"]
            if picture.exists():
                picture.unlink()

        # Step 2: Save the note without a cover.
        note["cover"] = ""
        return self.save(note)

    def delete(self, note_id):
        # Deletes a note and its cover picture.

        # Step 1: Delete the cover picture, if there is one.
        note = self.get(note_id)
        if note is not None and note["cover"]:
            picture = self.folder / note["cover"]
            if picture.exists():
                picture.unlink()

        # Step 2: Delete the note's file.
        file = self.file_for(note_id)
        if file.exists():
            file.unlink()

        # Step 3: tell the screen something changed.
        self.changed.emit()
