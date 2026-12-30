"""Checks for the parts of the baking that would fail silently."""
import json
import math
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import bake
from animation import apply_frame, compose, curve_value, invert, multiply
from bake import Baker, join_parts, lower_neighbours, pack16, write_data
from cache import CACHE_DIR, CONFIGS, NPC_GROUP, Model, Reader, decode_npc

HUGE = 3.4028234663852886e38
DATA_JS = Path(__file__).parent.parent / "docs/data.js"


class BakeTest(unittest.TestCase):
    def test_skip_counts_from_after_the_length_it_reads(self):
        r = Reader(b"\x02\xaa\xbb\x07")
        r.skip(r.u8())
        self.assertEqual(r.u8(), 7)

    def test_curve_hits_its_keys_and_eases_between_them(self):
        for weighted in (False, True):
            curve = [(0, 0.0, 10, 0, 10, 0), (10, 4.0, 10, 0, 10, 0)], 0, 0, weighted
            self.assertEqual([curve_value(curve, t) for t in (-5, 0, 10, 15)], [0, 0, 4, 4])
            self.assertAlmostEqual(curve_value(curve, 5), 2, places=4)

    def test_curve_steps(self):
        hold = [(0, 1.0, 0, 0, 0, 0), (10, 4.0, 0, 0, 0, 0)], 0, 0, False
        jump = [(0, 1.0, 0, 0, HUGE, HUGE), (10, 4.0, 0, 0, 0, 0)], 0, 0, False
        self.assertEqual((curve_value(hold, 5), curve_value(jump, 5)), (1, 4))

    def test_invert_undoes_a_bone_matrix(self):
        m = compose([0.3, -1.2, 2.0, 5, 6, 7, 1, 2, 0.5])
        for i, row in enumerate(multiply(m, invert(m))):
            for j, value in enumerate(row):
                self.assertAlmostEqual(value, float(i == j))

    def test_classic_rotation_turns_around_the_pivot(self):
        model = Model()
        model.verts, model.labels = [(10, 0, 0), (12, 0, 0)], [1, 2]
        skeleton = [0, 2], [[1], [2]], []
        verts, _ = apply_frame(model, {1: [0], 2: [1]}, {}, skeleton, [(0, 0, 0, 0), (1, 0, 0, 64)])
        self.assertTrue(all(math.isclose(a, b, abs_tol=1e-9) for a, b in zip(verts[1], (10, -2, 0))))

    def test_parts_share_the_corners_where_they_touch_but_not_with_a_hat(self):
        model = Model()
        model.verts, model.labels, model.weights = [(0, 0, 0), (1, 0, 0), (0, 0, 0), (0, 0, 0)], [1, 2, 3, 4], [[]] * 4
        model.faces, model.uv_faces = [(0, 1, 2), (3, 1, 0)], [(2, 1, 0), (3, 3, 3)]
        join_parts(model, first_hat=3)
        self.assertEqual((model.verts, model.labels), ([(0, 0, 0), (1, 0, 0), (0, 0, 0)], [1, 2, 4]))
        self.assertEqual((model.faces, model.uv_faces), ([(0, 1, 0), (2, 1, 0)], [(0, 1, 0), (2, 2, 2)]))

    @unittest.skipUnless(CACHE_DIR.exists(), "needs RuneLite's game cache")
    def test_a_later_colour_change_acts_on_an_earlier_one(self):
        baker = Baker()
        npc = {**decode_npc(baker.cache.files(CONFIGS, NPC_GROUP)[1620]), "recolor": []}
        plain, _ = baker.model(npc)
        old = plain.colors[0]
        changed, _ = baker.model({**npc, "recolor": [(old, 1), (1, 2)]})
        self.assertEqual([c for c, was in zip(changed.colors, plain.colors) if was == old], [2] * plain.colors.count(old))

    @unittest.skipUnless(shutil.which("node"), "needs Node.js")
    def test_the_page_unpacks_what_the_build_packs(self):
        model = Model()
        model.verts, model.faces = [(0, 0, 0)] * 5, [(0, 1, 2), (2, 1, 3)]  # vertex 4 is loose
        values = [0, 500, -500, 3, -9000, 9000, 1, -2, 3, 4]
        packed = list(pack16(values, lower_neighbours(model)))
        code = f"""import {{ lowerNeighbours, unpack16 }} from {json.dumps(DATA_JS.as_uri())};
            const links = lowerNeighbours([0, 1, 2, 2, 1, 3], 5);
            console.log(JSON.stringify([...unpack16(Uint8Array.from({packed}).buffer, links)]));"""
        done = subprocess.run(["node", "--input-type=module"], input=code, capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(done.stdout), values)

    def test_a_step_that_does_not_fit_stops_the_build(self):
        with self.assertRaises(OverflowError):
            pack16([0, 40000], [[], [0]])

    def test_packs_hold_every_blob_once_and_stay_small(self):
        blobs = {key: key.encode() * 400_000 for key in "abcd"}
        with tempfile.TemporaryDirectory() as folder:
            write_data(Path(folder) / "data", {"pets": []}, [["a", "b", "c"], ["b", "d"]], blobs)
            index = json.loads((Path(folder) / "data/index.json").read_text())
            stored = {}
            for name, entries in index["packs"].items():
                data = (Path(folder) / "data" / name).read_bytes()
                self.assertLessEqual(len(data), bake.PACK_SIZE)
                for key, size in entries:
                    self.assertNotIn(key, stored)
                    stored[key], data = data[:size], data[size:]
                self.assertEqual(data, b"")
        self.assertEqual(stored, blobs)

    def test_a_blob_without_a_group_stops_the_build_and_keeps_the_old_data(self):
        with tempfile.TemporaryDirectory() as folder:
            old = Path(folder) / "old.bin"
            old.touch()
            with self.assertRaises(ValueError):
                write_data(Path(folder), {}, [["a"]], {"a": b"1", "b": b"2"})
            self.assertTrue(old.exists())


if __name__ == "__main__":
    unittest.main()
