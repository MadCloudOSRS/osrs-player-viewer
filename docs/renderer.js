// Draws posed meshes with WebGL. Faces arrive already projected and sorted, so the shaders only colour them.
import { blob } from "./data.js";

export const TICK = 20; // ms per animation tick in the game
const CENTER = [0, -95, 0], RADIUS = 125; // what the camera shows; fixed, so changing gear does not zoom
const STRIDE = 11; // numbers per corner: position 4, colour 4, texture 3
const VERTEX = `
  attribute vec4 pos; attribute vec4 color; attribute vec3 uv;
  varying vec4 vColor; varying vec3 vUv;
  void main() { gl_Position = pos; vColor = color; vUv = uv; }`;
/** Every texture has its own unit, and a corner says which one it uses: 0 is none, 1 the first. */
const fragmentShader = count => `
  precision mediump float;
  varying vec4 vColor; varying vec3 vUv;
  uniform sampler2D tex[${count}]; uniform vec2 scroll[${count}];
  uniform float cutoff;
  void main() {
    vec4 c = vColor;
    ${Array.from({ length: count }, (_, i) =>
      `if (abs(vUv.z - ${i + 1}.0) < 0.5) c *= texture2D(tex[${i}], vUv.xy + scroll[${i}]);`).join("\n    ")}
    if (c.a < cutoff) discard;
    gl_FragColor = vec4(c.rgb * c.a, c.a);
  }`;

function shader(gl, type, source) {
  const s = gl.createShader(type);
  gl.shaderSource(s, source);
  gl.compileShader(s);
  if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
  return s;
}

/** Sets up the canvas for `draw` and returns where the shader takes what changes. */
function prepare(gl, textureCount) {
  const program = gl.createProgram();
  gl.attachShader(program, shader(gl, gl.VERTEX_SHADER, VERTEX));
  gl.attachShader(program, shader(gl, gl.FRAGMENT_SHADER, fragmentShader(textureCount)));
  gl.linkProgram(program);
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  [["pos", 4, 0], ["color", 4, 4], ["uv", 3, 8]].forEach(([name, size, offset]) => {
    const at = gl.getAttribLocation(program, name);
    gl.enableVertexAttribArray(at);
    gl.vertexAttribPointer(at, size, gl.FLOAT, false, STRIDE * 4, offset * 4);
  });
  gl.enable(gl.DEPTH_TEST);
  gl.depthFunc(gl.LEQUAL);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
  gl.uniform1iv(gl.getUniformLocation(program, "tex"), Array.from({ length: textureCount }, (_, unit) => unit));
  return { scroll: gl.getUniformLocation(program, "scroll"), cutoff: gl.getUniformLocation(program, "cutoff") };
}

/** Puts a texture in its unit and returns how far it scrolls each tick. */
async function loadTexture(gl, { w, h, px, dir, speed }, unit) {
  const pixels = new Uint8Array(await blob(px)), step = speed / 128;
  gl.activeTexture(gl.TEXTURE0 + unit);
  gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
  gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
  gl.generateMipmap(gl.TEXTURE_2D);
  return [[0, 0], [0, -step], [-step, 0], [0, step], [step, 0]][dir] ?? [0, 0];
}

/** The game's own draw order: back to front, but grouped by face priority; 10 and 11 slot in by depth. */
function drawOrder(visible, depth, priorities) {
  visible.sort((a, b) => depth[b] - depth[a]);
  const groups = Array.from({ length: 12 }, () => []);
  for (const f of visible) groups[priorities[f]].push(f);
  const mean = (a, b) => {
    const both = [...groups[a], ...groups[b]];
    return both.length ? both.reduce((sum, f) => sum + depth[f], 0) / both.length : 0;
  };
  const limits = { 0: mean(1, 2), 3: mean(3, 4), 5: mean(6, 8) };
  const floating = [...groups[10], ...groups[11]], order = [];
  let next = 0;
  for (let p = 0; p < 10; p++) {
    if (p in limits) while (next < floating.length && depth[floating[next]] > limits[p]) order.push(floating[next++]);
    order.push(...groups[p]);
  }
  return order.concat(floating.slice(next));
}

/** Returns each vertex as x, y and depth, before the division by that depth. */
function project(verts, view, aspect) {
  const [sy, cy, sp, cp] = [Math.sin(view.yaw), Math.cos(view.yaw), Math.sin(view.pitch), Math.cos(view.pitch)];
  const distance = RADIUS * 4, lens = 3.6 * view.zoom;
  const fitX = lens / Math.max(aspect, 1), fitY = lens * Math.min(aspect, 1);
  const clip = new Float32Array(verts.length);
  for (let i = 0; i < verts.length; i += 3) {
    const x = verts[i] - CENTER[0], y = verts[i + 1] - CENTER[1], z = verts[i + 2] - CENTER[2];
    const rx = x * cy + z * sy, rz = z * cy - x * sy, depth = y * sp + rz * cp + distance;
    clip[i] = rx * fitX + view.x * depth;
    clip[i + 1] = -(y * cp - rz * sp) * fitY + view.y * depth;
    clip[i + 2] = depth;
  }
  return clip;
}

/** Returns the faces that are turned to the camera, in the order to draw them. */
function visibleFaces({ corners, priorities }, alphas, clip) {
  const visible = [], depth = new Float32Array(alphas.length);
  for (let f = 0; f < alphas.length; f++) {
    if (alphas[f] >= 254) continue;
    const [a, b, c] = [corners[f * 3] * 3, corners[f * 3 + 1] * 3, corners[f * 3 + 2] * 3];
    const [ax, ay, bx, by, cx, cy] = [a, b, c].flatMap(i => [clip[i] / clip[i + 2], clip[i + 1] / clip[i + 2]]);
    if ((bx - ax) * (cy - ay) - (by - ay) * (cx - ax) <= 0) continue; // faces away from the camera
    depth[f] = Math.floor((clip[a + 2] + clip[b + 2] + clip[c + 2]) / 3); // whole units: ties keep the model's order
    visible.push(f);
  }
  return drawOrder(visible, depth, priorities);
}

/** Fetches the textures and returns the function that draws. */
export async function createRenderer(canvas, textures) {
  const gl = canvas.getContext("webgl", { alpha: true, premultipliedAlpha: true, preserveDrawingBuffer: true });
  if (!gl) throw new Error("no WebGL");
  const ids = Object.keys(textures).map(Number), numbers = new Map(ids.map((id, unit) => [id, unit + 1]));
  const at = prepare(gl, ids.length);
  const scrolls = (await Promise.all(ids.map((id, unit) => loadTexture(gl, textures[id], unit)))).flat();

  /** The visible faces as numbers for the shaders. */
  function toBuffer(mesh, { verts, alphas }, view) {
    const { corners, shades, uv, textures: faceTextures } = mesh;
    const clip = project(verts, view, canvas.width / canvas.height), order = visibleFaces(mesh, alphas, clip);
    const out = new Float32Array(order.length * 3 * STRIDE);
    let next = 0;
    for (const f of order) for (let corner = f * 3; corner < f * 3 + 3; corner++) {
      const v = corners[corner] * 3;
      out.set([clip[v], clip[v + 1], clip[v + 2] - 2, clip[v + 2],
        shades[corner * 3] / 255, shades[corner * 3 + 1] / 255, shades[corner * 3 + 2] / 255, 1 - alphas[f] / 255,
        uv[corner * 2], uv[corner * 2 + 1], numbers.get(faceTextures[f]) ?? 0], next);
      next += STRIDE;
    }
    return out;
  }

  /**
   * Draws [mesh, pose] pairs. Within a mesh the game's draw order decides, between meshes the depth: an effect is a
   * model of its own, and would change the order of the character's faces.
   */
  return function draw(models, view, time) {
    gl.uniform2fv(at.scroll, scrolls.map(s => s * time / TICK % 1));
    gl.viewport(0, 0, canvas.width, canvas.height);
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    for (const [mesh, posed] of models) {
      const faces = toBuffer(mesh, posed, view), count = faces.length / STRIDE;
      gl.bufferData(gl.ARRAY_BUFFER, faces, gl.STREAM_DRAW);
      gl.depthMask(false);
      gl.drawArrays(gl.TRIANGLES, 0, count);
      gl.depthMask(true); // once more for only the depth, without see-through parts
      gl.colorMask(false, false, false, false);
      gl.uniform1f(at.cutoff, 0.5);
      gl.drawArrays(gl.TRIANGLES, 0, count);
      gl.uniform1f(at.cutoff, 0);
      gl.colorMask(true, true, true, true);
    }
  };
}
