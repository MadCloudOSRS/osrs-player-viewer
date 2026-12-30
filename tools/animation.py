"""Poses a model for each frame of an animation, the way the game does."""
import math


# --- Classic animation: label groups that are moved, turned and scaled around a pivot ---

def apply_frame(model, by_label, faces_by_label, skeleton, frame):
    kinds, labels, _ = skeleton
    verts, alphas = [list(v) for v in model.verts], list(model.alphas)
    pivot = (0, 0, 0)
    for group, x, y, z in frame:
        kind = kinds[group]
        if kind == 5:
            for label in labels[group]:
                for f in faces_by_label.get(label, ()):
                    alphas[f] = max(0, min(255, alphas[f] + x * 8))
            continue
        moved = [verts[i] for label in labels[group] for i in by_label.get(label, ())]
        if kind == 0:
            n = len(moved)
            pivot = tuple(d + (int(sum(v[axis] for v in moved) / n) if n else 0) for axis, d in enumerate((x, y, z)))
        elif kind == 1:
            for v in moved:
                v[0] += x
                v[1] += y
                v[2] += z
        elif kind == 2:
            turns = ((d & 255) * math.tau / 256 for d in (x, y, z))
            (sx, cx), (sy, cy), (sz, cz) = ((math.sin(a), math.cos(a)) for a in turns)
            for v in moved:
                vx, vy, vz = (v[axis] - pivot[axis] for axis in range(3))
                vx, vy = vy * sz + vx * cz, vy * cz - vx * sz
                vy, vz = vy * cx - vz * sx, vy * sx + vz * cx
                vx, vz = vz * sy + vx * cy, vz * cy - vx * sy
                v[:] = vx + pivot[0], vy + pivot[1], vz + pivot[2]
        elif kind == 3:
            for v in moved:
                v[:] = (pivot[axis] + (v[axis] - pivot[axis]) * scale / 128 for axis, scale in enumerate((x, y, z)))
    return verts, alphas


# --- Skeletal animation: bones driven by Maya-style curves ---

def curve_value(curve, tick):
    keys, _, _, weighted = curve
    if tick <= keys[0][0]:
        return keys[0][1]
    if tick >= keys[-1][0]:
        return keys[-1][1]
    i = next(i for i in range(len(keys) - 1) if keys[i + 1][0] > tick)
    x0, y0, _, _, out_x, out_y = keys[i]
    x3, y3, in_x, in_y, _, _ = keys[i + 1]
    if tick == x0 or (out_x == 0 and out_y == 0):
        return y0
    if out_x > 1e38:
        return y3
    if weighted:
        x1, x2 = x0 + out_x / 3, x3 - in_x / 3
        low, high = 0.0, 1.0
        for _ in range(24):
            t = (low + high) / 2
            u = 1 - t
            if u * u * u * x0 + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t * t * t * x3 < tick:
                low = t
            else:
                high = t
        return u * u * u * y0 + 3 * u * u * t * (y0 + out_y / 3) + 3 * u * t * t * (y3 - in_y / 3) + t * t * t * y3
    span, t = x3 - x0, (tick - x0) / (x3 - x0)
    m0 = out_y / out_x * span if out_x else 0
    m1 = in_y / in_x * span if in_x else 0
    return ((2 * t**3 - 3 * t**2 + 1) * y0 + (t**3 - 2 * t**2 + t) * m0 + (3 * t**2 - 2 * t**3) * y3 + (t**3 - t**2) * m1)


def multiply(a, b):
    """Row-vector product of 4x4 matrices whose last column is 0, 0, 0, 1: applies a first, then b."""
    (a00, a01, a02, _), (a10, a11, a12, _), (a20, a21, a22, _), (a30, a31, a32, _) = a
    (b00, b01, b02, _), (b10, b11, b12, _), (b20, b21, b22, _), (b30, b31, b32, _) = b
    return [[a00 * b00 + a01 * b10 + a02 * b20, a00 * b01 + a01 * b11 + a02 * b21,
             a00 * b02 + a01 * b12 + a02 * b22, 0],
            [a10 * b00 + a11 * b10 + a12 * b20, a10 * b01 + a11 * b11 + a12 * b21,
             a10 * b02 + a11 * b12 + a12 * b22, 0],
            [a20 * b00 + a21 * b10 + a22 * b20, a20 * b01 + a21 * b11 + a22 * b21,
             a20 * b02 + a21 * b12 + a22 * b22, 0],
            [a30 * b00 + a31 * b10 + a32 * b20 + b30, a30 * b01 + a31 * b11 + a32 * b21 + b31,
             a30 * b02 + a31 * b12 + a32 * b22 + b32, 1]]


def invert(m):
    a = [row[:] + [float(i == j) for j in range(4)] for i, row in enumerate(m)]
    for c in range(4):
        p = max(range(c, 4), key=lambda r: abs(a[r][c]))
        a[c], a[p] = a[p], a[c]
        a[c] = [v / a[c][c] for v in a[c]]
        for r in range(4):
            if r != c:
                a[r] = [v - a[r][c] * w for v, w in zip(a[r], a[c])]
    return [row[4:] for row in a]


def compose(values):
    rx, ry, rz, tx, ty, tz, *scale = values
    (sx, cx), (sy, cy), (sz, cz) = ((math.sin(a), math.cos(a)) for a in (rx, ry, rz))
    turn_z = [[cz, sz, 0, 0], [-sz, cz, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]
    turn_x = [[1, 0, 0, 0], [0, cx, sx, 0], [0, -sx, cx, 0], [0, 0, 0, 1]]
    turn_y = [[cy, 0, -sy, 0], [0, 1, 0, 0], [sy, 0, cy, 0], [0, 0, 0, 1]]
    m = multiply(multiply(turn_z, turn_x), turn_y)
    return [[v * s for v in m[i]] for i, s in enumerate(scale)] + [[tx, ty, tz, 1]]


def world_matrices(bones, local):
    world = {}

    def resolve(i):
        if i not in world:
            parent = bones[i][0]
            world[i] = multiply(local[i], resolve(parent)) if parent >= 0 else local[i]
        return world[i]

    return [resolve(i) for i in range(len(bones))]


def skin_vertices(model, skin):
    out = []
    for (x, y, z), weights in zip(model.verts, model.weights):
        if not weights:
            out.append((x, y, z))
            continue
        y, z = -y, -z
        ox = oy = oz = 0
        for bone, weight in weights:
            (a, b, c, _), (d, e, f, _), (g, h, i, _), (j, k, m, _) = skin[bone]
            ox += weight * (x * a + y * d + z * g + j)
            oy += weight * (x * b + y * e + z * h + k)
            oz += weight * (x * c + y * f + z * i + m)
        out.append((ox / 255, -oy / 255, -oz / 255))
    return out


def bake_skeletal(model, faces_by_label, skeleton, curves, start, end):
    """Returns [ticks per pose] and the poses. Most animations hold each pose for a few ticks, so those are baked once."""
    _, labels, bones = skeleton
    inverse_bind = [invert(m) for m in world_matrices(bones, [bind for _, bind in bones])]
    ticks, poses, held = [], [], None
    for tick in range(start, end):
        values = {(target, c): round(curve_value(curve, tick), 5) for target, channels in curves.items()
                  for c, curve in channels.items()}
        if values == held:
            ticks[-1] += 1
            continue
        held = values
        ticks.append(1)
        local = [compose([values[(1, i), c] for c in range(1, 10)]) if (1, i) in curves else bind
                 for i, (_, bind) in enumerate(bones)]
        skin = [multiply(a, b) for a, b in zip(inverse_bind, world_matrices(bones, local))]
        alphas = list(model.alphas)
        for kind, group in curves:
            if kind == 4:
                for label in labels[group]:
                    for f in faces_by_label.get(label, ()):
                        alphas[f] = max(0, min(255, int(alphas[f] + values[(kind, group), 16] * 255)))
        poses.append((skin_vertices(model, skin), alphas))
    return ticks, poses
