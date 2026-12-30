// Downloads and unpacks the files in data/, which tools/build.py makes.

const places = new Map(); // key of a blob -> the pack that holds it, and where in that pack
const packs = new Map(), blobs = new Map(); // what was asked for so far, as promises

/** Returns the promise that `make` gave for this key before, or calls it. After a failure the next call tries again. */
export function once(map, key, make) {
  if (!map.has(key)) {
    const result = make();
    map.set(key, result);
    result.catch(() => map.delete(key));
  }
  return map.get(key);
}

async function download(name, options) {
  const response = await fetch(`data/${name}`, options);
  if (!response.ok) throw new Error(`data/${name}: ${response.status}`);
  return response;
}

/** Returns the lists in index.json. Packs never change, but the index does, so the browser asks for it each time. */
export async function loadIndex() {
  const { packs: contents, ...index } = await (await download("index.json", { cache: "no-cache" })).json();
  for (const [name, entries] of Object.entries(contents)) {
    let start = 0;
    for (const [key, size] of entries) {
      places.set(key, { name, start, end: start + size });
      start += size;
    }
  }
  return index;
}

/** Returns the unpacked bytes of a blob as an ArrayBuffer. */
export const blob = key => once(blobs, key, async () => {
  const { name, start, end } = places.get(key);
  const pack = await once(packs, name, async () => (await download(name)).arrayBuffer());
  const stream = new Blob([pack.slice(start, end)]).stream().pipeThrough(new DecompressionStream("deflate"));
  return new Response(stream).arrayBuffer();
});

/** For each vertex, the connected vertices before it, as lower_neighbours in tools/bake.py. */
export function lowerNeighbours(faces, count) {
  const links = Array.from({ length: count }, () => new Set());
  for (let i = 0; i < faces.length; i += 3) for (let k = 0; k < 3; k++) {
    const v = faces[i + k], w = faces[i + (k + 1) % 3];
    if (v !== w) links[Math.max(v, w)].add(Math.min(v, w));
  }
  return links.map((link, v) => link.size ? [...link] : v ? [v - 1] : []);
}

/** Undoes pack16 in tools/bake.py. */
export function unpack16(buffer, links) {
  const bytes = new Uint8Array(buffer), n = bytes.length / 2, out = new Int16Array(n);
  for (let start = 0; start < n; start += links.length) for (let k = 0; k < links.length; k++) {
    const i = start + k, packed = bytes[i] | bytes[i + n] << 8, link = links[k];
    let sum = 0;
    for (const w of link) sum += out[start + w];
    const mean = link.length ? Math.floor((2 * sum + link.length) / (2 * link.length)) : 0;
    out[i] = (packed >>> 1 ^ -(packed & 1)) + mean;
  }
  return out;
}
