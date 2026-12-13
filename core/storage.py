# =====================================================================
# core/storage.py  -  saving lists of things as JSON files
# =====================================================================
# Delta keeps its tasks, alerts and memories as plain lists of
# dictionaries, and saves each list to its own JSON file:
#
#     data/tasks.json   ->  [ {"id": 1, "title": "Dentist", ...}, ... ]
#
# JSON is a simple text format, so you can open these files in Notepad to
# see exactly what Delta has stored.
#
# A JsonList is used like an ordinary list of dictionaries, plus:
#     add(item)       gives the item a new "id" number, saves, returns it
#     find(id)        the item with that id (or None)
#     remove(id)      deletes it and saves
#     save()          call after changing an item in place
# =====================================================================

import json


class JsonList:
    # A list of dictionaries that is kept in a JSON file.

    def __init__(self, file_path):
        # Loads the list from its file (or starts empty).

        # Step 1: remember which file this list belongs to.
        self.file_path = file_path

        # Step 2: try to read the file. If it doesn't exist yet, or is
        #         damaged, just start with an empty list.
        try:
            text = file_path.read_text(encoding="utf-8")
            self.items = json.loads(text)
        except (OSError, ValueError):
            self.items = []

    def save(self):
        # Writes the whole list to its file.

        # Step 1: write to a temporary file first. If Delta crashed halfway
        #         through, only the temporary file would be broken.
        temporary = self.file_path.with_suffix(".tmp")
        try:
            temporary.write_text(json.dumps(self.items, indent=2), encoding="utf-8")
            # Step 2: swap the finished temporary file into place.
            temporary.replace(self.file_path)
        except OSError:
            pass      # a read-only disk should not crash Delta

    def next_id(self):
        # Gives back a new id: one more than the biggest id so far.

        # Step 1: find the biggest id in the list (0 if the list is empty).
        biggest = 0
        for item in self.items:
            if item["id"] > biggest:
                biggest = item["id"]

        # Step 2: the next id is one more than that.
        return biggest + 1

    def add(self, item):
        # Adds a dictionary to the list with a new id, saves, and gives it back.

        # Step 1: give the item its id number.
        item["id"] = self.next_id()

        # Step 2: put it on the end of the list and save the file.
        self.items.append(item)
        self.save()
        return item

    def find(self, item_id):
        # Gives back the item with this id, or None if there isn't one.

        # Step 1: look at each item until one has the right id.
        for item in self.items:
            if item["id"] == item_id:
                return item

        # Step 2: nothing had that id.
        return None

    def remove(self, item_id):
        # Deletes the item with this id (if there is one) and saves.

        # Step 1: build a new list with every item EXCEPT that one.
        kept = []
        for item in self.items:
            if item["id"] != item_id:
                kept.append(item)

        # Step 2: use the new list and save the file.
        self.items = kept
        self.save()
