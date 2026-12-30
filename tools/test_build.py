"""Checks what the build makes and that the page unpacks, dresses and poses it the same way."""
import base64
import json
import random
import re
import shutil
import struct
import subprocess
import unittest
from collections import defaultdict

import build
import items
from animation import apply_frame
from bake import lit_colors, texture_coords
from build import DATA, NO_BONE, bind_loose, groups_of, pack_animation, pack_model
from cache import Model
from definitions import decode_item, decode_kit, stats_of
from pictures import centred
from stances import moves_of

DOCS = DATA.parent
KINDS = [0, 2, 1, 0, 3, 5]
LABELS = [[1], [1, 2], [2], [2], [2, 3], [4]]
FRAMES = [[(0, 1, -2, 3), (1, 40, 200, 9), (2, 5, -300, 7)], [(3, 0, 0, 0), (4, 64, 128, 200), (5, 6, 0, 0)]]


def run_page_code(code, data=None):
    """Runs code with the functions of the page, `input` and `print` at hand, and returns what it prints."""
    imports = "".join(f"import * as {name} from {json.dumps((DOCS / name).with_suffix('.js').as_uri())};"
                      for name in ("calculator", "character", "outfit"))
    done = subprocess.run(["node", "--input-type=module"], capture_output=True, text=True, check=True, input=f"""
        {imports} const input = {json.dumps(data)}, print = value => console.log(JSON.stringify(value));
        {code}""")
    return json.loads(done.stdout)


def sample_model():
    dice, model = random.Random(7), Model()
    model.verts = [(dice.randint(-90, 90), dice.randint(-200, 0), dice.randint(-90, 90)) for _ in range(30)]
    model.labels = [dice.randint(1, 3) for _ in model.verts]
    model.faces = [tuple(dice.sample(range(30), 3)) for _ in range(40)]
    model.colors = [dice.randint(0, 65535) for _ in model.faces]
    model.types = [dice.randint(0, 1) for _ in model.faces]
    model.textures = [dice.choice([-1, -1, 59]) for _ in model.faces]
    model.uv_faces = [tuple(dice.sample(range(30), 3)) for _ in model.faces]
    model.priorities = [dice.randint(0, 11) for _ in model.faces]
    model.alphas = [dice.choice([0, 0, 100]) for _ in model.faces]
    model.face_labels = [dice.randint(3, 4) for _ in model.faces]
    return model


def places_of(labels):
    places = defaultdict(list)
    for i, label in enumerate(labels):
        places[label].append(i)
    return places


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class PageMatchesBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = sample_model()
        packed = {"model": pack_model(cls.model), "animation": pack_animation([4, 9], FRAMES)}
        cls.page = run_page_code("""
            const bytes = text => Uint8Array.from(Buffer.from(text, "base64")).buffer;
            const part = { models: [character.readModel(bytes(input.model))], offset: 0, recolor: [], retexture: [] };
            const mesh = character.buildMesh([part], []), motion = character.readAnimation(bytes(input.animation));
            const poses = motion.frames.map(frame => character.pose(mesh, input.skeleton, frame));
            print({ ticks: motion.ticks, shades: [...mesh.shades], uv: [...mesh.uv],
              verts: poses.map(p => [...p.verts]), alphas: poses.map(p => [...p.alphas]) });""",
            {"skeleton": [KINDS, LABELS], **{k: base64.b64encode(data).decode() for k, data in packed.items()}})

    def test_poses(self):
        # The page numbers the vertices in the order in which the faces use them.
        order = dict.fromkeys(v for face in [*self.model.faces, *self.model.uv_faces] for v in face)
        for i, frame in enumerate(FRAMES):
            verts, alphas = apply_frame(self.model, places_of(self.model.labels), places_of(self.model.face_labels),
                                        (KINDS, LABELS, None), frame)
            for got, want in zip(self.page["verts"][i], [c for v in order for c in verts[v]], strict=True):
                self.assertAlmostEqual(got, want, places=3)
            self.assertEqual(self.page["alphas"][i], alphas)
        self.assertEqual(self.page["ticks"], [4, 9])

    def test_light(self):
        # A contrast of -2 cancels a rounding in lit_colors: the client rounds the square root before it multiplies.
        for got, want in zip(self.page["shades"], lit_colors(self.model, 0, -2), strict=True):
            self.assertAlmostEqual(got, want, delta=2)  # they also round a half differently, and then double it

    def test_texture_coordinates(self):
        for got, want in zip(self.page["uv"], texture_coords(self.model), strict=True):
            self.assertAlmostEqual(got, want, places=3)


@unittest.skipUnless(shutil.which("node"), "needs Node.js")
class PageTest(unittest.TestCase):
    INDEX = """
        const part = place => ({ place, styles: [{ kits: [place, place] }, { kits: [place + 20, place + 40] }] });
        const item = (id, ...slots) => ({ id, slots, models: [[id], [-id]], offset: [0, 0], stats: [] });
        const [shield, twoHander, helm] = [item(105, 5), item(103, 3, 5), item(100, 0, 8, 11)];
        const parts = [8, 11, 4, 6, 9, 7, 10].map(part);
        const ids = parts.flatMap(({ styles }) => styles.flatMap(style => style.kits));
        const kits = Object.fromEntries(ids.map(id => [id, { models: [id] }]));
        const index = { parts, kits, colours: [["Hair", [[1, [10, 11, 12]]]]],
          itemsById: new Map([shield, twoHander, helm, { ...item(7), slots: [] }].map(item => [item.id, item])) };
        """

    def test_what_is_worn_and_drawn(self):
        got = run_page_code(self.INDEX + """
            const drawn = (worn, held = [-1, -1]) =>
              outfit.dress(index, { body: 0, styles: Array(7).fill(0), worn }, held).map(part => part.models[0]);
            print({ shieldFirst: Object.keys(outfit.equip({ 5: shield }, twoHander)),
              shieldLast: Object.keys(outfit.equip({ 3: twoHander }, shield)),
              bare: drawn({}), helm: drawn({ 0: helm }),
              hidden: drawn({ 3: twoHander }, [0, -1]), replaced: drawn({ 3: twoHander }, [0, 105]) });""")
        self.assertEqual(got, {"shieldFirst": ["3"], "shieldLast": ["5"], "bare": [4, 6, 7, 8, 9, 10, 11],
                               "helm": [100, 4, 6, 7, 9, 10], "hidden": [4, 6, 7, 8, 9, 10, 11],
                               "replaced": [4, 105, 6, 7, 8, 9, 10, 11]})

    def test_the_address_brings_an_outfit_back(self):
        fields = run_page_code(self.INDEX + """
            const before = { ...outfit.createOutfit(index), body: 1, styles: [1, 0, 0, 0, 0, 0, 1], colours: [2],
              worn: { 0: helm, 3: twoHander } };
            const fields = outfit.toFields(index, before);
            const after = outfit.fromFields(index, new URLSearchParams(fields), outfit.createOutfit(index));
            print([fields.items, JSON.stringify(before) === JSON.stringify(after)]);""")
        self.assertEqual(fields, [[100, 103], True])

    def test_an_address_with_nonsense_leaves_the_outfit_as_it_was(self):
        got = run_page_code(self.INDEX + """
            const before = outfit.createOutfit(index), texts = ["", "body=x&kits=9999,a,-1&colors=3&items=1,7,x",
              "colors=-1", "colors=1.5", "colors=length", "items=__proto__&kits=constructor"];
            const read = text => outfit.fromFields(index, new URLSearchParams(text), before);
            print(texts.map(text => JSON.stringify(read(text)) === JSON.stringify(before)));""")
        self.assertEqual(got, [True] * 6)

    def test_only_held_items_keep_their_own_vertices(self):
        got = run_page_code("""
            const face = { nv: 3, nf: 1, verts: [0, 1, 0, 0, 0, 1, 0, 0, 0], corners: [0, 1, 2], uvCorners: [0, 1, 2],
              colors: [5], textures: [-1], types: [2], priorities: [0], alphas: [0], faceLabels: [0],
              labels: [1, 1, 1] };
            const both = held => character.buildMesh([false, held].map(held =>
              ({ models: [face], offset: 0, recolor: [], retexture: [], held })), []);
            print([both(false).verts.length / 3, both(true).verts.length / 3, both(false).alphas[0]]);""")
        self.assertEqual(got, [3, 6, 255])  # and a face of type 2 is hidden

    def test_total_stats(self):
        got = run_page_code("""
            const item = (...stats) => ({ stats }), zeros = Array(12).fill(0);
            const sword = item(5, -2, ...zeros, 4), cape = item(1, 1, ...zeros, 9);
            print([outfit.totalStats({ 1: cape, 3: sword, 0: item() }), outfit.totalStats({ 1: cape })]);""")
        self.assertEqual(got, [[6, -1, *[0] * 12, 4], [1, 1, *[0] * 12, 0]])

    def test_an_effect_plays_along_and_then_disappears(self):
        got = run_page_code("""
            const mesh = { verts: Float32Array.of(0, 0, 0), alphas: Uint8Array.of(0), byLabel: new Map([[1, [0]]]) };
            const motion = { ticks: [2, 3], total: 5, frames: [[[0, 10, 0, 0]], [[0, 20, 0, 0]]] };
            const effect = { mesh, skeleton: [[1], [[1]]], motion };
            print([1, 2, 5].map(tick => character.poseEffect(effect, tick)?.verts[0] ?? null));""")
        self.assertEqual(got, [10, 20, None])

    def test_gear_goes_to_the_slots_of_the_calculator(self):
        got = run_page_code("""
            const worn = { 3: { id: 12926, name: "Toxic blowpipe" }, 12: { id: 11771, name: "Ring" } };
            print(calculator.toSetup(worn));""")
        dart = {"blowpipeDartName": "Dragon dart", "blowpipeDartId": 11230}
        self.assertEqual(got["loadouts"][0]["equipment"],
                         {"weapon": {"id": 12926, "itemVars": dart}, "ring": {"id": 11771}})
        self.assertEqual(got["selectedLoadout"], got["loadouts"][0]["uuid"])


class DecodingTest(unittest.TestCase):
    def test_what_is_visible_moves_to_the_middle(self):
        corner = [(0, 0), (0, 1)]
        for seen in (corner, [(4, 3), (4, 4)], [(2, 1), (2, 2)]):
            picture = b"".join(b"abc\xff" if (y, x) in seen else bytes(4) for y in range(5) for x in range(5))
            _, _, moved = centred(5, 5, picture)
            self.assertIn([divmod(i, 5) for i in range(25) if moved[i * 4 + 3]], ([(2, 1), (2, 2)], [(2, 2), (2, 3)]))

    def test_item(self):
        data = (b"\x01\x00\x09\x02Sword\0" + b"\x0d\x03\x0e\x05" + b"\x17\x01\x00\x02"
                + b"\x30" + struct.pack(">iB", 70000, 6) + b"\x28\x01\x00\x07\x00\x08" + b"\x5e\x00\x19"
                + b"\xf9\x02\x00\x00\x00\x01\xff\xff\xff\xfe\x01\x00\x01\xc3Check\0" + b"\0")
        self.assertEqual(decode_item(data), {
            "name": "Sword", "slots": [3, 5], "models": [[256], [70000]], "offset": [2, 6], "recolor": [(7, 8)],
            "retexture": [], "category": 25, "params": {1: -2, 451: "Check"}, "icon": 9})

    def test_stats(self):
        blowpipe = {4: 30, 12: 20, 14: 3, 436: 75, 451: "Check"}
        self.assertEqual(stats_of({"params": blowpipe}), [0, 0, 0, 0, 30, 0, 0, 0, 0, 0, 0, 20, 0, 0, 3])
        self.assertEqual(stats_of({"params": {436: 75, 11: 0}}), [])

    def test_bytes_left_over_are_an_error(self):
        with self.assertRaises(ValueError):
            decode_kit(b"\x01\x02\0\0")

    def test_loose_vertices_follow_the_nearest_bone(self):
        model = Model()
        model.verts, model.labels = [(0, 0, 0), (50, 0, 0), (49, 0, 0), (9, 0, 0)], [4, 8, NO_BONE, NO_BONE]
        bind_loose(model)
        self.assertEqual(model.labels, [4, 8, 8, 8])


class ListingTest(unittest.TestCase):
    def item(self, name, slot=3, model=1, params=None, constant=""):
        return {"name": name, "slots": [slot], "models": [[model], []], "recolor": [], "retexture": [],
                "params": params or {}, "constant": constant}

    def kept(self, *found):
        """Each item is (name, model, attack bonus)."""
        listed = {i: self.item(name, 3, model, {0: bonus}) for i, (name, model, bonus) in enumerate(found)}
        return [found[i][0] for i in sorted(items.regular_items(listed))]

    def test_states_fold_into_the_regular_item(self):
        self.assertEqual(self.kept(("Flail 100", 1, 5), ("Flail", 1, 5), ("Flail 0", 2, 0)), ["Flail"])
        self.assertEqual(self.kept(("Dagger(p++)", 2, 5), ("Dagger", 1, 5), ("Mask (10)", 3, 0), ("Mask", 4, 0),
                                   ("Dagger (cr)", 5, 5), ("Dagger (p)(cr)", 6, 5)), ["Dagger", "Mask", "Dagger (cr)"])
        self.assertEqual(self.kept(("Bow 1/10 (i)", 1, 5), ("Bow 2/10 (i)", 1, 5), ("Bow", 1, 4)),
                         ["Bow 1/10 (i)", "Bow"])
        self.assertEqual(self.kept(("Necklace(8)", 1, 5), ("Necklace(7)", 1, 5)), ["Necklace(8)"])

    def test_variants_stay(self):
        variants = [("Helm", 1, 5), ("Helm (g)", 2, 5), ("Boots (1)", 3, 1), ("Boots (2)", 4, 2)]
        self.assertEqual(self.kept(*variants), [name for name, _, _ in variants])

    def test_rings_without_stats_stay_apart(self):
        names = ("Ring of recoil", "Gold ring", "Ring of dueling(8)", "Ring of dueling(7)")
        self.assertEqual(items.regular_items({i: self.item(name, 12) for i, name in enumerate(names)}), {0, 1, 2})

    def test_worn_version_goes_first(self):
        capes = {13280: self.item("Max cape", 1, constant="SKILLCAPE_MAX"),
                 13342: self.item("Max cape", 1, constant="SKILLCAPE_MAX_WORN")}
        self.assertEqual(items.regular_items(capes), {13342})

    def test_one_of_a_name_with_stats(self):
        sceptres = {i: self.item("Sceptre", 3, i, params) for i, params in enumerate(({}, {0: 5}, {0: 6}))}
        self.assertEqual(items.regular_items(sceptres), {1})

    def test_colours_get_the_name_of_the_wiki(self):
        names = {"GRACEFUL_HOOD": "Item", "GRACEFUL_HOOD_WORN": "Item", "ZEAH_GRACEFUL_TOP_ARCEUUS": "Item (Arceuus)",
                 "GRACEFUL_CAPE_WYRM_WORN": "Item (Varlamore)", "POH_SHIELD_HAM_ADAMANT": "Item (HAM)",
                 "POH_HELMET_ARRAV": "Item (Arrav)", "RUNE_KITESHIELD": "Item", "": "Item"}
        self.assertEqual({constant: items.with_colour("Item", constant) for constant in names}, names)


class MovesTest(unittest.TestCase):
    def test_weapons_get_their_own_moves(self):
        weapons = ((-1, "", None), (11802, "Armadyl godsword", None), (4151, "Abyssal whip", 150),
                   (1215, "Dragon dagger", None))
        moves = {name: dict(moves_of(item_id, name, category)) for item_id, name, category in weapons}
        self.assertEqual((moves[""]["Punch"], moves["Armadyl godsword"]["Idle"], moves["Abyssal whip"]["Lash"],
                          moves["Dragon dagger"]["Special"]), (422, 7053, 1658, 1062))

    def test_emotes_are_unique(self):
        self.assertEqual(len(build.EMOTES), len(set(build.EMOTES.values())))


class SiteTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = json.loads((DATA / "index.json").read_text())

    def test_the_packs_hold_everything_that_the_page_needs(self):
        held = [key for entries in self.index["packs"].values() for key, _ in entries]
        # JSON turns the numbers of the animations into text
        index = {**self.index, "bodyB": {int(a): b for a, b in self.index["bodyB"].items()}}
        self.assertEqual(sorted(held), sorted({key for group in groups_of(index) for key in group}))

    def test_the_folder_holds_the_packs_and_the_icons_and_nothing_else(self):
        sizes = {file.name: file.stat().st_size for file in DATA.glob("*.bin")}
        packs = {name: sum(size for _, size in entries) for name, entries in self.index["packs"].items()}
        self.assertEqual(sizes, packs)
        self.assertEqual({file.name for file in DATA.iterdir()},
                         {"index.json", *packs, *self.index["icons"]["sheets"].values()})

    def test_the_page_links_only_to_the_wiki(self):
        for file in [DOCS / "index.html", *DOCS.glob("*.css"), *DOCS.glob("*.js")]:
            links = set(re.findall(r"https?://[^/\"'`; ]+", file.read_text())) - {"http://www.w3.org"}
            self.assertLessEqual(links, {"https://oldschool.runescape.wiki", "https://tools.runescape.wiki"}, file.name)


if __name__ == "__main__":
    unittest.main()
