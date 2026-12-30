"""Turns the game's models, colours and animations into the compact data files that the page downloads."""
import colorsys
import functools
import hashlib
import json
import math
import shutil
import zlib
from array import array

from animation import apply_frame, bake_skeletal
from cache import (CONFIGS, FRAMES, KEYFRAMES, MODELS, SEQ_GROUP, SKELETONS, SPRITES, TEXTURES, Cache, Model, decode_frame,
                   decode_keyframes, decode_model, decode_seq, decode_skeleton, decode_sprite)

PACK_SIZE = 1_000_000  # bytes: small enough to download quickly, large enough to keep the number of files low


# --- Models ---

def join_parts(model, first_hat):
    """Lets corners at the same place share one vertex with the bone of the first, as the game does with several models.

    So light runs smoothly across the seam and no gap opens in a move. A hat stays apart, because the model is also shown
    without it: its vertices start at `first_hat`.
    """
    places, new, kept = {}, [], []
    for i, vert in enumerate(model.verts):
        at = places.setdefault((vert, i >= first_hat), len(kept))
        if at == len(kept):
            kept.append(i)
        new.append(at)
    for name in ("verts", "labels", "weights"):
        setattr(model, name, [getattr(model, name)[i] for i in kept])
    for name in ("faces", "uv_faces"):
        setattr(model, name, [tuple(new[i] for i in face) for face in getattr(model, name)])


@functools.lru_cache(8)
def lower_neighbours(model):
    """For each vertex, the connected vertices before it; loose vertices use the previous one."""
    links = [set() for _ in model.verts]
    for a, b, c in model.faces:
        for v, w in ((a, b), (b, c), (c, a)):
            if v != w:
                links[max(v, w)].add(min(v, w))
    return [sorted(link) or ([v - 1] if v else []) for v, link in enumerate(links)]


def pack16(values, links):
    """Packs rows of small integers for zlib: each as the step from the mean of its links, low bytes before high bytes."""
    out = array("H")
    for start in range(0, len(values), len(links)):
        row = values[start:start + len(links)]
        for value, link in zip(row, links):
            count = len(link)
            step = value - ((2 * sum(row[i] for i in link) + count) // (2 * count) if count else 0)
            out.append(step << 1 if step >= 0 else (-step << 1) - 1)  # fails on a step that needs more than 16 bits
    data = out.tobytes()
    return data[0::2] + data[1::2]


# --- Colours: the game lights a model once, in its rest pose ---

def rgb(hsl, brightness=0.6):
    hue, sat, light = (hsl >> 10 & 63) / 64 + 1 / 128, (hsl >> 7 & 7) / 8 + 1 / 16, (hsl & 127) / 128
    return [round(255 * c ** brightness) for c in colorsys.hls_to_rgb(hue, light, sat)]


def cross(a, b):
    return a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]


def minus(a, b): return a[0] - b[0], a[1] - b[1], a[2] - b[2]
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def add_normals(model):
    """Returns the normal of each face, and for each vertex the sum of its smooth faces' normals and their number."""
    face_normals, normals = [], [[0, 0, 0, 0] for _ in model.verts]
    for face, kind in zip(model.faces, model.types):
        a, b, c = (model.verts[i] for i in face)
        normal = cross(minus(b, a), minus(c, a))
        size = math.sqrt(dot(normal, normal)) or 1
        normal = [v * 256 / size for v in normal]
        face_normals.append(normal)
        if kind == 0:
            for i in face:
                for axis in range(3):
                    normals[i][axis] += normal[axis]
                normals[i][3] += 1
    return face_normals, normals


def lit_colors(model, ambient, contrast):
    """RGB for each corner of each face; textured faces get a grey that is multiplied with the texture."""
    ambient, sun = ambient + 64, (-30, -50, -30)
    strength = int(math.sqrt(dot(sun, sun)) * (contrast * 5 + 850)) >> 8
    face_normals, normals = add_normals(model)
    out = bytearray()
    for i, face in enumerate(model.faces):
        for v in face:
            if model.types[i] == 0:
                light = ambient + dot(sun, normals[v]) / (strength * normals[v][3])
            else:
                light = ambient + dot(sun, face_normals[i]) / (strength * 1.5)
            if model.textures[i] >= 0:
                out += bytes([round(max(2, min(126, light)) * 2)] * 3)
            else:
                color = model.colors[i]
                out += bytes(rgb(color & 0xFF80 | int(max(2, min(126, (color & 127) * light / 128)))))
    return bytes(out)


def texture_coords(model):
    out = array("f")
    for face, texture, triangle in zip(model.faces, model.textures, model.uv_faces):
        if texture < 0:
            out.extend([0] * 6)
            continue
        origin, m, n = (model.verts[i] for i in triangle)
        u_axis, v_axis = minus(m, origin), minus(n, origin)
        normal = cross(u_axis, v_axis)
        u_dir, v_dir = cross(v_axis, normal), cross(u_axis, normal)
        for i in face:
            p = minus(model.verts[i], origin)
            out.extend((dot(u_dir, p) / (dot(u_dir, u_axis) or 1), dot(v_dir, p) / (dot(v_dir, v_axis) or 1)))
    return out


# --- Baking ---

@functools.cache
def open_cache():
    """Opened once per worker process: file handles cannot be shared between them."""
    cache = Cache()
    return cache, cache.files(CONFIGS, SEQ_GROUP)


def skeleton_of(seq_id):
    """Returns the skeleton a sequence animates, or None if the local cache does not hold it."""
    cache, seqs = open_cache()
    seq = decode_seq(seqs[seq_id])
    try:
        if seq["maya"] is not None:
            return int.from_bytes(cache.files(KEYFRAMES, seq["maya"] >> 16)[seq["maya"] & 0xFFFF][1:3])
        if seq["frames"]:
            group, file = seq["frames"][0]
            return int.from_bytes(cache.files(FRAMES, group)[file][:2])
    except KeyError:
        pass  # RuneLite only stores what the game has downloaded so far
    return None


class Baker:
    """Bakes NPCs. What they share, such as an animation, is stored once."""

    hats = {}  # model id -> name, for the hats that the game adds after an NPC's own models
    label_fixes = {}  # model id -> {wrong bone label: right one}

    def __init__(self):
        self.cache, self.seqs = open_cache()
        self.blobs, self.baked, self.textures = {}, {}, {}

    def blob(self, data):
        """Stores bytes once and returns their key."""
        data = bytes(data)
        key = hashlib.sha256(data).hexdigest()[:12]
        if key not in self.blobs:
            self.blobs[key] = zlib.compress(data, 9)
        return key

    def only_file(self, index, group):
        return next(iter(self.cache.files(index, group).values()))

    def model(self, npc):
        """Returns the NPC's merged model and the index of its first hat face, or None without a hat."""
        merged, body_faces, first_hat = Model(), None, math.inf
        for i in npc["models"]:
            if i in self.hats and body_faces is None:
                body_faces, first_hat = len(merged.faces), len(merged.verts)
            elif i not in self.hats and body_faces is not None:
                raise ValueError(f"{npc['name']} has body model {i} after a hat")
            part, fixes = decode_model(self.cache.container(MODELS, i)), self.label_fixes.get(i, {})
            part.labels = [fixes.get(label, label) for label in part.labels]
            merged.add(part)
        if body_faces is not None:
            # The Callisto cub's hat has a lower priority than its whole body, so the body would be painted over it.
            lowest = min(merged.priorities[:body_faces])
            merged.priorities[body_faces:] = [max(p, lowest) for p in merged.priorities[body_faces:]]
        if len(npc["models"]) > 1:
            join_parts(merged, first_hat)
        for old, new in npc["recolor"]:  # one after the other, as in the game: a later pair can act on an earlier one
            merged.colors = [new if color == old else color for color in merged.colors]
        return merged, body_faces

    def frames(self, model, seq_id):
        """Returns ([ticks per frame], [(vertices, alphas) per frame]); a tick is 20 ms."""
        by_label, faces_by_label = {}, {}
        for i, label in enumerate(model.labels):
            by_label.setdefault(label, []).append(i)
        for i, label in enumerate(model.face_labels):
            faces_by_label.setdefault(label, []).append(i)
        seq = decode_seq(self.seqs[seq_id])
        if seq["maya"] is not None:
            skeleton_id, curves = decode_keyframes(self.cache.files(KEYFRAMES, seq["maya"] >> 16)[seq["maya"] & 0xFFFF])
            skeleton = decode_skeleton(self.only_file(SKELETONS, skeleton_id))
            return bake_skeletal(model, faces_by_label, skeleton, curves, *seq["range"])
        poses = []
        for group, file in seq["frames"]:
            data = self.cache.files(FRAMES, group)[file]
            skeleton = decode_skeleton(self.only_file(SKELETONS, int.from_bytes(data[:2])))
            poses.append(apply_frame(model, by_label, faces_by_label, skeleton, decode_frame(data, skeleton[0])))
        return seq["lengths"], poses

    def animation(self, models, model, seq_id):
        key = (tuple(models), seq_id)
        if key not in self.baked:
            ticks, poses = self.frames(model, seq_id) if seq_id is not None else ([1], [(model.verts, model.alphas)])
            # Each frame is stored as the difference with the one before it, all x first, then y, then z.
            previous, deltas = [0] * (len(model.verts) * 3), []
            for verts, _ in poses:
                current = [round(v[axis]) for axis in range(3) for v in verts]
                deltas += (a - b for a, b in zip(current, previous))
                previous = current
            self.baked[key] = {"t": ticks, "v": self.blob(pack16(deltas, lower_neighbours(model)))}
            if any(alphas != model.alphas for _, alphas in poses):
                self.baked[key]["a"] = self.blob(b"".join(bytes(alphas) for _, alphas in poses))
        return self.baked[key]

    def animations(self, npc, model):
        """The NPC's own animations, the ones it stands and moves with first, and then its emotes."""
        named = {}
        for name in ("Idle", "Walk", "Run", "Crawl", *npc["anims"]):
            seq_id = npc["anims"].get(name, -1)
            if seq_id >= 0:
                named.setdefault(seq_id, name)
        anims = [{"name": name, "id": seq_id, **self.animation(npc["models"], model, seq_id)}
                 for seq_id, name in (named or {None: "Still"}).items()]
        emotes = npc.get("emotes", [])
        for number, seq_id in enumerate(emotes, 1):
            name = "Emote" if len(emotes) == 1 else f"Move {number}"
            anims.append({"name": name, "id": seq_id, "emote": 1, **self.animation(npc["models"], model, seq_id)})
        return anims

    def skin(self, npc_id, npc):
        """Returns what the page needs to show an NPC. The short names hold the keys of blobs."""
        model, body_faces = self.model(npc)
        corners = [i for face in model.faces for i in face]
        skin = {
            "id": npc_id, "name": npc["name"], "scale": [s / 128 for s in npc["scale"]],
            "f": self.blob(pack16(corners, [[i - 1] if i else [] for i in range(len(corners))])),
            "c": self.blob(lit_colors(model, npc["ambient"], npc["contrast"])),
            "a": self.blob(model.alphas), "p": self.blob(model.priorities),
            "anims": self.animations(npc, model),
        }
        if body_faces is not None:
            skin["body"] = body_faces  # the page draws only the faces before this one
        used = {t for t in model.textures if t >= 0}
        if used:
            if len(used) > 1:
                raise ValueError(f"{npc['name']} uses several textures, the viewer supports one per skin: {used}")
            skin["tex"] = used.pop()
            skin["uv"] = self.blob(texture_coords(model).tobytes())
            skin["textured"] = self.blob([t >= 0 for t in model.textures])
            self.textures[skin["tex"]] = self.texture(skin["tex"])
        return skin

    def texture(self, texture_id):
        data = self.cache.files(TEXTURES, 0)[texture_id]
        width, height, pixels = decode_sprite(self.only_file(SPRITES, int.from_bytes(data[:2])))
        return {"w": width, "h": height, "dir": data[-2], "speed": data[-1], "px": self.blob(pixels)}


# --- The data files ---

def groups_of(skins):
    """Returns the keys of what the page downloads together: all looks in their first animation, and all other moves."""
    looks, moves = [], []
    for skin in skins:
        looks += [skin[name] for name in ("f", "c", "a", "p", "uv", "textured") if name in skin]
        for at, anim in enumerate(skin["anims"]):
            (moves if at else looks).extend(anim[name] for name in ("v", "a") if name in anim)
    return [looks, moves]


def split(keys, blobs):
    """Yields the keys in parts whose blobs fill one pack each."""
    part, size = [], 0
    for key in keys:
        if part and size + len(blobs[key]) > PACK_SIZE:
            yield part
            part, size = [], 0
        part.append(key)
        size += len(blobs[key])
    if part:
        yield part


def write_data(folder, index, groups, blobs):
    """Replaces the folder by index.json and packs of blobs. A pack is named after its content, so it can be cached."""
    if lost := blobs.keys() - {key for group in groups for key in group}:
        raise ValueError(f"{len(lost)} blobs belong to no group, such as {min(lost)}")
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    packs, stored = {}, set()
    for group in groups:
        new = [key for key in dict.fromkeys(group) if key not in stored]
        stored.update(new)
        for part in split(new, blobs):
            data = b"".join(blobs[key] for key in part)
            name = f"{hashlib.sha256(data).hexdigest()[:16]}.bin"
            (folder / name).write_bytes(data)
            packs[name] = [[key, len(blobs[key])] for key in part]
    (folder / "index.json").write_text(json.dumps({**index, "packs": packs}, separators=(",", ":")) + "\n")
