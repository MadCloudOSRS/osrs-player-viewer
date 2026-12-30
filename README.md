# OSRS Player Viewer

Dress an Old School RuneScape character with any item in the game and play its animations in 3D in the browser: pick a
body, hair and colours, try weapons with their own moves, play every emote, add up the stats of the gear and copy the
address to share what is on screen.

## Run it locally

The site in `docs/` is static and has no dependencies, but a browser only loads it from a web server:

```sh
python3 -m http.server --directory docs
```

Then open <http://localhost:8000>. It needs a browser with WebGL and the popover API: Chrome 114, Firefox 125, Safari 17
or newer.

## Update it after a game update

The models come from the game cache that [RuneLite](https://runelite.net) keeps on disk, which the build only reads. It
needs Python 3.12 or newer, a JDK of version 11 or newer and three RuneLite libraries (`runelite-api`, `cache` and
`slf4j-api`), which it finds in `~/.gradle` once you have built any RuneLite plugin with Gradle. Start RuneLite once so
that it downloads the update, and then run:

```sh
python3 tools/build.py
python3 -m unittest discover tools
```

This replaces `docs/data`. The build runs `tools/Icons.java` by itself. The tests of the page's own code need
[Node.js](https://nodejs.org).

The build stops when the game has something new that it cannot read. Some things are not in the game data and have to be
added by hand: which moves belong to a weapon in `tools/stances.py`, and the emotes and the colours of the character at
the top of `tools/build.py`. A weapon that is not listed gets the moves of its kind.

## How it works

| File | Purpose |
| --- | --- |
| `tools/cache.py`, `tools/definitions.py` | Read the game cache: models, animations, items and body parts |
| `tools/animation.py`, `tools/bake.py` | Pose and colour models, and write the compact files in `docs/data` |
| `tools/items.py` | Picks the items to list, without copies that only differ in charges or poison |
| `tools/stances.py` | Says which moves belong to which weapon |
| `tools/runelite.py`, `tools/pictures.py`, `tools/Icons.java` | Take names from RuneLite and draw the icons |
| `tools/build.py` | Packs everything for the page |
| `docs/data.js` | Downloads and unpacks the data, only when it is needed |
| `docs/outfit.js` | The rules for wearing items, and the outfit in the address |
| `docs/character.js` | Joins, lights and poses the parts of the character |
| `docs/renderer.js` | Draws them with WebGL, in the game's own drawing order |
| `docs/camera.js` | Mouse, touch and keyboard control |
| `docs/equipment.js`, `docs/stats.js`, `docs/looks.js` | The slots and the item list, the stats, and the looks |
| `docs/calculator.js` | Opens the wiki's DPS calculator with the gear |
| `docs/viewer.js` | The page itself |

"DPS calculator" sends the ids of the worn items to the
[calculator of the OSRS Wiki](https://tools.runescape.wiki/osrs-dps/), which stores them to make a link. The page sends
nothing else, and only after that click.

## Credits

Created using intellectual property belonging to Jagex Limited under the terms of Jagex's Fan Content Policy. This
content is not endorsed by or affiliated with Jagex.

The licence in `LICENSE` covers the code. The models, animations, icons and textures in `docs/data` belong to Jagex.

The idle stances of weapons were looked up in the data of the RuneLite plugin
[Fashionscape](https://github.com/equirs/fashionscape-data) and the moves in
[Weapon Animation Replacer](https://github.com/geheur/weapon-animation-replacer).
