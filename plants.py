"""Thulir Gardens' plant list: read data/plants_raw.csv and clean it.

The file is the nursery's stock register, with the staff's own care notes typed beside each plant, so it is messy:
codes and prices are written many ways, one row is empty and one plant is typed twice. The care notes are everyday
sentences. Every reply your adviser gives comes from this list, so it must be clean.
"""

import csv
from pathlib import Path

RAW = Path(__file__).parent / "data" / "plants_raw.csv"


def tidy(text):
    """'  Peace   Lily ' becomes 'Peace Lily': no spaces at the ends, one space between words."""
    return " ".join((text or "").split())


def clean_code(text):
    """'tg-105', 'TG105' and ' Tg 105 ' all become 'TG-105'."""
    text = tidy(text).upper().replace("-", "").replace(" ", "")
    letters = text.rstrip("0123456789")
    number = text[len(letters):]
    return f"{letters}-{number}" if number else letters


def clean_price(text):
    """'₹ 1,250' and 'Rs. 120/-' both become a whole number of rupees."""
    text = tidy(text)
    for junk in ["₹", "Rs.", "Rs", "/-", ","]:
        text = text.replace(junk, "")
    return int(float(text.strip() or 0))


def clean_stock(text):
    """'12 nos' gives 12. 'out', 'nil' and an empty box give 0."""
    digits = "".join(c for c in tidy(text) if c.isdigit())
    return int(digits) if digits else 0


def clean_size(note):
    """How much room the plant needs: 'small' (a table), 'medium' (a floor pot), 'large' (a big space). '' if unsaid.
    This one is done for you: read it before you write the next ones."""
    t = tidy(note).lower()
    if any(word in t for word in ("desk", "table", "small pot")):
        return "small"
    if any(word in t for word in ("floor pot", "balcony pot", "medium")):
        return "medium"
    if any(word in t for word in ("ground", "big", "large")):
        return "large"
    return ""


def clean_light(note):
    """Where the plant does well, as a list from 'sun', 'bright' (bright shade) and 'low' (low light). [] if unsaid."""
    t = tidy(note).lower()
    t = t.replace("no direct sun", "").replace("no full sun", "")
    if "any light" in t:
        return ["sun", "bright", "low"]
    spots = []
    if any(words in t for words in ("full sun", "direct sun", "sun lover")):
        spots.append("sun")
    if any(words in t for words in ("bright", "morning sun", "window")):
        spots.append("bright")
    if "low light" in t:
        spots.append("low")
    return spots


def clean_water(note):
    """How much water: 'low' (about once a week), 'medium' (two or three times a week), 'high' (every day). '' if unsaid."""
    t = tidy(note).lower()
    if any(words in t for words in ("daily", "every day")):
        return "high"
    if any(words in t for words in ("twice a week", "alternate day", "topsoil")):
        return "medium"
    if any(words in t for words in ("once a week", "weekly", "10 days", "dry out")):
        return "low"
    return ""


# the notes that mean safe, and the words that mean danger: you fill these in Sprint 1
SAFE_NOTES = ["safe", "pet safe", "safe for pets and kids", "non-toxic"]
DANGER = ["not pet safe", "not safe", "unsafe", "toxic", "poison", "keep away", "thorn", "spine", "irritate"]


def clean_pets(note):
    """Is it safe for pets and children? 'yes' only when the note clearly says so, 'no' for any danger, else 'unknown'."""
    t = tidy(note).lower()
    if t in SAFE_NOTES:
        return "yes"
    if any(word in t for word in DANGER):
        return "no"
    return "unknown"


def plant_from(row):
    """One row of the file as one clean plant."""
    return {
        "code": clean_code(row["code"]),
        "name": tidy(row["name"]).title().replace("Zz ", "ZZ "),
        "also": [tidy(a).lower() for a in row["also_called"].split(";") if tidy(a)],
        "kind": tidy(row["kind"]).lower(),
        "light": clean_light(row["light"]),
        "water": clean_water(row["water"]),
        "size": clean_size(row["size"]),
        "safe": clean_pets(row["pets"]),
        "price": clean_price(row["price"]),
        "stock": clean_stock(row["stock"]),
    }


def load_plants(path=RAW):
    """Every plant in the file, cleaned."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    plants = []
    seen = set()
    for row in rows:
        if not tidy(row["code"]):
            continue
        plant = plant_from(row)
        if plant["code"] in seen:
            continue
        seen.add(plant["code"])
        plants.append(plant)
    return plants