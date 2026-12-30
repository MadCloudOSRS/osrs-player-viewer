// Opens the wiki's DPS calculator with the gear that is worn: the only thing that the page sends to another site.

const CALCULATOR = "https://tools.runescape.wiki/osrs-dps/";
const SLOTS = { 0: "head", 1: "cape", 2: "neck", 3: "weapon", 4: "body", 5: "shield", 7: "legs", 9: "hands", 10: "feet",
  12: "ring", 13: "ammo" };
const LOADOUT = "5f0c1d3e-7a52-4b8e-9c64-2d1a8e3b7f90"; // any UUID will do: it only says which loadout is selected
const DART = { blowpipeDartName: "Dragon dart", blowpipeDartId: 11230 }; // a blowpipe is refused without one

// The calculator also refuses a setup without levels, buffs or a monster. These are its own defaults, to change there.
const SKILLS = ["atk", "def", "hp", "magic", "prayer", "ranged", "str", "mining", "herblore", "farming"];
const levels = level => Object.fromEntries(SKILLS.map(skill => [skill, level]));
const BUFFS = { potions: [], onSlayerTask: true, inWilderness: false, kandarinDiary: true, chargeSpell: false,
  markOfDarknessSpell: false, forinthrySurge: false, soulreaperStacks: 5, baAttackerLevel: 0, chinchompaDistance: 4,
  usingSunfireRunes: false };
const DEFENCE_REDUCTIONS = { vulnerability: false, accursed: false, elderMaul: 0, dwh: 0, arclight: 0, emberlight: 0,
  bgs: 0, tonalztic: 0, seercull: 0, ayak: 0 };
const MONSTER = { id: 415, name: "Abyssal demon", version: "Standard", inputs: { isFromCoxCm: false,
  toaInvocationLevel: 0, toaPathLevel: 0, partyMaxCombatLevel: 126, partySumMiningLevel: 99, partyMaxHpLevel: 99,
  partySize: 1, monsterCurrentHp: 150, defenceReductions: DEFENCE_REDUCTIONS } };

/** What the calculator stores for a link; it looks up the items by id. The format is its own `ImportableData`. */
export function toSetup(worn) {
  const equipment = Object.fromEntries(Object.entries(worn).map(([slot, { id, name }]) =>
    [SLOTS[slot], { id, ...(/blowpipe/i.test(name) && { itemVars: DART }) }]));
  const loadout = { uuid: LOADOUT, name: "Player Viewer", equipment, skills: levels(99), boosts: levels(0),
    prayers: [], buffs: BUFFS, spell: null };
  return { serializationVersion: 13, selectedLoadout: LOADOUT, monster: MONSTER, loadouts: [loadout] };
}

/** Stores the gear at the wiki, which it needs for a link, and returns that link. */
async function storeSetup(worn) {
  const answer = await fetch(`${CALCULATOR}shortlink`, { method: "POST", body: JSON.stringify(toSetup(worn)),
    headers: { "Content-Type": "application/json" } });
  const id = answer.ok && (await answer.json()).data;
  if (typeof id !== "string") throw new Error(`no link from the wiki, status ${answer.status}`);
  return `${CALCULATOR}?${new URLSearchParams({ id })}`;
}

/** Opens the calculator in a new tab, and shows in `note` how that went. */
export async function openCalculator(worn, note) {
  const tab = open("", "_blank"); // browsers only allow a new tab during the click itself
  if (tab) tab.opener = null;
  note.textContent = "Opening…";
  try {
    const link = document.createElement("a");
    link.href = await storeSetup(worn);
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.textContent = "Open again";
    if (tab) tab.location = link.href;
    note.replaceChildren(link);
  } catch (error) {
    console.error(error);
    tab?.close();
    note.textContent = "Could not open the calculator";
  }
}
