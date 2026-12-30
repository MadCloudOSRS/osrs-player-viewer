"""Reads the definitions of the game cache that dress and move a character, on top of those in cache.py."""
from cache import Reader

KIT_GROUP, ITEM_GROUP, EFFECT_GROUP, ROW_GROUP = 3, 10, 13, 38
STRING_TYPE = 36
# The item parameters behind each number: attack and defence (stab, slash, crush, magic, ranged), then melee strength,
# ranged strength (thrown weapons have their own parameter), magic damage in tenths of a percent, prayer, attack speed.
STATS = [(0,), (1,), (2,), (3,), (4,), (5,), (6,), (7,), (8,), (9,), (10,), (12, 189), (299,), (11,), (14,)]


def pairs(r): return [(r.u16(), r.u16()) for _ in range(r.u8())]


def finish(r, what):
    if r.left():
        raise ValueError(f"{r.left()} bytes left over in {what}")


def decode_kit(data):
    """An identity kit: one choice for one body part, such as a hair style."""
    r = Reader(data)
    d = {"part": -1, "models": [], "recolor": [], "retexture": []}
    while op := r.u8():
        if op == 1: d["part"] = r.u8()
        elif op == 2: d["models"] = [r.u16() for _ in range(r.u8())]
        elif op == 3: pass
        elif op == 5: d["models"] = [r.s32() for _ in range(r.u8())]
        elif op == 40: d["recolor"] = pairs(r)
        elif op == 41: d["retexture"] = pairs(r)
        elif 60 <= op < 70: r.u16()
        elif 70 <= op < 80: r.s32()
        else: raise ValueError(f"unknown kit opcode {op} at {r.pos}, so far {d}")
    finish(r, "kit")
    return d


def decode_item(data):
    """`models` and `offset` hold body type A, then B. `slots` is the item's own place, then the places it covers.
    `icon` is the model of its inventory icon."""
    r = Reader(data)
    d = {"name": None, "slots": [], "models": [[], []], "offset": [0, 0], "recolor": [], "retexture": [],
        "category": None, "params": {}, "icon": None}
    while op := r.u8():
        if op == 1: d["icon"] = r.u16()
        elif op == 2: d["name"] = r.string()
        elif op in (13, 14, 27): d["slots"].append(r.s8())
        elif op in (23, 25, 45, 48):
            body = op in (25, 48)
            d["models"][body].insert(0, r.s32() if op > 40 else r.u16())
            d["offset"][body] = r.s8()
        elif op in (24, 78, 26, 79): d["models"][op in (26, 79)].append(r.u16())
        elif op in (46, 47, 49, 50): d["models"][op > 47].append(r.s32())
        elif op == 40: d["recolor"] = pairs(r)
        elif op == 41: d["retexture"] = pairs(r)
        elif op == 94: d["category"] = r.u16()
        elif op == 44: d["icon"] = r.s32()
        elif op in (4, 5, 6, 7, 8, 75, 90, 91, 92, 93, 95, 97, 98, 110, 111, 112, 139, 140, 148, 149): r.u16()
        elif op in (3, 9) or 30 <= op < 40: r.string()
        elif op in (11, 15, 16, 65, 160, 251): pass
        elif op in (12, 51, 52, 53, 54): r.s32()
        elif op in (42, 113, 114, 115): r.u8()
        elif op == 43:
            r.u8()
            while r.u8():
                r.string()
        elif 100 <= op < 110: r.skip(4)
        elif op == 161: r.skip(r.u16() * 2)  # the animations of the newest weapons, without saying which is which
        elif op == 249:
            for _ in range(r.u8()):
                is_string, key = r.u8(), r.u24()
                d["params"][key] = r.string() if is_string else r.s32()
        else: raise ValueError(f"unknown item opcode {op} at {r.pos}, so far {d}")
    finish(r, f"item {d['name']}")
    return d


def stats_of(item):
    """The numbers of the game's equipment screen in the order of STATS, or nothing for an item without any."""
    stats = [sum(item["params"].get(param, 0) for param in params) for params in STATS]
    return stats if any(stats) else []


def decode_effect(data):
    """A visual effect that plays along with an animation: a model with an animation of its own."""
    r = Reader(data)
    d = {"model": None, "seq": None, "ambient": 0, "contrast": 0, "recolor": [], "retexture": []}
    while op := r.u8():
        if op == 1: d["model"] = r.u16()
        elif op == 2: d["seq"] = r.u16()
        elif op == 3: d["model"] = r.s32()
        elif op == 7: d["ambient"] = r.u8()
        elif op == 8: d["contrast"] = r.u8()
        elif op == 40: d["recolor"] = pairs(r)
        elif op == 41: d["retexture"] = pairs(r)
        else: raise ValueError(f"effect opcode {op} at {r.pos}, which the page cannot draw, so far {d}")
    finish(r, "effect")
    return d


def decode_row(data):
    """A row of one of the game's database tables: (table id, {column: [values]})."""
    r = Reader(data)
    table, columns = None, {}
    while op := r.u8():
        if op == 3:
            r.u8()
            while (column := r.u8()) != 255:
                types = [r.usmart() for _ in range(r.u8())]
                columns[column] = [r.string() if t == STRING_TYPE else r.s32()
                               for _ in range(r.usmart()) for t in types]
        elif op == 4:
            table = shift = 0
            while (part := r.u8()) & 128:
                table |= (part & 127) << shift
                shift += 7
            table |= part << shift
        else: raise ValueError(f"unknown row opcode {op} at {r.pos}")
    finish(r, "row")
    return table, columns


def decode_held(data):
    """What an animation puts in the (weapon, shield) places: None keeps the item, 0 hides it, else item id + 512."""
    r = Reader(data)
    weapon = shield = None
    while op := r.u8():
        if op == 1: r.skip(r.u16() * 6)
        elif op == 3: r.skip(r.u8())
        elif op == 6: shield = r.id16()
        elif op == 7: weapon = r.id16()
        elif op == 2: r.u16()
        elif op in (5, 8, 9, 10, 11, 16): r.u8()
        elif op == 12: r.skip(r.u8() * 4)
        elif op in (13, 15): r.skip(4)
        elif op == 14: r.skip(r.u16() * 8)
        elif op == 17: r.skip(r.u8())
        elif op == 18: r.string()
        elif op in (4, 19): pass
        else: raise ValueError(f"unknown sequence opcode {op} at {r.pos}")
    finish(r, "sequence")
    return tuple(None if v is None or v < 0 else v for v in (weapon, shield))
