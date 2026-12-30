// The camera: drag turns, right- or shift-drag moves, wheel or pinch zooms, and the keyboard does all three.

export const START_VIEW = { yaw: 0.6, pitch: 0.3, zoom: 1.35, x: 0, y: 0 }; // x and y are in screen halves

/** Lets the pointer and the keys on `stage` change the view that it returns. A reset goes back to `start`. */
export function createCamera(stage, start = START_VIEW) {
  const view = { ...start };
  const pointers = new Map();
  const turn = (x, y) => {
    view.yaw += x;
    view.pitch = Math.max(-1.5, Math.min(1.5, view.pitch + y));
  };
  const move = (x, y) => {
    view.x = Math.max(-2, Math.min(2, view.x + x));
    view.y = Math.max(-2, Math.min(2, view.y + y));
  };
  const zoom = factor => {
    const before = view.zoom;
    view.zoom = Math.max(0.3, Math.min(8, before * factor));
    view.x *= view.zoom / before;
    view.y *= view.zoom / before;
  };
  const reset = () => Object.assign(view, start);
  const spread = () => {
    const [a, b] = [...pointers.values()];
    return { size: Math.hypot(a.x - b.x, a.y - b.y) || 1, x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
  };
  stage.onpointerdown = e => {
    stage.setPointerCapture(e.pointerId);
    pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  };
  stage.onpointermove = e => {
    const from = pointers.get(e.pointerId);
    if (!from) return;
    const pan = (x, y) => move(x * 2 / stage.clientWidth, -y * 2 / stage.clientHeight);
    const to = { x: e.clientX, y: e.clientY };
    if (pointers.size === 2) {
      const before = spread();
      pointers.set(e.pointerId, to);
      const after = spread();
      zoom(after.size / before.size);
      pan(after.x - before.x, after.y - before.y);
      return;
    }
    pointers.set(e.pointerId, to);
    if (e.buttons & 2 || e.shiftKey) pan(to.x - from.x, to.y - from.y);
    else turn((from.x - to.x) * 0.01, (to.y - from.y) * 0.01);
  };
  stage.onpointerup = stage.onpointercancel = e => pointers.delete(e.pointerId);
  stage.oncontextmenu = e => e.preventDefault();
  stage.ondblclick = reset;
  stage.addEventListener("wheel", e => {
    e.preventDefault();
    zoom(Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0015))); // a trackpad pinch arrives as ctrl + wheel
  }, { passive: false });
  stage.onkeydown = e => {
    const arrow = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (arrow && e.shiftKey) move(arrow[0] * 0.05, -arrow[1] * 0.05);
    else if (arrow) turn(-arrow[0] * 0.1, arrow[1] * 0.1);
    else if (e.key === "+" || e.key === "=") zoom(1.15);
    else if (e.key === "-") zoom(1 / 1.15);
    else if (e.key === "0") reset();
    else return;
    e.preventDefault();
  };
  return { view, zoom, reset, isHeld: () => pointers.size > 0 };
}
