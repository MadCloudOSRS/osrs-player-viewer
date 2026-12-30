// What the character wears and looks like: the rules for putting gear on, and the outfit in the address.

export const WEAPON = 3;
const SHIELD = 5, PLACES = 12, ATTACK_SPEED = 14, STATS = 15; // the order of STATS is in tools/definitions.py

/** An outfit holds the body type (0 or 1), the chosen style and colour of each part, and the item in each slot. */
export const createOutfit = index =>
  ({ body: 0, styles: index.parts.map(() => 0), colours: index.colours.map(() => 0), worn: {} });

/** Puts an item on and takes off whatever cannot be worn with it. */
export function equip(worn, item) {
  const [place, ...covers] = item.slots, next = {};
  for (const [slot, other] of Object.entries(worn)) {
    if (+slot !== place && !covers.includes(+slot) && !other.slots.slice(1).includes(place)) next[slot] = other;
  }
  next[place] = item;
  return next;
}

/** The stats of everything worn together. Only a weapon has an attack speed. */
export function totalStats(worn) {
  const rows = Object.values(worn).map(item => item.stats).filter(stats => stats.length);
  const total = rows.reduce((sum, stats) => sum.map((n, i) => n + stats[i]), Array(STATS).fill(0));
  total[ATTACK_SPEED] = worn[WEAPON]?.stats[ATTACK_SPEED] ?? 0;
  return total;
}

/**
 * The parts to draw, in the game's order.
 * `held` is what the animation puts in the hands, as [weapon, shield]: -1 keeps the item, 0 hides it.
 */
export function dress(index, outfit, held) {
  const places = Array(PLACES).fill(null), { body } = outfit;
  index.parts.forEach(({ place, styles }, i) => {
    places[place] = { offset: 0, ...index.kits[styles[outfit.styles[i]].kits[body]] };
  });
  const wear = ({ models, offset, recolor, retexture }) =>
    ({ models: models[body], offset: offset[body], recolor, retexture });
  for (const item of Object.values(outfit.worn)) for (const covered of item.slots.slice(1)) places[covered] = null;
  for (const [place, item] of Object.entries(outfit.worn)) places[place] = wear(item);
  [WEAPON, SHIELD].forEach((place, hand) => {
    const item = index.itemsById.get(held[hand]);
    if (held[hand] >= 0) places[place] = item ? wear(item) : null;
  });
  return places.flatMap((part, place) => part ? { ...part, held: place === WEAPON || place === SHIELD } : []);
}

/** The colour pairs for the chosen hair, torso, legs, feet and skin colour. */
export const playerColors = (index, chosen) =>
  index.colours.flatMap(([, shades], i) => shades.flatMap(([from, choices]) => [from, choices[chosen[i]]]));

/** The address holds kit and item ids rather than places in a list, so it survives a game update. */
export function toFields(index, { body, styles, colours, worn }) {
  const kits = index.parts.map((part, i) => part.styles[styles[i]].kits[body]);
  return { body: "ab"[body], kits, colors: colours, items: Object.values(worn).map(item => item.id) };
}

/** Takes what it knows from the fields of an address, and for the rest the style and colours of `before`. */
export function fromFields(index, fields, before) {
  const numbers = key => (fields.get(key) ?? "").split(",").filter(Boolean).map(Number);
  const body = fields.get("body") === "b" ? 1 : 0, kits = numbers("kits"), chosen = numbers("colors");
  const styles = index.parts.map((part, i) => {
    const style = part.styles.findIndex(({ kits: choices }) => choices[body] === kits[i]);
    return style < 0 ? before.styles[i] : style;
  });
  const colours = index.colours.map(([, [[, choices]]], i) => chosen[i] in choices ? chosen[i] : before.colours[i]);
  const items = numbers("items").map(id => index.itemsById.get(id)).filter(item => item?.slots.length);
  return { body, styles, colours, worn: items.reduce(equip, {}) };
}
