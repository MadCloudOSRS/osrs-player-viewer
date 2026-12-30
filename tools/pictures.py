"""Makes the pictures of the page: the inventory icons of the items and the game's own slots."""
import base64
import hashlib
import os
import struct
import subprocess
import tempfile
import zlib
from pathlib import Path

from cache import CONFIGS, MODELS, SPRITES, TEXTURES, decode_sprite
from definitions import ITEM_GROUP, decode_item
from runelite import library

ICON_COLUMNS = 64  # icons in a row of a sheet
# The game's own pictures: each empty slot, the stone tile behind the slots and the button for the total stats.
SLOT_SPRITES = {0: 156, 1: 157, 2: 158, 3: 159, 4: 161, 5: 162, 7: 163, 9: 164, 10: 165, 12: 160, 13: 166,
                "tile": 170, "total": 675}


def icon_sheets(cache, ids_by_slot):
    """Returns a PNG file per slot with the icons of its items, in the order of their ids. Icons.java draws them."""
    files, textures = cache.files(CONFIGS, ITEM_GROUP), cache.files(TEXTURES, 0)
    items = {i: files[i] for ids in ids_by_slot.values() for i in ids}
    models = {decode_item(data)["icon"] for data in items.values()}
    sprites = {int.from_bytes(data[:2]) for data in textures.values()}
    needed = {"item": items, "texture": textures, "model": {i: cache.container(MODELS, i) for i in models},
              "sprite": {i: next(iter(cache.files(SPRITES, i).values())) for i in sprites}}
    jars = os.pathsep.join(str(library(name)) for name in ("net.runelite/cache", "org.slf4j/slf4j-api"))
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        for kind, contents in needed.items():
            for number, data in contents.items():
                (folder / f"{kind}-{number}").write_bytes(data)
        for slot, ids in ids_by_slot.items():
            (folder / f"ids-{slot}").write_text("\n".join(map(str, ids)))
        subprocess.run(["java", "-Djava.awt.headless=true", "-cp", jars, Path(__file__).parent / "Icons.java", folder,
                        str(ICON_COLUMNS)], check=True, capture_output=True)
        return {slot: (folder / f"sheet-{slot}.png").read_bytes() for slot in ids_by_slot}


def sheet_names(sheets):
    """The file names of the sheets: also after their content, so that they can be cached like the packs."""
    return {slot: f"{hashlib.sha256(data).hexdigest()[:16]}.png" for slot, data in sheets.items()}


def slot_pictures(cache):
    """Returns the pictures of the slots as addresses that the page can use directly."""
    return {name: png(*centred(*decode_sprite(next(iter(cache.files(SPRITES, i).values())))))
            for name, i in SLOT_SPRITES.items()}


def centred(width, height, rgba):
    """The picture with what is visible in the middle: the game leaves uneven space around it."""
    seen = [divmod(i, width) for i in range(width * height) if rgba[i * 4 + 3]]
    down, right = ((size - 1 - min(at) - max(at)) // 2 for size, at in zip((height, width), zip(*seen)))
    shift = (down * width + right) * 4  # nothing visible crosses an edge, so the bytes can move as one row
    return width, height, rgba[-shift:] + rgba[:-shift]


def png(width, height, rgba):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    lines = b"".join(b"\0" + rgba[y * width * 4:(y + 1) * width * 4] for y in range(height))
    file = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(lines)) + chunk(b"IEND", b""))
    return "data:image/png;base64," + base64.b64encode(file).decode()
