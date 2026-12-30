"""Picks the items to list: one per name, without the states of an item such as its charges, poison or wear."""
import json
import re

from cache import CONFIGS
from definitions import ITEM_GROUP, decode_item, stats_of
from runelite import constants
from stances import moves_of

SLOTS = {0: "Head", 1: "Cape", 2: "Neck", 3: "Weapon", 4: "Body", 5: "Shield", 7: "Legs", 9: "Hands", 10: "Feet",
         12: "Ring", 13: "Ammo"}
WEAPON = 3
NEVER_DRAWN = (12, 13)  # rings and ammo have no model on the character, only stats and an icon
TEST_ITEMS = ("BETA_ITEM", "DUMMY_")  # doubles of real items, with other stats
# Minigame items that take the place of the hair or the jaw, listed with the head and cape items they look like.
MOVED_SLOTS = {8: [0, 8], 11: [1, 11]}
# What the game adds to the name of an item in some state. Charges can also be the level of an item, such as Shayzien
# armour (5): then there is no item without the number.
STATE = re.compile(r"\((p\+{0,2}|kp|l|u|uncharged|inactive|inert|broken|empty|full)\)| (0|25|50|75|100)$"
                   r"| (\d+/10|full)(?=\(|$)")
CHARGES = re.compile(r"\(\d+\)")
VARIANT = re.compile(r"(\([^()]*\)| \d+)+$")
# Colours of Graceful and crests of kiteshields and heraldic helms that RuneLite calls something else than the wiki.
COLOUR_NAMES = {"SKILLCAPECOLOUR": "Agility Arena", "WYRM": "Varlamore", "HAM": "HAM"}
COLOURED = re.compile(r"(?:ZEAH_)?GRACEFUL_[A-Z]+_(?!WORN)([A-Z]+)|POH_(?:SHIELD|HELMET)_([A-Z]+)")


def with_colour(name, constant):
    """Adds the colour or the crest to a name that several looks share, as the wiki does. The game only has a number."""
    found = COLOURED.match(constant)
    if not found:
        return name
    colour = found[1] or found[2]
    return f"{name} ({COLOUR_NAMES.get(colour, colour.capitalize())})"


def plain_name(item):
    return item["name"].replace(" (", "(")


def listing_order(entry):
    """The regular item first: a name without a number, a short name, one with stats, as it is worn."""
    item_id, item = entry
    return (any(map(str.isdigit, item["name"])), len(re.sub(r"\d", "", item["name"])), not stats_of(item),
            not item.get("constant", "").endswith("WORN"), item_id)


def regular_items(found):
    """The ids of the items to list."""
    names = {(plain_name(item), item["slots"][0]) for item in found.values()}
    seen, kept = set(), set()
    for item_id, item in sorted(found.items(), key=listing_order):
        name, slot = STATE.sub("", plain_name(item)), item["slots"][0]
        if (CHARGES.sub("", name), slot) in names:
            name = CHARGES.sub("", name)
        look = [item[key] for key in ("models", "recolor", "retexture")]
        same = {(name, slot), (VARIANT.sub("", name), slot, json.dumps([look, stats_of(item)]))}
        if not same & seen:
            kept.add(item_id)
            seen |= same
    return kept


def wearable_items(decoded):
    """The items that can be worn and seen or that have stats, with the names and the slots to list them by."""
    names, wearable = constants("ItemID"), {}
    for item_id, item in decoded.items():
        constant, slots = names.get(item_id, ""), item["slots"]
        if not item["name"] or not slots or constant.startswith(TEST_ITEMS):
            continue
        slots = MOVED_SLOTS.get(slots[0], slots)
        if slots[0] in SLOTS and (any(item["models"]) or slots[0] in NEVER_DRAWN):
            wearable[item_id] = {**item, "name": with_colour(item["name"], constant), "slots": slots,
                                 "constant": constant}
    return wearable


def item_rows(packer, needed):
    """What the page has to know of the items to list and of those that animations need.

    An item that is not listed has no name and no slots. `slots` is its own place, then the places it covers, and
    `models` and `offset` are for body type A, then B.
    """
    decoded = {i: decode_item(data) for i, data in packer.cache.files(CONFIGS, ITEM_GROUP).items()}
    wearable = wearable_items(decoded)
    listed, rows = regular_items(wearable), []
    for item_id in sorted(listed | needed & decoded.keys()):
        shown = item_id in listed
        item = wearable[item_id] if shown else {**decoded[item_id], "name": "", "slots": []}
        models = [model for body in item["models"] for model in body]
        if item_id not in needed and models and all(packer.is_empty(model) for model in models):
            continue  # nothing to see in the game either
        row = {"id": item_id, "name": item["name"], "slots": item["slots"],
               "models": [[packer.worn(model) for model in body] for body in item["models"]], "offset": item["offset"],
               **packer.look(item), "stats": stats_of(item)}
        if shown and item["slots"][0] == WEAPON:
            row["moves"] = moves_of(item_id, item["name"], item["category"])
        rows.append(row)
    return rows
