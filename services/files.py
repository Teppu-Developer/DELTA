# =====================================================================
# Files
# Recently opened files, and searching for files.
# =====================================================================
# RECENT FILES
# Windows remembers files you open in two places, and Delta reads both:
#   * File Explorer's own list (its "jump list" file), the same one
#     Explorer shows under "Recent files"
#   * The shortcuts (.lnk) in the Recent folder
# Both only fill up when Windows' "Show recently opened items in Start,
# Jump Lists, and File Explorer" setting is ON. When Windows has nothing,
# Delta shows the files most recently CHANGED in Desktop, Documents,
# Downloads and your search folders instead, and says so on the page.
#
# SEARCHING
# A Search walks through the folders you picked and collects files whose
# name has all of your words in it (in any order):
#   * specific folders are searched before whole drives like C:/, and a
#     folder is never searched twice
#   * Windows' own folders, program folders, AppData, the recycle bin and
#     code clutter (node_modules, .git...) are skipped
#   * shortcuts to folders are not followed, so nothing loops forever
#   * the page reads search.results while the search is still running,
#     and a new search (or Stop) cancels the old one
# =====================================================================

import os
import threading

from PySide6.QtCore import QFileInfo, QUrl
from PySide6.QtGui import QDesktopServices

MAX_RESULTS = 200

# Words for file types, and the file endings for each one.
FILE_TYPES = {
    "any":       [],
    "documents": [".pdf", ".doc", ".docx", ".odt", ".rtf", ".txt", ".md"],
    "pictures":  [".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".svg"],
    "spreadsheets": [".xls", ".xlsx", ".csv", ".ods"],
    "slides":    [".ppt", ".pptx", ".odp"],
    "music":     [".mp3", ".wav", ".flac", ".m4a", ".ogg"],
    "videos":    [".mp4", ".mov", ".avi", ".mkv", ".webm"],
    "code":      [".py", ".js", ".html", ".css", ".java", ".c", ".cpp", ".h", ".cs"],
    "pdf":       [".pdf"],
}

# Folders that are never worth searching, wherever they are.
SKIP_ANYWHERE = {"$recycle.bin", "system volume information", "appdata", "node_modules",
                 ".git", ".svn", ".hg", "__pycache__", ".venv", "venv", ".cache",
                 ".gradle", ".idea", ".vs"}
# Folders skipped only when they sit right at the top of a drive (C:\Windows...).
SKIP_AT_DRIVE_TOP = {"windows", "program files", "program files (x86)", "programdata",
                     "recovery", "perflogs", "msocache", "$windows.~bt", "$windows.~ws",
                     "$winreagent", "intel", "amd", "nvidia", "drivers", "onedrivetemp"}

# Files left out of the "recently changed" list: clutter, not things you work on.
CLUTTER_ENDINGS = {".lnk", ".ini", ".tmp", ".temp", ".crdownload", ".part", ".partial",
                   ".log", ".lock", ".db", ".dat"}


def endings_for(type_word):
    # Turns a type word into a list of file endings.
    # 'pictures' -> ['.png', ...], 'pdf' -> ['.pdf'], 'docx' -> ['.docx'].

    # Step 1: Tidy the word ("Any", " .PDF" and "" all work).
    if not type_word:
        type_word = "any"
    type_word = type_word.lower().strip(". ")

    # Step 2: Is it one of the FILE_TYPES words? ("picture" works for "pictures" too.)
    for name in FILE_TYPES:
        if type_word == name or type_word.rstrip("s") == name.rstrip("s"):
            return FILE_TYPES[name]

    # Step 3: otherwise treat it as a file ending itself ("docx" -> ".docx").
    return ["." + type_word]


# ---------------------------------------------------------------------
# Reading Windows' recent-files lists
# ---------------------------------------------------------------------

def number_at(data, start, size=4):
    # Gives back the whole number stored in `size` bytes of data, starting
    # at `start`. Windows stores numbers "little-endian" (smallest byte first).
    return int.from_bytes(data[start:start + size], "little")


def read_text_at(data, start, wide):
    # Gives back the text stored at `start` in the bytes, up to the zero
    # that ends it. wide=True means 2 bytes per letter (UTF-16), otherwise
    # 1 byte per letter.

    # Step 1 (wide text): Step 2 bytes at a time until two zero bytes.
    if wide:
        end = start
        while end + 1 < len(data) and data[end:end + 2] != b"\0\0":
            end = end + 2
        return data[start:end].decode("utf-16-le", errors="ignore")

    # Step 2 (narrow text): Find the zero byte that ends it.
    end = data.find(b"\0", start)
    if end == -1:
        end = len(data)
    raw = data[start:end]

    # Step 3: Turn the bytes into text using Windows' own letter table.
    try:
        return raw.decode("mbcs")
    except LookupError:
        return raw.decode("cp1252", errors="ignore")     # not on Windows


def shortcut_target(shortcut_path):
    # Gives back the path that a Windows shortcut (.lnk) file points to,
    # or "" if it can't be read.
    # A .lnk file is a small binary file. The part we want is its
    # "LinkInfo" block, which holds the target's path. We read it ourselves
    # because newer versions of Qt don't always follow .lnk files.

    # Step 1: Read the whole file as bytes.
    try:
        with open(shortcut_path, "rb") as file:
            data = file.read()
    except OSError:
        return ""

    # Step 2: Every shortcut file starts with the number 0x4C. If it
    #         doesn't, this isn't a shortcut.
    if len(data) < 0x4C or number_at(data, 0) != 0x4C:
        return ""

    # Step 3: The "flags" say which blocks the file has.
    link_flags = number_at(data, 0x14)
    position = 0x4C                          # just after the header

    # Step 4: Skip the "ID list" block, if there is one.
    if link_flags & 0x01:
        id_list_size = number_at(data, position, 2)
        position = position + 2 + id_list_size

    # Step 5: No LinkInfo block means there's no path to read.
    if not link_flags & 0x02:
        return ""
    info = data[position:]
    if len(info) < 0x1C:
        return ""

    # Step 6: Read where each piece of the path is inside LinkInfo.
    header_size = number_at(info, 4)
    info_flags = number_at(info, 8)
    local_offset = number_at(info, 16)
    network_offset = number_at(info, 20)
    suffix_offset = number_at(info, 24)
    local_offset_wide = 0
    suffix_offset_wide = 0
    if header_size >= 0x24 and len(info) >= 0x24:     # newer shortcuts also have UTF-16 text
        local_offset_wide = number_at(info, 28)
        suffix_offset_wide = number_at(info, 32)

    # Step 7: Read the end part of the path (the "suffix").
    if suffix_offset_wide:
        suffix = read_text_at(info, suffix_offset_wide, True)
    else:
        suffix = read_text_at(info, suffix_offset, False)

    # Step 8: A file on this computer: its folder + the suffix.
    if info_flags & 0x01:
        if local_offset_wide:
            base = read_text_at(info, local_offset_wide, True)
        else:
            base = read_text_at(info, local_offset, False)
        return base + suffix

    # Step 9: A file on a network share: the share's name + the suffix.
    if info_flags & 0x02 and network_offset:
        network = info[network_offset:]
        name_offset = number_at(network, 8)
        name = ""
        if name_offset > 0x14 and len(network) >= 0x1C:
            name_offset_wide = number_at(network, 20)
            if name_offset_wide:
                name = read_text_at(network, name_offset_wide, True)
        if not name:
            name = read_text_at(network, name_offset, False)
        if suffix:
            return name + "\\" + suffix
        return name

    # Step 10: Anything else can't be read.
    return ""


def read_compound_stream(file_path, stream_name):
    # Gives back the bytes of one "stream" inside a Microsoft compound file,
    # or None if it can't be read.
    # A compound file (the "OLE" format) is like a tiny disk packed inside
    # one file: it is cut into equal "sectors", and a table called the FAT
    # says which sector comes after which. Small streams use their own
    # smaller sectors and a "mini FAT".

    # Step 1: Read the whole file, and check its 8-byte signature.
    try:
        with open(file_path, "rb") as file:
            data = file.read()
    except OSError:
        return None
    if data[:8] != bytes.fromhex("D0CF11E0A1B11AE1"):
        return None

    # Step 2: Read the header: sector sizes and where things start.
    sector_size = 1 << number_at(data, 0x1E, 2)
    mini_size = 1 << number_at(data, 0x20, 2)
    first_directory = number_at(data, 0x30)
    mini_cutoff = number_at(data, 0x38)
    first_mini_fat = number_at(data, 0x3C)
    next_difat = number_at(data, 0x44)
    difat_count = number_at(data, 0x48)
    end_mark = 0xFFFFFFFE          # Numbers this big mean "the end"

    def sector(n):
        # Gives back the bytes of sector number n.
        start = (n + 1) * sector_size
        return data[start:start + sector_size]

    def numbers_in(block):
        # Gives back every 4-byte number in a block of bytes, as a list.
        found = []
        for i in range(0, len(block) - 3, 4):
            found.append(number_at(block, i))
        return found

    # Step 3: Find which sectors hold the FAT. The first 109 are listed in
    #         the header; the rest are in a chain of extra "DIFAT" sectors.
    fat_sectors = []
    for i in range(109):
        fat_sectors.append(number_at(data, 0x4C + 4 * i))
    while next_difat < end_mark and difat_count > 0:
        block = sector(next_difat)
        fat_sectors = fat_sectors + numbers_in(block[:-4])
        next_difat = number_at(block, len(block) - 4)
        difat_count = difat_count - 1

    # Step 4: Read the FAT itself.
    fat = []
    for n in fat_sectors:
        if n < end_mark:
            fat = fat + numbers_in(sector(n))

    def chain(start, table):
        # Gives back the list of sector numbers in a chain, by following
        # the table from `start` until the end (with a guard against loops).
        steps = []
        while start < end_mark and start < len(table) and len(steps) <= len(table):
            steps.append(start)
            start = table[start]
        return steps

    def read_big(start):
        # Gives back the bytes of a stream made of normal-size sectors.
        pieces = []
        for n in chain(start, fat):
            pieces.append(sector(n))
        return b"".join(pieces)

    # Step 5: Read the directory (the list of streams) and the mini FAT.
    directory = read_big(first_directory)
    mini_fat = []
    if first_mini_fat < end_mark:
        mini_fat = numbers_in(read_big(first_mini_fat))

    # Step 6: Look through the directory. Each entry is 128 bytes long.
    mini_stream = b""
    for start in range(0, len(directory), 128):
        entry = directory[start:start + 128]
        if len(entry) < 128:
            break
        name_length = number_at(entry, 64, 2)
        name = entry[:max(name_length - 2, 0)].decode("utf-16-le", errors="ignore")
        kind = entry[66]
        first = number_at(entry, 116)
        size = number_at(entry, 120)

        # Step 6a: The "root" entry (kind 5) holds all the small streams.
        if kind == 5:
            mini_stream = read_big(first)

        # Step 6b: The stream we want (kind 2 = a stream).
        elif kind == 2 and name == stream_name:
            if size < mini_cutoff:
                # a small stream: read its small sectors out of the mini stream
                pieces = []
                for n in chain(first, mini_fat):
                    pieces.append(mini_stream[n * mini_size:(n + 1) * mini_size])
                return b"".join(pieces)[:size]
            return read_big(first)[:size]

    # Step 7: The stream wasn't there.
    return None


def explorer_recent_paths():
    # Gives back the files File Explorer lists as recent, as a list of
    # (path, last opened) pairs.
    # Explorer keeps this list in its "jump list" file. Inside it, a stream
    # called "DestList" holds one entry per file: when it was last opened,
    # then its path.

    # Step 1: read the DestList stream out of Explorer's jump list file
    #         (f01b4d95cf55d32a is Explorer's own id).
    jump_list = os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent",
                             "AutomaticDestinations", "f01b4d95cf55d32a.automaticDestinations-ms")
    dest_list = read_compound_stream(jump_list, "DestList")
    if not dest_list or len(dest_list) < 32:
        return []

    # Step 2: where the path sits inside each entry depends on the
    #         Windows version that wrote the list.
    version = number_at(dest_list, 0)
    if version >= 3:
        length_at = 128
        trailing = 4
    else:
        length_at = 112
        trailing = 0

    # Step 3: read the entries one after another.
    found = []
    position = 32                                     # just after the header
    while position + length_at + 2 <= len(dest_list):
        entry = dest_list[position:]

        # Step 3a: when it was last opened. Windows counts in steps of
        #          100 nanoseconds since the year 1601; this turns it into
        #          normal seconds since 1970.
        filetime = number_at(entry, 100, 8)
        opened = filetime / 10_000_000 - 11_644_473_600

        # Step 3b: the path (its length is in letters, 2 bytes each).
        length = number_at(entry, length_at, 2)
        path_bytes = entry[length_at + 2:length_at + 2 + length * 2]
        path = path_bytes.decode("utf-16-le", errors="ignore")
        found.append((path, opened))

        # Step 3c: move on to the next entry.
        position = position + length_at + 2 + length * 2 + trailing
    return found


def recent_folder():
    # Gives back Windows' Recent folder: %APPDATA%\Microsoft\Windows\Recent
    return os.path.join(os.environ.get("APPDATA", ""), "Microsoft", "Windows", "Recent")


def recent_folder_paths():
    # Gives back the files that the shortcuts in the Recent folder point to,
    # as a list of (path, last opened) pairs.

    # Step 1: list the Recent folder (this fails when not on Windows).
    try:
        entries = list(os.scandir(recent_folder()))
    except OSError:
        return []

    # Step 2: for each shortcut, find the file it points to. If our own
    #         reader can't, ask Qt as a backup.
    found = []
    for entry in entries:
        if not entry.name.lower().endswith(".lnk"):
            continue
        try:
            target = shortcut_target(entry.path)
            if not target:
                target = QFileInfo(entry.path).symLinkTarget()
            if target:
                # the shortcut's own changed time = when the file was opened
                found.append((target, entry.stat().st_mtime))
        except OSError:
            continue
    return found


def get_second(pair):
    # Gives back the second thing in a pair (used to sort by time).
    return pair[1]


def opened_history(count):
    # Gives back the files Windows says you opened most recently, newest
    # first, each only once, and only files that still exist:
    # [{"name", "path"}, ...]

    # Step 1: put both of Windows' lists together, newest first.
    candidates = explorer_recent_paths() + recent_folder_paths()
    candidates.sort(key=get_second, reverse=True)

    # Step 2: keep each file once, skipping files that were deleted.
    results = []
    seen = set()                      # files we already added (in lower case)
    for pair in candidates:
        target = pair[0]
        if target.lower() in seen or not os.path.isfile(target):
            continue
        seen.add(target.lower())
        results.append({"name": os.path.basename(target), "path": target})

        # Step 3: stop when we have enough.
        if len(results) >= count:
            break
    return results


def is_drive_top(folder):
    # Gives back True for the top of a drive: C:\, D:\ ... (or "/" elsewhere).
    folder = os.path.normpath(folder)
    return os.path.dirname(folder) == folder


def everyday_folders(search_folders):
    # Gives back the folders the "recently changed" list looks in: Desktop,
    # Documents and Downloads (and the OneDrive copies, if you use OneDrive),
    # plus your search folders, but not whole drives (too big).

    # Step 1: the usual places in your home folder.
    home = os.path.expanduser("~")
    places = [os.path.join(home, "Desktop"), os.path.join(home, "Documents"),
              os.path.join(home, "Downloads")]

    # Step 2: the OneDrive copies, if there are any.
    onedrive = os.environ.get("OneDrive")
    if onedrive:
        places.append(os.path.join(onedrive, "Desktop"))
        places.append(os.path.join(onedrive, "Documents"))

    # Step 3: your search folders, except whole drives.
    for folder in search_folders:
        if not is_drive_top(folder):
            places.append(folder)

    # Step 4: keep each folder once, and only folders that exist.
    result = []
    seen = set()
    for place in places:
        key = os.path.normcase(os.path.normpath(place))
        if key not in seen and os.path.isdir(place):
            seen.add(key)
            result.append(os.path.normpath(place))
    return result


def recently_changed(count, search_folders, max_depth=5, max_files=40000):
    # Gives back the files changed most recently in everyday_folders(),
    # newest first: [{"name", "path"}, ...]. It looks at no more than
    # max_files files and max_depth folders deep, so it stays quick.

    found = []                        # (changed time, path) for each file
    seen_folders = set()
    for top in everyday_folders(search_folders):
        # Step 1: a "stack" of folders still to look in, with how deep each one is.
        stack = [(top, 0)]
        while stack and len(found) < max_files:
            folder, depth = stack.pop()

            # Step 2: skip folders we already looked in (places can overlap).
            key = os.path.normcase(folder)
            if key in seen_folders:
                continue
            seen_folders.add(key)

            # Step 3: list what's inside the folder.
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue

            for entry in entries:
                # Step 4: skip Office lock files (~$) and hidden files (.).
                if entry.name.startswith("~$") or entry.name.startswith("."):
                    continue
                try:
                    # Step 5: skip links; add folders to the stack (if not too deep).
                    if is_link(entry):
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if depth < max_depth and entry.name.lower() not in SKIP_ANYWHERE:
                            stack.append((entry.path, depth + 1))
                        continue

                    # Step 6: skip clutter files; remember the rest with their time.
                    if os.path.splitext(entry.name)[1].lower() in CLUTTER_ENDINGS:
                        continue
                    found.append((entry.stat(follow_symlinks=False).st_mtime, entry.path))
                except OSError:
                    continue

    # Step 7: newest first, and only as many as were asked for.
    found.sort(reverse=True)
    results = []
    for pair in found[:count]:
        path = pair[1]
        results.append({"name": os.path.basename(path), "path": path})
    return results


def recent_report(count, search_folders):
    # Gives back everything the Recent tab needs (slow: use a worker thread):
    #   {"files": [{"name", "path"}, ...],
    #    "source": "opened"   (from Windows' list of opened files)
    #           or "changed"  (Windows had none, so recently changed files)}

    # Step 1: use Windows' list of opened files, if it has any.
    opened = opened_history(count)
    if opened:
        return {"files": opened, "source": "opened"}

    # Step 2: otherwise, use the files changed most recently.
    return {"files": recently_changed(count, search_folders), "source": "changed"}


def recent_files(count=10):
    # Gives back the files you opened most recently: [{"name", "path"}, ...]
    # (Used by the pet's "recent files" command.)
    return opened_history(count)


# ---------------------------------------------------------------------
# Searching
# ---------------------------------------------------------------------

def is_link(entry):
    # Gives back True for links and junctions to folders (they're never followed).
    if entry.is_symlink():
        return True
    is_junction = getattr(entry, "is_junction", None)     # Python 3.12 and newer
    return bool(is_junction and is_junction())


def search_order(folders):
    # Gives back the folders to search, tidied up: missing ones dropped,
    # each only once, and whole drives (C:/) moved to the end so smaller
    # folders give their results first.

    # Step 1: drop missing folders and repeats.
    tidy = []
    seen = set()
    for folder in folders:
        folder = os.path.normpath(folder)
        key = os.path.normcase(folder)
        if key not in seen and os.path.isdir(folder):
            seen.add(key)
            tidy.append(folder)

    # Step 2: normal folders first, then whole drives.
    first = []
    last = []
    for folder in tidy:
        if is_drive_top(folder):
            last.append(folder)
        else:
            first.append(folder)
    return first + last


class Search:
    # One file search. Make it, then call run() on a worker thread.
    # While run() works, the page may read (but never change):
    #     results    the files found so far: [{"name", "path"}, ...]
    #     folder     the folder being looked in right now
    #     finished   True once run() is over
    # cancel() asks it to stop soon (a new search or the Stop button).

    def __init__(self, folders, words="", type_word="any", limit=MAX_RESULTS):
        # Sets up the search (it doesn't start until run() is called).
        self.folders = search_order(folders)
        self.words = words.lower().split()       # the words the name must have
        self.endings = endings_for(type_word)    # [] means any type
        self.limit = limit
        self.results = []
        self.folder = ""
        self.finished = False
        self.hit_limit = False
        self.stop_flag = threading.Event()        # safe to set from another thread

    def cancel(self):
        # Asks the search to stop soon.
        self.stop_flag.set()

    def cancelled(self):
        # Gives back True if the search was asked to stop.
        return self.stop_flag.is_set()

    def matches(self, name, ending):
        # Gives back True if a file belongs in the results.

        # Step 1: the wrong type of file never matches.
        if self.endings and ending not in self.endings:
            return False

        # Step 2: the name must contain every word (capitals don't matter).
        low = name.lower()
        for word in self.words:
            if word not in low:
                return False
        return True

    def run(self):
        # Does the search (on a worker thread) and gives back the results.
        searched = set()              # folders already searched, so none twice
        try:
            # Step 1: search each folder in turn.
            for top in self.folders:
                self.walk(top, searched)
                searched.add(os.path.normcase(top))

                # Step 2: stop early if cancelled or there are enough results.
                if self.cancelled() or self.hit_limit:
                    break
        finally:
            # Step 3: whatever happens, mark the search as finished.
            self.finished = True
        return self.results

    def walk(self, top, searched):
        # Looks through one search folder and every folder inside it.
        drive_top = is_drive_top(top)

        # Step 1: a "stack" of folders still to look in. Start with the top one.
        stack = [top]
        while stack:
            if self.cancelled():
                return
            folder = stack.pop()
            self.folder = folder

            # Step 2: list what's inside the folder.
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue              # no permission, or it vanished

            sub_folders = []
            for entry in entries:
                try:
                    # Step 3: skip links.
                    if is_link(entry):
                        continue

                    # Step 4: folders go on the stack, unless they're skipped.
                    if entry.is_dir(follow_symlinks=False):
                        low = entry.name.lower()
                        if low in SKIP_ANYWHERE:
                            continue
                        if drive_top and folder == top and low in SKIP_AT_DRIVE_TOP:
                            continue
                        if os.path.normcase(entry.path) in searched:
                            continue  # already searched as its own search folder
                        sub_folders.append(entry.path)
                        continue
                except OSError:
                    continue

                # Step 5: a file: add it if it matches.
                ending = os.path.splitext(entry.name)[1].lower()
                if self.matches(entry.name, ending):
                    self.results.append({"name": entry.name, "path": entry.path})

                    # Step 6: stop once there are enough results.
                    if len(self.results) >= self.limit:
                        self.hit_limit = True
                        return

            # Step 7: look in the sub-folders next (reversed, so they're
            #         visited in their listed order).
            sub_folders.reverse()
            stack.extend(sub_folders)


def search_files(folders, words="", type_word="any"):
    # Finds files in the folders and gives them all back at once. This is
    # slow, so use run_in_background. (Used by the pet's "find files".)
    #   words       part of the file name
    #   type_word   "pictures", "pdf", "docx"... (see FILE_TYPES)
    return Search(folders, words, type_word).run()


def open_file(path):
    # Opens a file with its normal program (only when you click it).
    QDesktopServices.openUrl(QUrl.fromLocalFile(path))
