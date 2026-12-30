// The Character tab: body type, the style of each body part and the colours.
import { rgb } from "./character.js";
import { $, button, element } from "./page.js";

/** Fills the tab. `onbody` is called with another body type, and `onchange` after a new style or colour. */
export function showLooks(index, outfit, onbody, onchange) {
  const body = element("div", ...["Body type A", "Body type B"].map((label, i) =>
    button(label, () => onbody(i), outfit.body === i)));
  body.className = "tabs";
  $("character").replaceChildren(body, ...index.parts.map((part, i) => styleRow(part, outfit.styles, i, onchange)),
    ...index.colours.map((colour, i) => swatches(colour, outfit.colours, i, onchange)));
}

/** A row to pick a style: from a menu, or one back or forward. */
function styleRow({ name, styles }, chosen, i, onchange) {
  const select = element("select", ...styles.map(style => new Option(style.name)));
  const set = style => {
    chosen[i] = select.selectedIndex = (style + styles.length) % styles.length;
    onchange();
  };
  const step = (sign, by, what) => {
    const b = button(sign, () => set(chosen[i] + by));
    b.setAttribute("aria-label", `${what} ${name.toLowerCase()} style`);
    return b;
  };
  select.selectedIndex = chosen[i];
  select.setAttribute("aria-label", name);
  select.onchange = () => set(select.selectedIndex);
  const row = element("div", name, step("‹", -1, "Previous"), select, step("›", 1, "Next"));
  row.className = "part";
  return row;
}

/** A button for each colour. A colour can have several shades: the first is the one to show. */
function swatches([name, [[, choices]]], chosen, i, onchange) {
  const box = element("div", ...choices.map((hsl, c) => {
    const b = button("", () => {
      chosen[i] = c;
      [...box.children].forEach((other, k) => other.setAttribute("aria-pressed", k === c));
      onchange();
    }, chosen[i] === c);
    b.style.background = `rgb(${rgb(hsl)})`;
    b.setAttribute("aria-label", `${name} colour ${c + 1}`);
    return b;
  }));
  box.className = "swatches";
  return element("fieldset", element("legend", `${name} colour`), box);
}
