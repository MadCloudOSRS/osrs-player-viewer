// The Equipment tab: the slots as in the game, and the list of items to put on.
import { equip } from "./outfit.js";
import { $, button, element, keepFocus, wikiPage } from "./page.js";
import { itemStatsButton, totalStatsButton } from "./stats.js";

// The places as in the game. The corner next to the head has the button for the stats of everything together.
const GRID = [null, 0, "total", 1, 2, 13, 3, 4, 5, null, 7, null, 9, 10, 12];
const BATCH = 120; // rows added at a time while scrolling
let index, outfit, onwear; // given to startEquipment
let slot = 0, waiting = []; // the chosen slot, and the items of the list that have no row yet
const rows = new Map(); // row of the list -> its item
const iconPlaces = new Map(); // item -> its number on the sheet of its slot

/** Shows the tab. `onwear` is called with everything that has to be worn after a click. */
export function startEquipment(...given) {
  [index, outfit, onwear] = given;
  const counts = {};
  for (const item of index.items) {
    const [place] = item.slots;
    counts[place] = (counts[place] ?? -1) + 1;
    iconPlaces.set(item, counts[place]);
  }
  $("slots").style.setProperty("--tile", `url(${index.pictures.tile})`);
  $("list").style.setProperty("--columns", index.icons.columns);
  $("slots").style.setProperty("--columns", index.icons.columns);
  $("search").oninput = showList;
}

/** The inventory icon of an item, cut from the sheet of its slot. */
function icon(item) {
  const e = element("i"), place = iconPlaces.get(item), { columns, sheets } = index.icons;
  e.className = "icon";
  e.style.backgroundImage = `url(data/${sheets[item.slots[0]]})`;
  e.style.setProperty("--column", place % columns);
  e.style.setProperty("--row", Math.floor(place / columns));
  return e;
}

// --- Slots ---

export function showSlots() {
  showWorn();
  showList();
}

/** Redraws the worn items. The list keeps its rows, so that equipping does not flash. */
export function showWorn() {
  keepFocus($("slots"), () => $("slots").replaceChildren(...GRID.map(cellOf)));
  for (const [row, item] of rows) row.setAttribute("aria-pressed", item === outfit.worn[item.slots[0]]);
  showWiki();
}

function cellOf(place) {
  const cell = element("div");
  if (place === null) return cell;
  const item = outfit.worn[place];
  const pick = place === "total" ? totalStatsButton(cell, outfit.worn) : slotButton(place, item);
  pick.className = "pick";
  cell.dataset.tip = item?.name ?? index.slots[place] ?? "Total stats";
  cell.append(pick);
  if (item) cell.append(...cornersOf(cell, place, item));
  else pick.style.backgroundImage = `url(${index.pictures[place]}), var(--tile)`;
  return cell;
}

function slotButton(place, item) {
  const b = button(item ? icon(item) : "", () => choose(place), slot === place);
  b.setAttribute("aria-label", `${index.slots[place]}: ${item?.name ?? "nothing"}`);
  return b;
}

function cornersOf(cell, place, item) {
  const info = itemStatsButton(cell, item), off = button("×", () => {
    const { [place]: _, ...rest } = outfit.worn;
    onwear(rest);
  });
  info.className = "corner info";
  off.className = "corner off";
  off.setAttribute("aria-label", `Take off ${item.name}`);
  for (const b of [info, off]) b.title = b.getAttribute("aria-label");
  return [info, off];
}

function choose(place) {
  slot = place;
  $("search").value = "";
  showSlots();
}

/** Points the Wiki button to the item in the chosen slot. A link without an address is a disabled one. */
function showWiki() {
  const item = outfit.worn[slot];
  if (item) $("wiki").href = wikiPage(item);
  else $("wiki").removeAttribute("href");
  $("wiki").setAttribute("aria-disabled", !item);
}

// --- List ---

/** Lists the items of the chosen slot, or those of every slot that match the search, the chosen slot first. */
function showList() {
  const words = $("search").value.toLowerCase().split(/\s+/).filter(Boolean);
  const here = item => item.slots[0] === slot, matches = item => words.every(w => item.name.toLowerCase().includes(w));
  const found = index.items.filter(item => item.slots.length && matches(item));
  waiting = [...found.filter(here), ...(words.length ? found.filter(item => !here(item)) : [])];
  rows.clear();
  $("list").textContent = waiting.length ? "" : "No items found";
  $("list").scrollTop = 0;
  addRows();
}

function rowOf(item) {
  const [place] = item.slots, put = () => onwear(equip(outfit.worn, item));
  const row = button(icon(item), put, outfit.worn[place] === item);
  row.append(item.name, element("small", place === slot ? "" : index.slots[place]));
  rows.set(row, item);
  return row;
}

function addRows() {
  $("list").append(...waiting.splice(0, BATCH).map(rowOf));
  if (waiting.length) listEnd.observe($("list").lastChild);
}

const listEnd = new IntersectionObserver(entries => entries.forEach(({ isIntersecting, target }) => {
  if (!isIntersecting) return;
  listEnd.unobserve(target);
  if (target === $("list").lastChild) addRows();
}), { root: $("list"), rootMargin: "1000px" });
