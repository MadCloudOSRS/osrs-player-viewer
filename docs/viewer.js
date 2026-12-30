// The page itself: it loads the character, plays the animations and keeps the address up to date.
import { createCamera } from "./camera.js";
import { buildMesh, frameAt, pose, poseEffect, readAnimation, readModel } from "./character.js";
import { blob, loadIndex, once } from "./data.js";
import { showSlots, showWorn, startEquipment } from "./equipment.js";
import { showLooks } from "./looks.js";
import { WEAPON, createOutfit, dress, fromFields, playerColors, toFields } from "./outfit.js";
import { $, button, keepFocus } from "./page.js";
import { TICK, createRenderer } from "./renderer.js";

const canvas = $("gl"), camera = createCamera(canvas, { yaw: 0.6, pitch: 0.15, zoom: 1, x: 0, y: 0 });
let index, outfit, draw; // filled by start()
let anim, role; // the chosen animation, and the name of the move it belongs to, if any
let shown = null, change = 0; // what is on screen, and the number of the last change
let clock = 0, paused = false, spinning = false;

// --- Loading ---

const models = new Map(), motions = new Map(); // what was unpacked so far, as promises
const loadModel = key => once(models, key, async () => readModel(await blob(key)));
const loadMotion = key => once(motions, key, async () => readAnimation(await blob(key)));
const loadParts = parts => Promise.all(parts.map(async part =>
  ({ ...part, models: await Promise.all(part.models.map(loadModel)) })));

/** The effect that the game shows with an animation, if any; some have a version of their own for body type B. */
async function loadEffect(id, body) {
  const choices = index.effects[id];
  if (!choices) return null;
  const { model, recolor, retexture, ambient, contrast, skeleton, motion } = choices[body] ?? choices[0];
  const parts = await loadParts([{ models: [model], offset: 0, recolor, retexture }]);
  return { mesh: buildMesh(parts, [], ambient, contrast), skeleton, motion: await loadMotion(motion) };
}

async function loadCharacter() {
  const [parts, motion, effect] = await Promise.all([
    loadParts(dress(index, outfit, anim.held)), loadMotion(anim.motion), loadEffect(anim.id, outfit.body)]);
  return { mesh: buildMesh(parts, playerColors(index, outfit.colours)), motion, effect, posed: null, frame: -1 };
}

/**
 * Loads the character again after any change, and returns whether it is on screen now. The clock keeps running, so a
 * paused pose stays.
 */
async function refresh() {
  const mine = ++change;
  const slow = setTimeout(() => {
    if (mine === change) $("info").textContent = "Loading…";
  }, 200);
  let loaded;
  try {
    loaded = await loadCharacter();
  } catch (error) {
    console.error(error);
    if (mine === change) $("info").textContent = "Could not load this";
    return false;
  } finally {
    clearTimeout(slow);
  }
  if (mine !== change) return false; // something else was picked while this loaded
  if (shown && shown.motion !== loaded.motion) clock = 0;
  shown = loaded;
  $("info").textContent = "";
  showControls();
  writeAddress();
  return true;
}

// --- Moves ---

const moves = () => outfit.worn[WEAPON]?.moves ?? index.bare;

/** Some animations have a version of their own for body type B. */
const animFor = id => index.animsById.get(outfit.body && index.bodyB[id] || id);
const moveNow = () => moves().find(([, id]) => animFor(id) === anim);

function play(id, label) {
  anim = animFor(id);
  role = label;
  refresh();
}

/** Changes the gear. While playing, a new weapon brings its own version of the current move; a paused pose stays. */
function wear(worn) {
  outfit.worn = worn;
  if (!paused && role) {
    const [label, id] = moves().find(([name]) => name === role) ?? moves()[0];
    [anim, role] = [animFor(id), label];
  }
  showWorn();
  refresh();
}

function setBody(body) {
  const move = moveNow();
  outfit.body = body;
  if (move) anim = animFor(move[1]);
  showLooks(index, outfit, setBody, refresh);
  refresh();
}

function showControls() {
  keepFocus($("moves"), () => $("moves").replaceChildren(...moves().map(([label, id]) =>
    button(label, () => play(id, label), animFor(id) === anim))));
  $("name").textContent = outfit.worn[WEAPON]?.name ?? "Unarmed";
  if (Number($("emotes").value) !== anim.id) { // two emotes share an animation: keep the one that was picked
    $("emotes").value = [...$("emotes").options].some(o => Number(o.value) === anim.id) ? anim.id : "";
  }
}

// --- The address keeps what is on screen, so a reload or a copied link brings it back ---

function writeAddress() {
  const fields = { ...toFields(index, outfit), anim: anim.id, ...paused && { frame: frameNow() + 1 } };
  history.replaceState(null, "", "#" + Object.entries(fields).map(([key, value]) => `${key}=${value}`).join("&"));
}

async function openAddress() {
  const fields = new URLSearchParams(location.hash.slice(1));
  Object.assign(outfit, fromFields(index, fields, outfit));
  anim = index.animsById.get(Number(fields.get("anim"))) ?? animFor(moves()[0][1]);
  role = moveNow()?.[0];
  setPaused(fields.has("frame"));
  showSlots();
  showLooks(index, outfit, setBody, refresh);
  const frame = Math.max(1, Math.floor(Number(fields.get("frame")) || 1));
  if (await refresh() && paused) showFrame(frame - 1);
}

// --- Player ---

const tickNow = () => clock / TICK % shown.motion.total;
const frameNow = () => frameAt(shown.motion, tickNow());

function setPaused(value) {
  paused = value;
  $("pause").textContent = paused ? "Play" : "Pause";
}

function showFrame(wanted) {
  const { ticks } = shown.motion, to = (wanted + ticks.length) % ticks.length;
  clock = (ticks.slice(0, to).reduce((a, b) => a + b, 0) + 0.01) * TICK; // just after its start, clear of rounding
  setPaused(true);
  writeAddress();
}

/** Draws the character. The pose is worked out only when the frame changes. */
function render() {
  const { mesh, motion, effect } = shown, frame = frameNow();
  if (shown.frame !== frame) {
    [shown.posed, shown.frame] = [pose(mesh, index.skeleton, motion.frames[frame]), frame];
    $("count").textContent = `Frame ${frame + 1} of ${motion.ticks.length}`;
  }
  const posedEffect = effect && poseEffect(effect, tickNow());
  draw([[mesh, shown.posed], ...posedEffect ? [[effect.mesh, posedEffect]] : []], camera.view, clock);
}

let last = 0;
function loop(now) {
  if (!paused) clock += now - last;
  if (spinning && !camera.isHeld()) camera.view.yaw += (now - last) * 0.0008;
  last = now;
  const [w, h] = [canvas.clientWidth, canvas.clientHeight].map(v => Math.max(1, Math.round(v * devicePixelRatio)));
  if (canvas.width !== w || canvas.height !== h) [canvas.width, canvas.height] = [w, h];
  if (shown) render();
  requestAnimationFrame(loop);
}

// --- Start ---

function connectTabs() {
  const tabs = ["equipment", "character"];
  for (const tab of tabs) $(`tab-${tab}`).onclick = () => tabs.forEach(other => {
    $(`tab-${other}`).setAttribute("aria-selected", other === tab);
    $(other).hidden = other !== tab;
  });
}

function connectAnimations() {
  const options = emotes => Object.entries(emotes).map(([name, id]) => new Option(name, id));
  const capes = document.createElement("optgroup");
  capes.label = "Cape emotes";
  capes.append(...options(index.capes));
  $("emotes").append(...options(index.emotes), capes);
  $("emotes").onchange = e => e.target.value && play(Number(e.target.value));
  $("names").append(...index.anims.map(({ id, name }) => new Option("", `${name} (${id})`)));
  $("all").onchange = e => {
    const id = Number(e.target.value.match(/\((\d+)\)$/)?.[1] ?? e.target.value);
    if (index.animsById.has(id)) play(id);
  };
}

function connectButtons() {
  $("in").onclick = () => camera.zoom(1.25);
  $("out").onclick = () => camera.zoom(1 / 1.25);
  $("reset").onclick = camera.reset;
  $("spin").onclick = () => $("spin").setAttribute("aria-pressed", spinning = !spinning);
  $("pause").onclick = () => {
    setPaused(!paused);
    if (shown) writeAddress();
  };
  $("back").onclick = () => shown && showFrame(frameNow() - 1);
  $("next").onclick = () => shown && showFrame(frameNow() + 1);
}

async function start() {
  const byId = list => new Map(list.map(entry => [entry.id, entry])), loaded = await loadIndex();
  index = { ...loaded, itemsById: byId(loaded.items), animsById: byId(loaded.anims) };
  outfit = createOutfit(index);
  startEquipment(index, outfit, wear);
  connectTabs();
  connectAnimations();
  connectButtons();
  draw = await createRenderer(canvas, index.textures);
  await openAddress();
  onhashchange = openAddress; // only when the address is changed by hand, not by writeAddress
  requestAnimationFrame(loop);
}

start().catch(error => {
  console.error(error);
  $("name").textContent = error.message === "no WebGL" ? "This browser has no WebGL" : "Could not load the page";
});
