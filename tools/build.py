"""Packs every body part, worn item and player animation from RuneLite's local game cache into docs/data."""
import functools
import math
import re
from array import array
from collections import defaultdict
from pathlib import Path

from bake import Baker, write_data
from cache import CONFIGS, FRAMES, KEYFRAMES, MODELS, SKELETONS, decode_frame, decode_model, decode_seq, decode_skeleton
from definitions import EFFECT_GROUP, KIT_GROUP, ROW_GROUP, decode_effect, decode_held, decode_kit, decode_row
from items import SLOTS, item_rows
from pictures import ICON_COLUMNS, icon_sheets, sheet_names, slot_pictures
from runelite import constants
from stances import BODY_B, moves_of

DATA = Path(__file__).parent.parent / "docs/data"
PLAYER_SKELETON = 0
NO_BONE = 255
TEXTURE_UNITS = 16  # what graphics cards offer a page at the least; WebGL itself promises only 8
# Body parts: (name, database table with the styles, place in the outfit). The kits of body type B are 7 parts further.
PARTS = [("Hair", 37, 8), ("Facial hair", 38, 11), ("Torso", 65, 4), ("Arms", 66, 6), ("Hands", 69, 9), ("Legs", 67, 7),
         ("Feet", 68, 10)]
# The client's own colours, as (name, shades), and each shade as (kit colour, choices).
# They are in RuneLite's injected-client jar, in the class that has 6798 next to 8741.
CLOTHES = [8, 5281, 10438, 3650, 38214, 43691, 200, 571, 908, 21830, 28946, 49835, 51526]
COLOURS = [
    ("Hair", [
        (6798, [6798, 107, 10283, 16, 4797, 7744, 5799, 4634, 33697, 22433, 2983, 54193, *CLOTHES, 43414, 937, 8130,
                52114, 30385]),
        (55232, [6554, 115, 10304, 28, 5702, 7756, 5681, 4510, 33701, 22437, 2859, 54197, 16, 5157, 10446, 3658, 38222,
                 43571, 472, 580, 784, 21966, 28950, 49839, 51534, 43420, 945, 8144, 52122, 30389])]),
    ("Torso", [
        (8741, [8741, 12, 64030, 43162, 7735, 8404, 1701, 38430, 24094, 10153, 56621, 4783, 1341, 16578, 35003, 25239,
                *CLOTHES]),
        (9104, [9104, 10275, 7595, 3610, 7975, 8526, 918, 38802, 24466, 10145, 58654, 5027, 1457, 16565, 34991, 25486,
                24, 5392, 10429, 3673, 38201, 43579, 192, 687, 412, 21821, 28835, 50076, 51517])]),
    ("Legs", [
        (25238, [25238, 8742, 12, 64030, 43162, 7735, 8404, 1701, 38430, 24094, 10153, 56621, 4783, 1341, 16578, 35003,
                 *CLOTHES])]),
    ("Feet", [(4626, [4626, 11146, 6439, 12, 4758, 10270])]),
    ("Skin", [(4550, [4550, 4537, 5681, 5673, 5790, 6806, 8076, 4574, 17050, 0, 127, 33715, 47545, 918])]),
]
# The emote tab, in its order; the rest is found by name in the list of all animations.
EMOTES = {
    "Yes": 855, "No": 856, "Bow": 858, "Angry": 859, "Think": 857, "Wave": 863, "Shrug": 2113, "Cheer": 862,
    "Beckon": 864, "Laugh": 861, "Jump for joy": 2109, "Yawn": 2111, "Dance": 866, "Jig": 2106, "Spin": 2107,
    "Headbang": 2108, "Cry": 860, "Blow kiss": 1374, "Panic": 2105, "Raspberry": 2110, "Clap": 865, "Salute": 2112,
    "Goblin bow": 2127, "Goblin salute": 2128, "Glass box": 1131, "Climb rope": 1130, "Lean": 1129, "Glass wall": 1128,
    "Idea": 4276, "Stamp": 4278, "Flap": 4280, "Slap head": 4275, "Zombie walk": 3544, "Zombie dance": 3543,
    "Scared": 2836, "Rabbit hop": 6111, "Sit up": 874, "Push up": 872, "Star jump": 870, "Jog": 868,
    "Zombie hand": 1708, "Hypermobile drinker": 7131, "Air guitar": 4751, "Explore": 8541, "Flex": 8917,
    "Party": 10031, "Trick": 10503, "Fortis salute": 10796, "Crab dance": 10051, "Sit down": 10053,
}
# The emotes of the capes, as (animation, effect). Hitpoints has another effect for body type B.
CAPES = {
    "Attack": (4959, 823), "Strength": (4981, 828), "Defence": (4961, 824), "Ranged": (4973, 832),
    "Prayer": (4979, 829), "Magic": (4939, 813), "Runecraft": (4947, 817), "Construction": (4953, 820),
    "Hitpoints": (4971, 833, 834), "Agility": (4977, 830), "Herblore": (4969, 835), "Thieving": (4965, 826),
    "Crafting": (4949, 818), "Fletching": (4937, 812), "Slayer": (4967, 827), "Hunter": (5158, 907),
    "Mining": (4941, 814), "Smithing": (4943, 815), "Fishing": (4951, 819), "Cooking": (4955, 821),
    "Firemaking": (4975, 831), "Woodcutting": (4957, 822), "Farming": (4963, 825), "Sailing": (13077, 3560),
    "Quest point": (4945, 816), "Achievement diary": (2709, 323), "Music": (4751, 1239), "Max": (7121, 1286),
    "Banana": (8855, 2),
}


# --- Packing: the page unpacks these in docs/character.js ---

def pack(values):
    """16-bit numbers for zlib: sign in the lowest bit, then all low bytes before all high bytes."""
    data = array("H", [(v << 1 ^ v >> 15) & 0xFFFF for v in values]).tobytes()
    return data[0::2] + data[1::2]


def pack_row(values):
    """As pack, but each number as the step from the one before it, which wraps around at 16 bits."""
    return pack([(v - before + 32768 & 0xFFFF) - 32768 for v, before in zip(values, [0, *values])])


def pack_model(model):
    """The layout that readModel expects."""
    textured = any(t >= 0 for t in model.textures)
    corners = [v for face in model.faces for v in face]
    parts = [array("H", [len(model.verts), len(model.faces), textured]).tobytes(),
             pack_row([v[axis] for axis in range(3) for v in model.verts]), pack_row(corners), pack_row(model.colors)]
    if textured:
        parts += [pack_row(model.textures), pack_row([v for face in model.uv_faces for v in face])]
    parts += [bytes(v & 255 for v in row)
              for row in (model.labels, model.types, model.priorities, model.alphas, model.face_labels)]
    return b"".join(parts)


def pack_animation(ticks, frames):
    """The layout that readAnimation expects. `frames` holds each frame's (group, x, y, z) steps."""
    unique = list(dict.fromkeys(map(tuple, frames)))
    steps = [step for frame in unique for step in frame]
    order = {frame: i for i, frame in enumerate(unique)}
    head = array("H", [len(ticks), len(unique), *ticks, *(order[tuple(f)] for f in frames), *map(len, unique)])
    return b"".join([head.tobytes(), bytes(s[0] for s in steps),
                     *(pack([s[axis] for s in steps]) for axis in (1, 2, 3))])


def bind_loose(model):
    """Lets vertices without a bone follow the bone nearest to them; otherwise they stay behind in a move.

    The game does leave them behind: it shows as spikes on some hoods and bows. They follow one bone together, so a
    loose face between the feet is not pulled apart.
    """
    loose = [i for i, label in enumerate(model.labels) if label == NO_BONE]
    bound = [i for i, label in enumerate(model.labels) if label != NO_BONE]
    if loose and bound:
        _, nearest = min((math.dist(model.verts[i], model.verts[j]), j) for i in loose for j in bound)
        model.labels = [model.labels[nearest] if label == NO_BONE else label for label in model.labels]


class Packer(Baker):
    """Stores the models of the character. The page dresses, colours and poses them itself."""

    def __init__(self):
        super().__init__()
        self.models, self.keys, self.used_textures = {}, {}, set()

    def model(self, model_id):
        if model_id not in self.models:
            self.models[model_id] = decode_model(self.cache.container(MODELS, model_id))
        return self.models[model_id]

    def is_empty(self, model_id):
        return not self.model(model_id).faces

    def store(self, model):
        self.used_textures |= {t for t in model.textures if t >= 0}
        return self.blob(pack_model(model))

    def worn(self, model_id):
        if model_id not in self.keys:
            bind_loose(self.model(model_id))
            self.keys[model_id] = self.store(self.model(model_id))
        return self.keys[model_id]

    def look(self, definition):
        """The colours and textures to replace, as [old, new, old, new, ..]."""
        self.used_textures |= {new for _, new in definition["retexture"]}
        return {key: [v for pair in definition[key] for v in pair] for key in ("recolor", "retexture")}


# --- Animations ---

def player_animations(cache, seqs):
    """Yields (id, ticks, frames as lists of steps) for every sequence on the player's skeleton."""
    kinds = decode_skeleton(next(iter(cache.files(SKELETONS, PLAYER_SKELETON).values())))[0]
    group_files = functools.cache(lambda group: cache.files(FRAMES, group))
    for seq_id, data in seqs.items():
        seq = decode_seq(data)
        try:
            if seq["maya"] is not None:
                skeleton = int.from_bytes(cache.files(KEYFRAMES, seq["maya"] >> 16)[seq["maya"] & 0xFFFF][1:3])
                if skeleton == PLAYER_SKELETON:
                    raise ValueError(f"player animation {seq_id} uses the newer keyframes, which the page cannot play")
            frames = [group_files(group)[file] for group, file in seq["frames"]]
        except KeyError:
            continue  # RuneLite only stores what the game has downloaded so far
        if frames and all(int.from_bytes(f[:2]) == PLAYER_SKELETON for f in frames):
            yield seq_id, seq["lengths"], [decode_frame(f, kinds) for f in frames]


def readable(name):
    return re.sub(r"^human ", "", name.replace("_", " ").lower()).capitalize()


def animations(packer):
    """`held` is what an animation puts in the hands, as [weapon, shield]: -1 keeps the item, 0 hides it."""
    names, rows = constants("AnimationID"), []
    for seq_id, ticks, frames in player_animations(packer.cache, packer.seqs):
        name = readable(names[seq_id]) if seq_id in names else f"Unnamed {seq_id}"
        held = [-1 if v is None else max(0, v - 512) for v in decode_held(packer.seqs[seq_id])]
        rows.append({"id": seq_id, "name": name, "motion": packer.blob(pack_animation(ticks, frames)), "held": held})
    return rows


def effect(packer, effect_id):
    found = decode_effect(packer.cache.files(CONFIGS, EFFECT_GROUP)[effect_id])
    seq = decode_seq(packer.seqs[found["seq"]])
    frames = [packer.cache.files(FRAMES, group)[file] for group, file in seq["frames"]]
    skeletons = {int.from_bytes(frame[:2]) for frame in frames}
    if len(skeletons) != 1:
        raise ValueError(f"effect {effect_id} has skeletons {skeletons}, the page can play one")
    kinds, labels, _ = decode_skeleton(packer.only_file(SKELETONS, skeletons.pop()))
    motion = pack_animation(seq["lengths"], [decode_frame(frame, kinds) for frame in frames])
    return {"model": packer.store(packer.model(found["model"])), **packer.look(found), "ambient": found["ambient"],
            "contrast": found["contrast"], "skeleton": [kinds, labels], "motion": packer.blob(motion)}


# --- The character ---

def body_parts(packer):
    """Returns the choices for each part, with a kit for body type A and one for B, and the kits by number."""
    tables = defaultdict(list)
    for _, data in sorted(packer.cache.files(CONFIGS, ROW_GROUP).items()):
        table, columns = decode_row(data)
        tables[table].append(columns)
    parts = []
    for name, table, place in PARTS:
        styles = []
        for row in tables[table]:
            styles.append({"name": row[0][0], "kits": [row[1][0], row[2][0]]})
            if name == "Hair" and 4 in row:
                styles.append({"name": f"{row[0][0]}, worn up", "kits": [row[4][0], row[5][0]]})
        parts.append({"name": name, "place": place, "styles": styles})
    files = packer.cache.files(CONFIGS, KIT_GROUP)
    kits = {}
    for i in sorted({i for part in parts for style in part["styles"] for i in style["kits"]}):
        kit = decode_kit(files[i])
        kits[i] = {"models": [packer.worn(model) for model in kit["models"]], **packer.look(kit)}
    return parts, kits


def check(index):
    """Stops the build when a list in this folder does not fit the game any more."""
    known = {anim["id"] for anim in index["anims"]}
    used = {*weapon_moves(index), *EMOTES.values(), *(anim for anim, *_ in CAPES.values())}
    if missing := sorted(used - known):
        raise ValueError(f"animations in stances.py, EMOTES or CAPES that are not for the player's skeleton: {missing}")
    if len(index["textures"]) > TEXTURE_UNITS:
        raise ValueError(f"{len(index['textures'])} textures, the page can hold {TEXTURE_UNITS}")


def weapon_moves(index):
    """The animations of bare hands and of every weapon, also those for body type B."""
    lists = [index["bare"], *(item["moves"] for item in index["items"] if "moves" in item)]
    return {move for moves in lists for _, move in moves} | {*index["bodyB"].values()}


# --- The data files ---

def groups_of(index):
    """Returns the keys of what the page downloads together: first what every character needs."""
    motions = {anim["id"]: anim["motion"] for anim in index["anims"]}
    effects = [effect for choices in index["effects"].values() for effect in choices]
    groups = [[texture["px"] for texture in index["textures"].values()],
              [model for kit in index["kits"].values() for model in kit["models"]]
              + [motions[i] for i in sorted(weapon_moves(index))],
              [motions[i] for i in (*index["emotes"].values(), *index["capes"].values())]
              + [effect[name] for effect in effects for name in ("model", "motion")]]
    slots = defaultdict(list)
    for item in index["items"]:
        slots[item["slots"][0] if item["slots"] else None] += [model for body in item["models"] for model in body]
    return [*groups, *slots.values(), list(motions.values())]


def page_index(packer):
    """Returns everything that index.json holds but for the icons and the packs."""
    anims, (parts, kits) = animations(packer), body_parts(packer)
    items = item_rows(packer, {held for anim in anims for held in anim["held"] if held > 0})
    effects = {anim: [effect(packer, i) for i in ids] for anim, *ids in CAPES.values()}
    kinds, labels, _ = decode_skeleton(packer.only_file(SKELETONS, PLAYER_SKELETON))
    index = {"slots": SLOTS, "pictures": slot_pictures(packer.cache), "parts": parts, "colours": COLOURS, "kits": kits,
             "items": items, "bare": moves_of(-1, "", None), "bodyB": BODY_B, "emotes": EMOTES,
             "capes": {name: anim for name, (anim, *_) in CAPES.items()}, "effects": effects, "anims": anims,
             "skeleton": [kinds, labels], "textures": {t: packer.texture(t) for t in sorted(packer.used_textures)}}
    check(index)
    return index


def main():
    packer = Packer()
    index, listed = page_index(packer), defaultdict(list)
    for item in index["items"]:
        if item["slots"]:
            listed[item["slots"][0]].append(item["id"])
    sheets = icon_sheets(packer.cache, listed)
    index["icons"] = {"columns": ICON_COLUMNS, "sheets": sheet_names(sheets)}
    write_data(DATA, index, groups_of(index), packer.blobs)
    for slot, name in index["icons"]["sheets"].items():
        (DATA / name).write_bytes(sheets[slot])
    print(f"{len(index['items'])} items, {len(index['kits'])} body parts, {len(index['anims'])} animations, "
          f"{sum(file.stat().st_size for file in DATA.iterdir()) / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
