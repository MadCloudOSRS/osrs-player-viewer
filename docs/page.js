// What the parts of the page share.

export const $ = id => document.getElementById(id);

export function element(tag, ...content) {
  const e = document.createElement(tag);
  e.append(...content);
  return e;
}

/** A button; with `pressed` it is one that shows a choice. */
export function button(label, onclick, pressed) {
  const b = element("button", label);
  b.type = "button";
  b.onclick = onclick;
  if (pressed !== undefined) b.setAttribute("aria-pressed", pressed);
  return b;
}

/** Runs `redraw`, which replaces the children of `box`, and keeps the keyboard focus at the same child. */
export function keepFocus(box, redraw) {
  const at = [...box.children].findIndex(child => child.contains(document.activeElement));
  redraw();
  const child = box.children[at];
  if (child) (child.matches("button") ? child : child.querySelector("button"))?.focus();
}

/** The wiki finds the page by item number, and searches for the name if it does not know the number. */
export const wikiPage = ({ id, name }) =>
  `https://oldschool.runescape.wiki/w/Special:Lookup?${new URLSearchParams({ type: "item", id, name })}`;
