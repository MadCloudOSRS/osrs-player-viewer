// The panel with the stats of an item, or of everything worn together. The browser opens and closes it itself.
import { openCalculator } from "./calculator.js";
import { totalStats } from "./outfit.js";
import { $, button, element, wikiPage } from "./page.js";

const STYLES = ["Stab", "Slash", "Crush", "Magic", "Range"];
const GROUPS = [["Attack bonus", STYLES], ["Defence bonus", STYLES],
  ["Other bonuses", ["Melee strength", "Ranged strength", "Magic damage", "Prayer", "Attack speed"]]];
const TICK = 0.6; // seconds of a game tick, which attack speed counts in

function describe(name, n) {
  const signed = value => (value < 0 ? "" : "+") + value;
  if (name === "Attack speed") return n ? `${n} ticks (${(n * TICK).toFixed(1)} s)` : "0";
  return name === "Magic damage" ? `${signed(n / 10)}%` : signed(n);
}

/** Fills the panel and puts it next to a cell of the slots. An item without stats shows zeros. */
function fill(cell, title, stats, ...after) {
  let next = 0;
  const rows = GROUPS.flatMap(([heading, names]) => [element("h3", heading), ...names.map(name =>
    element("div", element("span", name), element("span", describe(name, stats[next++] ?? 0))))]);
  $("stats").replaceChildren(element("strong", title), ...rows, ...after);
  const { right, top } = cell.getBoundingClientRect();
  $("stats").style.setProperty("--x", `${right + 8}px`);
  $("stats").style.setProperty("--y", `${top}px`);
}

function statsButton(label, title, onclick) {
  const b = button(label, onclick);
  b.setAttribute("aria-label", title);
  b.popoverTargetElement = $("stats");
  return b;
}

export function itemStatsButton(cell, item) {
  return statsButton("i", `Stats and wiki page of ${item.name}`, () => {
    const wiki = element("a", "Wiki");
    wiki.href = wikiPage(item);
    wiki.target = "_blank";
    wiki.rel = "noopener noreferrer";
    fill(cell, item.name, item.stats, wiki);
  });
}

export function totalStatsButton(cell, worn) {
  return statsButton("", "Total stats", () => {
    const note = element("small");
    note.setAttribute("role", "status");
    fill(cell, "Total stats", totalStats(worn), button("DPS calculator", () => openCalculator(worn, note)), note);
  });
}
