"""Reads the OSRS game cache that RuneLite keeps on disk, and the definitions the viewer needs."""
import bz2
import struct
import zlib
from pathlib import Path

CACHE_DIR = Path.home() / ".runelite/jagexcache/oldschool/LIVE"
FRAMES, SKELETONS, CONFIGS, MODELS, SPRITES, TEXTURES, KEYFRAMES = 0, 1, 2, 7, 8, 9, 22
NPC_GROUP, SEQ_GROUP = 9, 12


class Reader:
    def __init__(self, data, pos=0):
        self.data, self.pos = data, pos

    def _unpack(self, fmt, size):
        value = struct.unpack_from(fmt, self.data, self.pos)[0]
        self.pos += size
        return value

    def u8(self): return self._unpack(">B", 1)
    def s8(self): return self._unpack(">b", 1)
    def u16(self): return self._unpack(">H", 2)
    def s16(self): return self._unpack(">h", 2)
    def s32(self): return self._unpack(">i", 4)
    def f32(self): return self._unpack(">f", 4)
    def u24(self): return self.u8() << 16 | self.u16()
    def id16(self): return -1 if (v := self.u16()) == 0xFFFF else v

    def smart(self):
        return self.u8() - 64 if self.data[self.pos] < 128 else self.u16() - 49152

    def usmart(self):
        return self.u8() if self.data[self.pos] < 128 else self.u16() - 32768

    def big_smart(self):
        if self.data[self.pos] >= 128:
            return self.s32() & 0x7FFFFFFF
        return self.id16()

    def string(self):
        end = self.data.index(0, self.pos)
        value = self.data[self.pos:end].decode("cp1252")
        self.pos = end + 1
        return value

    def skip(self, count): self.pos += count
    def left(self): return len(self.data) - self.pos


class Cache:
    def __init__(self, path=CACHE_DIR):
        self.path = Path(path)
        self.dat = open(self.path / "main_file_cache.dat2", "rb")
        self.idx, self.refs = {}, {}

    def raw(self, index, group):
        if index not in self.idx:
            self.idx[index] = (self.path / f"main_file_cache.idx{index}").read_bytes()
        entry = self.idx[index][group * 6:group * 6 + 6]
        size, sector = int.from_bytes(entry[:3]), int.from_bytes(entry[3:])
        if len(entry) < 6 or not sector:
            raise KeyError(f"group {group} of index {index} is not in the local cache")
        header = 10 if group > 0xFFFF else 8
        out, part = bytearray(), 0
        while len(out) < size:
            self.dat.seek(sector * 520)
            block = self.dat.read(520)
            found = int.from_bytes(block[:header - 6])
            if found != group or int.from_bytes(block[header - 4 - 2:header - 4]) != part or block[header - 1] != index:
                raise ValueError(f"corrupt sector {sector} for index {index} group {group}")
            sector = int.from_bytes(block[header - 4:header - 1])
            out += block[header:header + size - len(out)]
            part += 1
        return bytes(out)

    def container(self, index, group):
        data = self.raw(index, group)
        kind, length = data[0], int.from_bytes(data[1:5])
        if kind == 0:
            return data[5:5 + length]
        body = data[9:9 + length]
        if kind == 1:
            return bz2.decompress(b"BZh1" + body)
        if kind == 2:
            return zlib.decompress(body, 31)
        raise ValueError(f"unknown compression {kind} for index {index} group {group}")

    def ref(self, index):
        """Maps group id -> list of file ids, from the index's reference table."""
        if index not in self.refs:
            r = Reader(self.container(255, index))
            protocol = r.u8()
            if protocol >= 6:
                r.s32()
            flags = r.u8()
            num = r.big_smart if protocol >= 7 else r.u16
            ids, last = [], 0
            for _ in range(num()):
                last += num()
                ids.append(last)
            n = len(ids)
            r.pos += n * 4 * bool(flags & 1) + n * 4 + n * 4 * bool(flags & 8)
            r.pos += n * 64 * bool(flags & 2) + n * 8 * bool(flags & 4) + n * 4
            counts = [num() for _ in range(n)]
            table = {}
            for group, count in zip(ids, counts):
                files, last = [], 0
                for _ in range(count):
                    last += num()
                    files.append(last)
                table[group] = files
            self.refs[index] = table
        return self.refs[index]

    def files(self, index, group):
        ids, data = self.ref(index)[group], self.container(index, group)
        if len(ids) == 1:
            return {ids[0]: data}
        chunks = data[-1]
        r = Reader(data, len(data) - 1 - chunks * len(ids) * 4)
        out, pos = {i: bytearray() for i in ids}, 0
        for _ in range(chunks):
            size = 0
            for i in ids:
                size += r.s32()
                out[i] += data[pos:pos + size]
                pos += size
        return {i: bytes(b) for i, b in out.items()}


def decode_npc(data):
    r = Reader(data)
    d = {"name": None, "models": [], "ops": {}, "recolor": [], "retexture": [], "multi": [],
         "anims": {}, "scale": [128, 128], "ambient": 0, "contrast": 0, "follower": False}
    a = d["anims"]
    while op := r.u8():
        if op == 1: d["models"] = [r.u16() for _ in range(r.u8())]
        elif op == 2: d["name"] = r.string()
        elif op == 12: d["size"] = r.u8()
        elif op == 13: a["Idle"] = r.id16()
        elif op == 14: a["Walk"] = r.id16()
        elif op == 15: a["Idle turn left"] = r.id16()
        elif op == 16: a["Idle turn right"] = r.id16()
        elif op == 17: a["Walk"], a["Walk back"], a["Walk left"], a["Walk right"] = (r.id16() for _ in range(4))
        elif op == 18: d["category"] = r.u16()
        elif 30 <= op < 35: d["ops"][op - 30] = r.string()
        elif op == 40: d["recolor"] = [(r.u16(), r.u16()) for _ in range(r.u8())]
        elif op == 41: d["retexture"] = [(r.u16(), r.u16()) for _ in range(r.u8())]
        elif op == 60: d["heads"] = [r.u16() for _ in range(r.u8())]
        elif op == 61: d["models"] = [r.s32() for _ in range(r.u8())]
        elif op == 62: d["heads"] = [r.s32() for _ in range(r.u8())]
        elif 74 <= op < 80: r.u16()
        elif op == 95: r.u16()
        elif op == 97: d["scale"][0] = r.u16()
        elif op == 98: d["scale"][1] = r.u16()
        elif op == 100: d["ambient"] = r.s8()
        elif op == 101: d["contrast"] = r.s8()
        elif op == 102:
            bits = r.u8()
            for bit in range(8):
                if bits >> bit & 1:
                    r.big_smart(), r.usmart()
        elif op == 103: r.u16()
        elif op in (106, 118):
            r.pos += 4
            default = r.id16() if op == 118 else -1
            d["multi"] = [r.id16() for _ in range(r.u8() + 1)] + [default]
        elif op == 114: a["Run"] = r.id16()
        elif op == 115: a["Run"], a["Run back"], a["Run left"], a["Run right"] = (r.id16() for _ in range(4))
        elif op == 116: a["Crawl"] = r.id16()
        elif op == 117: a["Crawl"], a["Crawl back"], a["Crawl left"], a["Crawl right"] = (r.id16() for _ in range(4))
        elif op == 122: d["follower"] = True
        elif op in (124, 126, 146): r.u16()
        elif op in (93, 99, 107, 109, 111, 123, 129, 130, 145, 147): pass
        elif op == 249:
            for _ in range(r.u8()):
                is_string = r.u8()
                r.u24()
                r.string() if is_string else r.s32()
        elif op == 251: r.u16(), r.string()
        elif op == 252:
            r.pos += 13
            r.string()
        elif op == 253:
            r.pos += 15
            r.string()
        else: raise ValueError(f"unknown npc opcode {op} at {r.pos}, so far {d}")
    if r.left():
        raise ValueError(f"{r.left()} bytes left over in npc {d['name']}")
    return d


def decode_seq(data):
    r = Reader(data)
    d = {"frames": [], "lengths": [], "maya": None, "range": None}
    while op := r.u8():
        if op == 1:
            n = r.u16()
            d["lengths"] = [r.u16() for _ in range(n)]
            low = [r.u16() for _ in range(n)]
            d["frames"] = [(r.u16(), lo) for lo in low]
        elif op == 3: r.skip(r.u8())
        elif op in (2, 6, 7): r.u16()
        elif op in (5, 8, 9, 10, 11, 16): r.u8()
        elif op == 12: r.skip(r.u8() * 4)
        elif op == 13: d["maya"] = r.s32()
        elif op == 14: r.skip(r.u16() * 8)
        elif op == 15: d["range"] = (r.u16(), r.u16())
        elif op == 17: r.skip(r.u8())
        elif op == 18: d["debug"] = r.string()
        elif op in (4, 19): pass
        else: raise ValueError(f"unknown sequence opcode {op} at {r.pos}, so far {d}")
    if r.left():
        raise ValueError(f"{r.left()} bytes left over in sequence")
    return d


class Model:
    """A model (or several merged ones), in the game's integer units with y pointing down."""

    def __init__(self):
        self.verts, self.labels, self.weights = [], [], []
        self.faces, self.colors, self.types, self.priorities = [], [], [], []
        self.alphas, self.face_labels, self.textures, self.uv_faces = [], [], [], []

    def add(self, other):
        base = len(self.verts)
        self.faces += [tuple(v + base for v in f) for f in other.faces]
        self.uv_faces += [tuple(v + base for v in f) for f in other.uv_faces]
        for name in ("verts", "labels", "weights", "colors", "types", "priorities", "alphas", "face_labels", "textures"):
            getattr(self, name).extend(getattr(other, name))


def decode_model(data):
    kind = data[-2:]
    if kind == b"\xff\xfd":
        f = Reader(data, len(data) - 26)
        nv, nf, nt = f.u16(), f.u16(), f.u8()
        has_types, priority, has_alpha, has_flabel, has_tex, has_vlabel, has_maya = (f.u8() for _ in range(7))
        xlen, ylen, zlen, idx_len, coord_len, group_len = (f.u16() for _ in range(6))
        tex_types = list(data[:nt])
        order = [("tex_types", nt), ("flags", nv), ("types", nf * (has_types == 1)), ("kinds", nf),
                 ("priority", nf * (priority == 255)), ("flabels", nf * (has_flabel == 1)), ("groups", group_len),
                 ("alpha", nf * (has_alpha == 1)), ("indices", idx_len), ("textures", nf * 2 * (has_tex == 1)),
                 ("coords", coord_len), ("colors", nf * 2), ("x", xlen), ("y", ylen), ("z", zlen),
                 ("triangles", 6 * tex_types.count(0))]
        packed_types = False
    elif kind == b"\xff\xfe":
        f = Reader(data, len(data) - 23)
        nv, nf, nt = f.u16(), f.u16(), f.u8()
        has_types, priority, has_alpha, has_flabel, has_vlabel, has_maya = (f.u8() for _ in range(6))
        xlen, ylen, zlen, idx_len, group_len = (f.u16() for _ in range(5))
        has_tex, tex_types = 0, [0] * nt
        order = [("flags", nv), ("kinds", nf), ("priority", nf * (priority == 255)), ("flabels", nf * (has_flabel == 1)),
                 ("types", nf * (has_types == 1)), ("groups", group_len), ("alpha", nf * (has_alpha == 1)),
                 ("indices", idx_len), ("colors", nf * 2), ("triangles", nt * 6), ("x", xlen), ("y", ylen), ("z", zlen)]
        packed_types = True
    else:
        raise ValueError(f"unsupported model format {kind.hex()}")
    at, pos = {}, 0
    for name, size in order:
        at[name] = Reader(data, pos)
        pos += size
    # Newer models have an optional per-face depth bias after these sections; the viewer sorts by priority instead.
    if pos > f.pos - (21 if packed_types else 24):
        raise ValueError(f"model sections end at {pos}, footer starts at {f.pos}")

    m = Model()
    x = y = z = 0
    for _ in range(nv):
        flag = at["flags"].u8()
        x += at["x"].smart() if flag & 1 else 0
        y += at["y"].smart() if flag & 2 else 0
        z += at["z"].smart() if flag & 4 else 0
        m.verts.append((x, y, z))
        m.labels.append(at["groups"].u8() if has_vlabel == 1 else -1)
    for _ in range(nv):
        m.weights.append([(at["groups"].u8(), at["groups"].u8()) for _ in range(at["groups"].u8())] if has_maya == 1 else [])

    a = b = c = last = 0
    coords = []
    for _ in range(nf):
        color = at["colors"].u16()
        kind = at["types"].u8() if has_types == 1 else 0
        texture = coord = -1
        if packed_types:
            if kind & 2:
                texture, color, coord = color, 127, kind >> 2
            kind &= 1
        elif has_tex == 1:
            texture = at["textures"].u16() - 1
            if texture >= 0:
                coord = at["coords"].u8() - 1 if coord_len else -1
        m.colors.append(color)
        m.types.append(kind)
        m.textures.append(texture)
        coords.append(coord)
        m.priorities.append(at["priority"].u8() if priority == 255 else priority)
        m.alphas.append(at["alpha"].u8() if has_alpha == 1 else 0)
        m.face_labels.append(at["flabels"].u8() if has_flabel == 1 else -1)
        step = at["kinds"].u8()
        r = at["indices"]
        if step == 1:
            a = last + r.smart()
            b = a + r.smart()
            c = b + r.smart()
        elif step == 2:
            b, c = c, last + r.smart()
        elif step == 3:
            a, c = c, last + r.smart()
        elif step == 4:
            a, b, c = b, a, last + r.smart()
        last = c
        m.faces.append((a, b, c))
    # shortcut: only planar texture mapping (type 0), others fall back to the face itself; add them if a model looks off
    triangles = [tuple(at["triangles"].u16() for _ in range(3)) if t == 0 else None for t in tex_types]
    m.uv_faces = [(triangles[i] if 0 <= i < nt else None) or face for i, face in zip(coords, m.faces)]
    return m


def decode_skeleton(data):
    """Classic label groups plus, for skeletal animations, the bones: (parent, bind matrix as 4 rows)."""
    r = Reader(data)
    n = r.u8()
    kinds = [r.u8() for _ in range(n)]
    sizes = [r.u8() for _ in range(n)]
    labels = [[r.u8() for _ in range(size)] for size in sizes]
    bones = []
    if r.left():
        count = r.u16()
        poses = r.u8() if count else 0
        for _ in range(count):
            parent = r.s16()
            matrices = []
            for _ in range(poses):
                matrices.append([[r.f32() for _ in range(4)] for _ in range(4)])
                r.skip(12)
            bones.append((parent, matrices[0]))
    if r.left():
        raise ValueError(f"{r.left()} bytes left over in skeleton")
    return kinds, labels, bones


def decode_frame(data, kinds):
    """Returns the frame's transforms as (group, x, y, z)."""
    flags = Reader(data, 2)
    n = flags.u8()
    values = Reader(data, 3 + n)
    out, last = [], -1
    for i in range(n):
        flag = flags.u8()
        if not flag:
            continue
        if kinds[i] != 0:
            for j in range(i - 1, last, -1):
                if kinds[j] == 0:
                    out.append((j, 0, 0, 0))
                    break
        default = 128 if kinds[i] == 3 else 0
        out.append((i, *(values.smart() if flag & bit else default for bit in (1, 2, 4))))
        last = i
    return out


def decode_keyframes(data):
    """Returns the skeleton id and the curves: (transform type, target) -> {channel: curve}."""
    r = Reader(data)
    r.u8()
    skeleton = r.u16()
    r.skip(5)
    curves = {}
    for _ in range(r.u16()):
        kind, target, channel = r.u8(), r.smart(), r.u8()
        count = r.u16()
        r.u8()
        before, after, weighted = r.u8(), r.u8(), r.u8() != 0
        keys = [(r.s16(), r.f32(), r.f32(), r.f32(), r.f32(), r.f32()) for _ in range(count)]
        curves.setdefault((kind, target), {})[channel] = (keys, before, after, weighted)
    if r.left():
        raise ValueError(f"{r.left()} bytes left over in keyframes")
    return skeleton, curves


def decode_sprite(data):
    """Returns (width, height, RGBA bytes) of the first sprite in a sprite group."""
    count = int.from_bytes(data[-2:])
    r = Reader(data, len(data) - 7 - count * 8)
    width, height, palette_size = r.u16(), r.u16(), r.u8() + 1
    boxes = [[r.u16() for _ in range(count)] for _ in range(4)]
    left, top, w, h = (box[0] for box in boxes)
    p = Reader(data, len(data) - 7 - count * 8 - (palette_size - 1) * 3)
    palette = [0] + [p.u24() for _ in range(palette_size - 1)]
    flags, pixels, out = data[0], data[1:1 + w * h], bytearray(width * height * 4)
    for i, value in enumerate(pixels):
        px, py = divmod(i, h) if flags & 1 else (i % w, i // w)
        if value:
            at = ((py + top) * width + px + left) * 4
            out[at:at + 4] = palette[value].to_bytes(3) + b"\xff"
    return width, height, bytes(out)
