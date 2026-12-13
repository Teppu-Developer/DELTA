# =====================================================================
# core/matching.py  -  finding the thing you meant, even if not exact
# =====================================================================
# When you say "open my shoping list note", there may be no note called
# exactly "shoping list". best_match() still finds "Shopping List" by
# giving every title a SCORE from 0 (nothing alike) to 1 (identical):
#
#   1.0   the same words (upper/lower case doesn't matter)
#   0.9   one contains the other ("shopping" is inside "Shopping List")
#   ...   otherwise: how many words they share, or how similar the letters
#         are (Python's built-in difflib compares them, so small typos
#         still score well)
#
# The title with the highest score wins, as long as it scores at least
# GOOD_ENOUGH. Small words like "my", "the" and "note" are ignored.
# =====================================================================

import difflib
import re

GOOD_ENOUGH = 0.55
IGNORED_WORDS = {"my", "the", "a", "an", "note", "notes", "task", "tasks", "alert",
                 "reminder", "about", "called", "named", "titled", "on", "for", "of"}


def important_words(text):
    # Gives back the useful words of a sentence, in lower case.
    # Example: 'Open MY shopping note!' -> ['open', 'shopping']

    # Step 1: lower-case the text and pull out the words (letters,
    #         numbers and apostrophes; punctuation is dropped).
    words = re.findall(r"[a-z0-9']+", text.lower())

    # Step 2: keep only the words that aren't filler words.
    kept = []
    for word in words:
        if word not in IGNORED_WORDS:
            kept.append(word)
    return kept


def similarity(wanted, title):
    # Gives back a score from 0 to 1 for how well a title matches what
    # was asked for.

    # Step 1: reduce both to their important words.
    wanted_words = important_words(wanted)
    title_words = important_words(title)
    wanted_text = " ".join(wanted_words)
    title_text = " ".join(title_words)

    # Step 2: nothing to compare means no match.
    if wanted_text == "" or title_text == "":
        return 0.0

    # Step 3: exactly the same words is a perfect match.
    if wanted_text == title_text:
        return 1.0

    # Step 4: one inside the other is almost as good.
    if wanted_text in title_text or title_text in wanted_text:
        return 0.9

    # Step 5: what share of the wanted words are also in the title?
    shared_count = len(set(wanted_words) & set(title_words))
    shared = shared_count / len(set(wanted_words))

    # Step 6: how alike are the letters? (this still scores typos well)
    letters = difflib.SequenceMatcher(None, wanted_text, title_text).ratio()

    # Step 7: use whichever of the two scores is better.
    return max(shared * 0.85, letters)


def best_match(wanted, items, get_title):
    # Gives back the item whose title best matches `wanted`, or None if
    # nothing is close enough.
    #   items      a list of anything (notes, tasks, alerts...)
    #   get_title  a function that gives back an item's title

    # Step 1: nothing has been found yet. A match must beat GOOD_ENOUGH.
    best_item = None
    best_score = GOOD_ENOUGH

    # Step 2: score every item and keep the best one so far.
    for item in items:
        score = similarity(wanted, get_title(item))
        if score > best_score:
            best_item = item
            best_score = score

    # Step 3: give back the winner (None if nothing beat GOOD_ENOUGH).
    return best_item
