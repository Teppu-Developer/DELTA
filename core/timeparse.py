# =====================================================================
# core/timeparse.py  -  finding dates and times inside a sentence
# =====================================================================
# When you type "remind me in 20 minutes to stretch", this file finds the
# time part ("in 20 minutes"), works out the real date and time, and gives
# back what is left over ("remind me to stretch").
#
# Main function:   find_when(text)  ->  a When object
#
# Phrases it understands (upper/lower case does not matter):
#   days       today, tonight, tomorrow, monday, next friday, on sunday,
#              dec 5, 5 december, 12/5, 2026-12-05
#   times      3pm, 3:30 pm, at 15:30, at 3, noon, midnight,
#              morning, afternoon, evening
#   from now   in 20 minutes, in an hour, in 3 days
#   repeating  every 30 minutes, every 2 hours, hourly, every day, daily
#
# HOW IT WORKS
# A few small "finder" functions each look for ONE kind of phrase using a
# regular expression (a search pattern). When a finder spots its phrase,
# it fills in part of the When object and cuts the phrase out of the text.
# Whatever text survives all the finders is the "rest".
#
# Regular expressions in one minute:
#   \d+   one or more digits         \s+   one or more spaces
#   (a|b) "a" or "b"                 ?     the thing before is optional
#   \b    the edge of a word         (...) a "group" we can read back later
# =====================================================================

import re
from datetime import date, datetime, time, timedelta

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday",
            "saturday", "sunday"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun",
          "jul", "aug", "sep", "oct", "nov", "dec"]
NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
                "five": 5, "six": 6, "ten": 10, "fifteen": 15, "twenty": 20,
                "thirty": 30, "forty five": 45, "half an": 0.5, "half a": 0.5}
# Clock times used for vague words like "morning".
PART_OF_DAY = {"morning": time(9, 0), "afternoon": time(15, 0),
               "evening": time(19, 0), "tonight": time(20, 0)}

NUMBER = r"(\d+|half an|half a|forty five|an|a|one|two|three|four|five|six|ten|fifteen|twenty|thirty)"
UNIT = r"(minutes?|mins?|hours?|hrs?|days?|weeks?)"


class When:
    # Holds everything time-related that was found in one sentence.

    def __init__(self):
        # Starts with nothing found.
        self.day = None            # a date, e.g. date(2026, 12, 5)
        self.time = None           # a clock time, e.g. time(15, 0)
        self.every_minutes = None  # "every 30 minutes" -> 30
        self.every_day = False     # "every day" / "daily"
        self.rest = ""             # the sentence with time phrases removed

    def moment(self, now):
        # Gives back the exact date and time meant, or None if no clock
        # time was given. With a time but no day, it means today (or
        # tomorrow, if that time has already passed today).

        # Step 1: no clock time means there is no exact moment.
        if self.time is None:
            return None

        # Step 2: use the day that was given, or today if none was.
        day = self.day
        if day is None:
            day = now.date()

        # Step 3: put the day and the time together.
        moment = datetime.combine(day, self.time)

        # Step 4: "at 3pm" said after 3pm means 3pm tomorrow.
        if self.day is None and moment <= now:
            moment = moment + timedelta(days=1)
        return moment


# ---------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------

def to_number(word):
    # Turns a number word into a number: '20' -> 20, 'an' -> 1, 'half an' -> 0.5.
    if word.isdigit():
        return int(word)
    return NUMBER_WORDS.get(word, 1)


def to_minutes(amount, unit):
    # Turns an amount and a unit into minutes: (2, 'hours') -> 120.
    if unit.startswith("h"):
        return amount * 60
    if unit.startswith("d"):
        return amount * 60 * 24
    if unit.startswith("w"):
        return amount * 60 * 24 * 7
    return amount          # it was already minutes


def make_time(hour, minute, am_pm):
    # Builds a clock time from pieces like '3', '30', 'pm'.
    # Gives back None if the time is impossible (like 25:00).

    # Step 1: turn the text into numbers (no minutes means :00).
    hour = int(hour)
    if minute:
        minute = int(minute)
    else:
        minute = 0

    # Step 2: change to the 24-hour clock.
    if am_pm == "pm" and hour < 12:
        hour = hour + 12
    if am_pm == "am" and hour == 12:
        hour = 0

    # Step 3: with no am/pm, "at 3" almost always means 3 in the afternoon.
    if am_pm is None and 1 <= hour <= 7:
        hour = hour + 12

    # Step 4: refuse impossible times.
    if hour > 23 or minute > 59:
        return None
    return time(hour, minute)


def cut(text, match):
    # Gives back the text with the matched phrase taken out.
    before = text[:match.start()]
    after = text[match.end():]
    return (before + " " + after).strip()


# ---------------------------------------------------------------------
# The finders. Each one: look for its phrase, fill in `when`, and
# give back the text with that phrase removed.
# ---------------------------------------------------------------------

def find_repeat(when, text, now):
    # Finds repeating phrases: every 30 minutes / every 2 hours /
    # hourly / every day / daily.

    # Step 1: look for "every <number> <unit>" (the number is optional).
    match = re.search(rf"\bevery\s+{NUMBER}?\s*{UNIT}\b", text, re.I)
    if match:
        # Step 2: read the number ("every hour" has none, so it's 1).
        if match.group(1):
            amount = to_number(match.group(1).lower())
        else:
            amount = 1
        unit = match.group(2).lower()

        # Step 3: "every day" is a daily repeat; anything else is a number of minutes.
        if unit.startswith("d") and amount == 1:
            when.every_day = True
        else:
            when.every_minutes = int(to_minutes(amount, unit))
        return cut(text, match)

    # Step 4: look for the single words: hourly, daily, every day, each day.
    match = re.search(r"\b(hourly|daily|every\s*day|each\s*day)\b", text, re.I)
    if match:
        if match.group(1).lower() == "hourly":
            when.every_minutes = 60
        else:
            when.every_day = True
        return cut(text, match)

    # Step 5: no repeat phrase found.
    return text


def find_from_now(when, text, now):
    # Finds times counted from now: in 20 minutes / in an hour / in 3 days.

    # Step 1: look for "in <number> <unit>".
    match = re.search(rf"\bin\s+{NUMBER}\s*{UNIT}\b", text, re.I)
    if not match:
        return text

    # Step 2: work out how many minutes that is, and add it to now.
    amount = to_number(match.group(1).lower())
    minutes = to_minutes(amount, match.group(2).lower())
    moment = now + timedelta(minutes=minutes)

    # Step 3: save the day. Only save a clock time if it's less than a
    #         day away ("in 3 days" names a day, not a time).
    when.day = moment.date()
    if minutes < 60 * 24:
        when.time = moment.time().replace(second=0, microsecond=0)
    return cut(text, match)


def find_day_word(when, text, now):
    # Finds the day words: today / tonight / tomorrow / the day after tomorrow.

    # Step 1: look for one of those words.
    match = re.search(r"\b(the day after tomorrow|today|tonight|tomorrow)\b", text, re.I)
    if not match:
        return text

    # Step 2: work out how many days from today it means.
    word = match.group(1).lower()
    if word == "today" or word == "tonight":
        extra_days = 0
    elif word == "tomorrow":
        extra_days = 1
    else:
        extra_days = 2
    when.day = now.date() + timedelta(days=extra_days)

    # Step 3: "tonight" also means a time, if no time was given.
    if word == "tonight" and when.time is None:
        when.time = PART_OF_DAY["tonight"]
    return cut(text, match)


def find_weekday(when, text, now):
    # Finds a weekday: monday / on friday / next friday / this sunday.

    # Step 1: look for a weekday name, maybe with "on", "next" or "this" before it.
    names = "|".join(WEEKDAYS)
    match = re.search(rf"\b(?:on\s+|next\s+|this\s+)?({names})\b", text, re.I)
    if not match:
        return text

    # Step 2: count the days from today to that weekday (Monday = 0).
    wanted = WEEKDAYS.index(match.group(1).lower())
    days_ahead = (wanted - now.weekday()) % 7

    # Step 3: the same weekday as today means next week, not today.
    if days_ahead == 0:
        days_ahead = 7
    when.day = now.date() + timedelta(days=days_ahead)
    return cut(text, match)


def find_calendar_date(when, text, now):
    # Finds a written date: dec 5 / december 5th / 5 dec / 12/5 / 2026-12-05.

    # Step 1: the date patterns to try, each with a label for its style.
    months = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
    patterns = [
        (rf"\b(?:on\s+)?{months}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b", "month_day"),
        (rf"\b(?:on\s+)?(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?{months}\b", "day_month"),
        (r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", "iso"),
        (r"\b(?:on\s+)?(\d{1,2})/(\d{1,2})\b", "slash"),
    ]

    # Step 2: try each pattern; the first one that gives a real date wins.
    for pattern, style in patterns:
        match = re.search(pattern, text, re.I)
        if match:
            day = date_from_match(match, style, now)
            if day is not None:
                when.day = day
                return cut(text, match)

    # Step 3: no date found.
    return text


def date_from_match(match, style, now):
    # Turns a matched date phrase into a date: this year, or next year if
    # that day has already passed. Gives back None for impossible dates.
    groups = match.groups()
    try:
        # Step 1: "2026-12-05" already has the year, so it's done.
        if style == "iso":
            return date(int(groups[0]), int(groups[1]), int(groups[2]))

        # Step 2: read the month and day from the right groups.
        if style == "month_day":                     # dec 5
            month = MONTHS.index(groups[0].lower()[:3]) + 1
            day = int(groups[1])
        elif style == "day_month":                   # 5 dec
            month = MONTHS.index(groups[1].lower()[:3]) + 1
            day = int(groups[0])
        else:                                        # 12/5 (month/day)
            month = int(groups[0])
            day = int(groups[1])

        # Step 3: put it in this year.
        result = date(now.year, month, day)
    except ValueError:
        return None        # e.g. Feb 31

    # Step 4: a day that has already gone by means next year.
    if result < now.date():
        result = result.replace(year=now.year + 1)
    return result


def find_clock(when, text, now):
    # Finds a clock time: 3pm / 3:30 pm / at 15:30 / at 3 / noon /
    # midnight / morning / afternoon / evening.

    # Step 1: "noon" and "midnight".
    match = re.search(r"\b(?:at\s+)?(noon|midnight)\b", text, re.I)
    if match:
        if match.group(1).lower() == "noon":
            when.time = time(12, 0)
        else:
            when.time = time(0, 0)
        return cut(text, match)

    # Step 2: number times. Each pattern has three groups: hour,
    #         minutes (optional) and am/pm (optional).
    clock_patterns = [
        r"\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b",    # 3pm, 3:30 pm
        r"\bat\s+(\d{1,2})(?::(\d{2}))?()\b",                 # at 3, at 15:30
        r"\b(\d{1,2}):(\d{2})()\b",                           # 15:30
    ]
    for pattern in clock_patterns:
        match = re.search(pattern, text, re.I)
        if not match:
            continue
        am_pm = match.group(3).lower()
        if am_pm == "":
            am_pm = None
        clock = make_time(match.group(1), match.group(2), am_pm)
        if clock is not None:
            when.time = clock
            return cut(text, match)

    # Step 3: vague times of day ("in the morning").
    match = re.search(r"\b(?:in the |this )?(morning|afternoon|evening)\b", text, re.I)
    if match and when.time is None:
        when.time = PART_OF_DAY[match.group(1).lower()]
        return cut(text, match)

    # Step 4: no time found.
    return text


# The finders, in the order they run. Repeats and "in 20 minutes" go
# first so that their numbers are not mistaken for clock times.
FINDERS = [find_repeat, find_from_now, find_calendar_date, find_day_word,
           find_weekday, find_clock]


def find_when(text, now=None):
    # Finds every date and time phrase in a sentence.
    # Gives back a When object (see the top of this file).

    # Step 1: use the real time now unless one was given (tests give one).
    if now is None:
        now = datetime.now()
    when = When()

    # Step 2: let every finder look at the text. Each one fills in `when`
    #         and cuts its phrase out of the text.
    for finder in FINDERS:
        text = finder(when, text, now)

    # Step 3: tidy the leftover words: single spaces, and no dangling
    #         "on", "at", "for" or "by" at the end.
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"\s+\b(on|at|for|by)$", "", text, flags=re.I)
    when.rest = text.strip(" ,.-")
    return when


# ---------------------------------------------------------------------
# Turning dates and times back into friendly words
# ---------------------------------------------------------------------

def friendly_date(day, today=None):
    # Turns a date into words: 'today', 'tomorrow', 'Friday' or 'Dec 5'.

    # Step 1: how many days away is it?
    if today is None:
        today = date.today()
    gap = (day - today).days

    # Step 2: pick the friendliest way to say it.
    if gap == 0:
        return "today"
    if gap == 1:
        return "tomorrow"
    if gap == -1:
        return "yesterday"
    if 1 < gap < 7:
        return day.strftime("%A")                 # the weekday name
    return day.strftime("%b ") + str(day.day)     # e.g. "Dec 5"


def friendly_time(clock):
    # Turns a time into words: time(15, 30) or '15:30' -> '3:30 PM'.

    # Step 1: if it came as text like "15:30", turn it into a time first.
    if isinstance(clock, str):
        pieces = clock.split(":")
        clock = time(int(pieces[0]), int(pieces[1]))

    # Step 2: change to the 12-hour clock (0 and 12 both show as 12).
    hour = clock.hour % 12
    if hour == 0:
        hour = 12
    if clock.hour < 12:
        am_pm = "AM"
    else:
        am_pm = "PM"
    return f"{hour}:{clock.minute:02d} {am_pm}"


def friendly_minutes(minutes):
    # Turns minutes into words: 45 -> '45 minutes', 90 -> '1 hour 30 minutes'.

    # Step 1: split into whole hours and leftover minutes.
    minutes = int(round(minutes))
    hours = minutes // 60
    minutes = minutes % 60

    # Step 2: say the hours (if any), then the minutes.
    parts = []
    if hours > 0:
        if hours == 1:
            parts.append("1 hour")
        else:
            parts.append(f"{hours} hours")
    if minutes > 0 or len(parts) == 0:
        if minutes == 1:
            parts.append("1 minute")
        else:
            parts.append(f"{minutes} minutes")
    return " ".join(parts)
