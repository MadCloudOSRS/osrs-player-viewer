// Unpacks models and animations, joins and lights the parts of a character, and poses it the way the game does.

// --- Reading what tools/build.py packs ---

/** Reads `count` numbers written by pack_row in Python, or by pack if `row` is false. */
function unpack(bytes, at, count, row = true) {
  const out = new Int16Array(count);
  for (let i = 0; i < count; i++) {
    const packed = bytes[at + i] | bytes[at + count + i] << 8;
    out[i] = (packed >>> 1 ^ -(packed & 1)) + (row && i ? out[i - 1] : 0);
  }
  return out;
}

/** Undoes pack_model. */
export function readModel(buffer) {
  const bytes = new Uint8Array(buffer), [nv, nf, textured] = [0, 2, 4].map(i => bytes[i] | bytes[i + 1] << 8);
  let at = 6;
  const wide = n => unpack(bytes, (at += n * 2) - n * 2, n), narrow = n => bytes.subarray(at, at += n);
  const verts = wide(nv * 3), corners = wide(nf * 3), colors = wide(nf);
  const textures = textured ? wide(nf) : new Int16Array(nf).fill(-1), uvCorners = textured ? wide(nf * 3) : corners;
  return { nv, nf, verts, corners, colors, textures, uvCorners, labels: narrow(nv), types: narrow(nf),
    priorities: narrow(nf), alphas: narrow(nf), faceLabels: narrow(nf) };
}

/** Undoes pack_animation. Each frame is a list of [group, x, y, z] steps on the skeleton. */
export function readAnimation(buffer) {
  const bytes = new Uint8Array(buffer), u16 = i => bytes[i * 2] | bytes[i * 2 + 1] << 8;
  const count = u16(0), unique = u16(1), list = (from, n) => Array.from({ length: n }, (_, i) => u16(from + i));
  const ticks = list(2, count), order = list(2 + count, count), sizes = list(2 + count * 2, unique);
  const start = (2 + count * 2 + unique) * 2, total = sizes.reduce((a, b) => a + b, 0);
  const [x, y, z] = [0, 1, 2].map(axis => unpack(bytes, start + total + axis * total * 2, total, false));
  let next = 0;
  const frames = sizes.map(size => Array.from({ length: size }, () => {
    const i = next++;
    return [bytes[start + i], x[i], y[i], z[i]];
  }));
  return { ticks, frames: order.map(i => frames[i]), total: ticks.reduce((a, b) => a + b, 0) };
}

// --- Joining the parts ---

const HIDDEN = 255; // the game never draws a face with this alpha, also when an animation fades it

/** Replaces colours or textures one pair after the other, so a later pair can act on an earlier one, as in the game. */
function replace(values, pairs) {
  for (let p = 0; p < pairs.length; p += 2) {
    const [from, to] = [pairs[p] << 16 >> 16, pairs[p + 1] << 16 >> 16];
    for (let i = 0; i < values.length; i++) if (values[i] === from) values[i] = to;
  }
  return values;
}

/** Collects vertices. Those at the same place are one, which keeps the bone label of the first. */
function createVertices() {
  const verts = [], labels = [], numbers = new Map();
  /** Returns the number of a vertex of a model. */
  const add = (model, v, offset, held) => {
    const x = model.verts[v], y = model.verts[v + model.nv] + offset, z = model.verts[v + model.nv * 2];
    const key = `${x},${y},${z},${held}`;
    if (!numbers.has(key)) {
      numbers.set(key, labels.length);
      labels.push(model.labels[v]);
      verts.push(x, y, z);
    }
    return numbers.get(key);
  };
  return { verts, labels, add };
}

function groupByLabel(labels) {
  const groups = new Map();
  labels.forEach((label, i) => groups.has(label) ? groups.get(label).push(i) : groups.set(label, [i]));
  return groups;
}

/**
 * Merges the parts into one model. The game also lets a held item share vertices with the body, so that a flag can pull
 * a strand of hair along; not here.
 */
function merge(parts, playerColors) {
  const { verts, labels, add } = createVertices(), corners = [], uvCorners = [];
  const colors = [], textures = [], types = [], priorities = [], alphas = [], faceLabels = [];
  for (const { models, offset, recolor, retexture, held = false } of parts) for (const m of models) {
    corners.push(...Array.from(m.corners, v => add(m, v, offset, held)));
    uvCorners.push(...Array.from(m.uvCorners, v => add(m, v, offset, held)));
    colors.push(...replace(m.colors.slice(), recolor));
    textures.push(...replace(m.textures.slice(), retexture));
    types.push(...m.types);
    priorities.push(...m.priorities);
    alphas.push(...m.alphas.map((alpha, f) => m.types[f] > 1 ? HIDDEN : alpha)); // such faces only place a texture
    faceLabels.push(...m.faceLabels);
  }
  return { verts: Float32Array.from(verts), corners: Uint16Array.from(corners), uvCorners, textures, types, priorities,
    colors: replace(colors, playerColors), alphas: Uint8Array.from(alphas), byLabel: groupByLabel(labels),
    facesByLabel: groupByLabel(faceLabels) };
}

/** Merges and colours the parts, ready to pose and draw. An effect can ask for more ambient light or contrast. */
export function buildMesh(parts, playerColors, ambient = 0, contrast = 0) {
  const model = merge(parts, playerColors);
  return { ...model, shades: light(model, ambient, contrast), uv: textureCoords(model) };
}

// --- Colours: the game lights a model once, in its rest pose. The same as lit_colors in tools/bake.py ---

const SUN = [-30, -50, -30], AMBIENT = 64, CONTRAST = 850;
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const minus = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const point = (verts, v) => [verts[v * 3], verts[v * 3 + 1], verts[v * 3 + 2]];

/** The red, green and blue of a colour of the game, at its default brightness. */
export function rgb(hsl, brightness = 0.6) {
  const hue = (hsl >> 10 & 63) / 64 + 1 / 128, sat = (hsl >> 7 & 7) / 8 + 1 / 16, light = (hsl & 127) / 128;
  const high = light <= 0.5 ? light * (1 + sat) : light + sat - light * sat, low = 2 * light - high;
  const channel = h => {
    h = (h + 1) % 1;
    return h < 1 / 6 ? low + (high - low) * h * 6 : h < 1 / 2 ? high : h < 2 / 3 ? low + (high - low) * (2 / 3 - h) * 6
      : low;
  };
  return [hue + 1 / 3, hue, hue - 1 / 3].map(h => Math.round(255 * channel(h) ** brightness));
}

/** Returns the normal of each face, and for each vertex the sum of its smooth faces' normals and their number. */
function addNormals({ verts, corners, types }) {
  const sums = new Float64Array(verts.length), counts = new Uint16Array(verts.length / 3);
  const faceNormals = types.map((type, f) => {
    const [a, b, c] = [0, 1, 2].map(k => point(verts, corners[f * 3 + k]));
    const n = cross(minus(b, a), minus(c, a)), size = Math.hypot(...n) || 1, normal = n.map(v => v * 256 / size);
    if (type === 0) for (let k = 0; k < 3; k++) {
      const v = corners[f * 3 + k];
      for (let axis = 0; axis < 3; axis++) sums[v * 3 + axis] += normal[axis];
      counts[v]++;
    }
    return normal;
  });
  return { sums, counts, faceNormals };
}

/** RGB for each corner of each face; textured faces get a grey that is multiplied with the texture. */
function light(model, ambient, contrast) {
  const { corners, types, colors, textures } = model, out = new Uint8Array(corners.length * 3);
  const strength = Math.floor(Math.hypot(...SUN)) * (CONTRAST + contrast) >> 8;
  const { sums, counts, faceNormals } = addNormals(model);
  const clamp = value => Math.max(2, Math.min(126, value));
  for (let i = 0; i < corners.length; i++) {
    const f = Math.floor(i / 3), v = corners[i];
    const shade = AMBIENT + ambient + (types[f] === 0 ? dot(SUN, point(sums, v)) / (strength * counts[v])
      : dot(SUN, faceNormals[f]) / (strength * 1.5));
    out.set(textures[f] >= 0 ? Array(3).fill(Math.round(clamp(shade)) * 2)
      : rgb(colors[f] & 0xff80 | Math.floor(clamp((colors[f] & 127) * shade / 128))), i * 3);
  }
  return out;
}

function textureCoords({ verts, corners, uvCorners, textures }) {
  const out = new Float32Array(corners.length * 2);
  for (let f = 0; f < textures.length; f++) {
    if (textures[f] < 0) continue;
    const [origin, m, n] = [0, 1, 2].map(k => point(verts, uvCorners[f * 3 + k]));
    const uAxis = minus(m, origin), vAxis = minus(n, origin), normal = cross(uAxis, vAxis);
    const uDir = cross(vAxis, normal), vDir = cross(uAxis, normal);
    for (let k = f * 3; k < f * 3 + 3; k++) {
      const p = minus(point(verts, corners[k]), origin);
      out[k * 2] = dot(uDir, p) / (dot(uDir, uAxis) || 1);
      out[k * 2 + 1] = dot(vDir, p) / (dot(vDir, vAxis) || 1);
    }
  }
  return out;
}

// --- Posing: label groups that are moved, turned and scaled around a pivot. The same as tools/animation.py ---

/** The middle of the vertices, moved by the step. */
function pivotOf(verts, moved, step) {
  const sum = [0, 0, 0];
  for (const v of moved) for (let axis = 0; axis < 3; axis++) sum[axis] += verts[v * 3 + axis];
  return step.map((d, axis) => d + (moved.length && Math.trunc(sum[axis] / moved.length)));
}

function shift(verts, moved, step) {
  for (const v of moved) for (let axis = 0; axis < 3; axis++) verts[v * 3 + axis] += step[axis];
}

function turn(verts, moved, step, pivot) {
  const [sx, cx, sy, cy, sz, cz] = step.map(d => (d & 255) * Math.PI / 128).flatMap(a => [Math.sin(a), Math.cos(a)]);
  for (const v of moved) {
    let [x, y, z] = minus(point(verts, v), pivot);
    [x, y] = [y * sz + x * cz, y * cz - x * sz];
    [y, z] = [y * cx - z * sx, y * sx + z * cx];
    [x, z] = [z * sy + x * cy, z * cy - x * sy];
    verts.set([x + pivot[0], y + pivot[1], z + pivot[2]], v * 3);
  }
}

function scale(verts, moved, step, pivot) {
  for (const v of moved) for (let axis = 0; axis < 3; axis++) {
    verts[v * 3 + axis] = pivot[axis] + (verts[v * 3 + axis] - pivot[axis]) * step[axis] / 128;
  }
}

function fade(alphas, faces, amount) {
  for (const f of faces) alphas[f] = Math.max(0, Math.min(255, alphas[f] + amount));
}

/** The vertices and alphas of a mesh in one frame of an animation. */
export function pose(mesh, [kinds, labels], frame) {
  const verts = Float32Array.from(mesh.verts), alphas = Uint8Array.from(mesh.alphas);
  const find = (group, byLabel) => labels[group].flatMap(label => byLabel.get(label) ?? []);
  let pivot = [0, 0, 0];
  for (const [group, ...step] of frame) {
    const kind = kinds[group];
    if (kind === 5) {
      fade(alphas, find(group, mesh.facesByLabel).filter(f => mesh.alphas[f] !== HIDDEN), step[0] * 8);
    } else {
      const moved = find(group, mesh.byLabel);
      if (kind === 0) pivot = pivotOf(verts, moved, step);
      else if (kind === 1) shift(verts, moved, step);
      else if (kind === 2) turn(verts, moved, step, pivot);
      else if (kind === 3) scale(verts, moved, step, pivot);
    }
  }
  return { verts, alphas };
}

/** The number of the frame that shows at this tick. */
export function frameAt({ ticks }, tick) {
  let i = 0;
  while (tick >= ticks[i] && i < ticks.length - 1) tick -= ticks[i++];
  return i;
}

/** The pose of an effect at a tick, or null when it is over: it often ends before the character's animation does. */
export function poseEffect({ mesh, skeleton, motion }, tick) {
  return tick < motion.total ? pose(mesh, skeleton, motion.frames[frameAt(motion, tick)]) : null;
}
