"""
format_detector.py
FORMAT DETECTOR (final project): given ONLY a raw time number (no database name,
no column label), name the format and unit that fit its size.

How it decides:
  1. Try every combination of 3 epochs x 4 units:
       epochs: Unix (1970-01-01), Cocoa (2001-01-01), WebKit (1601-01-01)
       units:  seconds, milliseconds, microseconds, nanoseconds
  2. Keep a combination only if the date it gives falls inside a plausible
     window that is fixed in advance (default 2020 to 2030).
  3. Exactly one fits  -> NAMED       (the format and unit are returned)
     two or more fit   -> AMBIGUOUS   (flag the record, do not guess)
     none fit          -> UNRECOGNIZED (flag the record, do not guess)

Python's standard library only.
"""
from datetime import datetime, timedelta, timezone
from fractions import Fraction

# Fixed in advance. Change them here and every result in the project follows.
WINDOW_START_YEAR = 2020
WINDOW_END_YEAR = 2030

EPOCHS = {
    "Unix": datetime(1970, 1, 1, tzinfo=timezone.utc),
    "Cocoa": datetime(2001, 1, 1, tzinfo=timezone.utc),
    "WebKit": datetime(1601, 1, 1, tzinfo=timezone.utc),
}
UNITS = {  # units per second
    "seconds": 1,
    "milliseconds": 1_000,
    "microseconds": 1_000_000,
    "nanoseconds": 1_000_000_000,
}


def interpret(value, epoch_name, unit_name):
    """Read `value` as this epoch and unit. Returns a UTC datetime, or None
    if the result cannot be a date at all."""
    # Fraction keeps big integers (a 17-digit WebKit number) exact.
    seconds = Fraction(value) / UNITS[unit_name]
    try:
        return EPOCHS[epoch_name] + timedelta(microseconds=round(seconds * 1_000_000))
    except OverflowError:
        return None


def candidates(value, start_year=None, end_year=None):
    """Every (format, unit, utc datetime) whose date lands inside the window."""
    start_year = WINDOW_START_YEAR if start_year is None else start_year
    end_year = WINDOW_END_YEAR if end_year is None else end_year
    found = []
    for epoch_name in EPOCHS:
        for unit_name in UNITS:
            dt = interpret(value, epoch_name, unit_name)
            if dt is not None and start_year <= dt.year <= end_year:
                found.append((epoch_name, unit_name, dt))
    return found


def detect(value, start_year=None, end_year=None):
    """Decide the format of one raw number.

    Returns a dict:
      status   'NAMED', 'AMBIGUOUS' or 'UNRECOGNIZED'
      format   e.g. 'Cocoa'   (only when NAMED)
      unit     e.g. 'seconds' (only when NAMED)
      utc      datetime       (only when NAMED)
      fits     list of 'Format unit' strings that fit the window
    """
    fits = candidates(value, start_year, end_year)
    names = [f"{e} {u}" for e, u, _ in fits]
    if len(fits) == 1:
        e, u, dt = fits[0]
        return {"status": "NAMED", "format": e, "unit": u, "utc": dt, "fits": names}
    if len(fits) == 0:
        return {"status": "UNRECOGNIZED", "fits": names}
    return {"status": "AMBIGUOUS", "fits": names}


if __name__ == "__main__":
    # Quick demo on the number from the guide.
    for window in [(2020, 2030), (1990, 2030)]:
        r = detect(792748800, *window)
        print(f"window {window[0]}-{window[1]}: 792748800 -> {r['status']}  fits: {r['fits']}")
