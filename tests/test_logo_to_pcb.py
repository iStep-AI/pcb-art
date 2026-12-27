"""Offline tests for logo-to-pcb. Run from the plugin folder:

    python3 -m unittest discover tests -v

Needs the packages in skills/logo-to-pcb/requirements.txt (the tests skip with a clear
message if they are missing). No network, no fonts required, no real logos."""
import contextlib
import io
import os
import re
import sys
import tempfile
import unittest
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "skills", "logo-to-pcb", "scripts")
sys.path.insert(0, SCRIPTS)

try:
    import numpy as np
    import cv2
    from PIL import Image, ImageDraw
    import scipy, skimage, shapely  # noqa: F401
    HAVE = True
    WHY = ""
except Exception as e:  # pragma: no cover
    HAVE = False
    WHY = f"missing packages ({e}); pip install numpy opencv-python-headless scipy scikit-image shapely Pillow"

PXMM = 25


def make_logo(path, inverted=False, transparent=False, color=False, size=600):
    """A ring with a bold bar through it, drawn programmatically (synthetic fixture)."""
    fg_c = (200, 30, 40) if color else ((255, 255, 255) if inverted else (0, 0, 0))
    bg_c = (20, 40, 160) if color else ((0, 0, 0) if inverted else (255, 255, 255))
    if transparent:
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        fg_c = fg_c + (255,)
    else:
        im = Image.new("RGB", (size, size), bg_c)
    d = ImageDraw.Draw(im)
    d.ellipse([60, 60, size - 60, size - 60], outline=fg_c, width=70)
    d.rectangle([size // 2 - 40, 120, size // 2 + 40, size - 120], fill=fg_c)
    im.save(path)
    return path


@unittest.skipUnless(HAVE, WHY)
class GerberWriter(unittest.TestCase):
    def test_region_layer_format(self):
        import gerber_io
        m = np.zeros((200, 300), bool)
        m[40:160, 50:250] = True          # slab
        m[80:120, 100:150] = False        # hole in it
        m[90:110, 110:130] = True         # island inside the hole
        txt = gerber_io.region_layer_text(m, "Copper,L1,Top", "Positive", "t")
        lines = txt.splitlines()
        self.assertTrue(lines[0].startswith("G04"))
        self.assertIn("%FSLAX46Y46*%", lines)
        self.assertIn("%MOMM*%", lines)
        self.assertIn("%TF.FileFunction,Copper,L1,Top*%", lines)
        self.assertIn("%TF.FilePolarity,Positive*%", lines)
        self.assertTrue(any(l.startswith("%TF.GenerationSoftware,iStep") for l in lines))
        self.assertEqual(lines[-1], "M02*")
        self.assertEqual(txt.count("G36*"), txt.count("G37*"))
        self.assertEqual(txt.count("G36*"), 3)             # slab, hole, island
        self.assertIn("%LPC*%", lines)                     # the hole is a clear region
        # every coordinate line is well formed 4.6 integer data
        for l in lines:
            if l.endswith(("D01*", "D02*")):
                self.assertRegex(l, r"^X-?\d+Y-?\d+D0[12]\*$")
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "t.gtl")
            with open(p, "w") as f:
                f.write(txt)
            back = gerber_io.raster_from_gerber(p, 300, 200)
        self.assertFalse(back[100, 105])                   # hole stays a hole
        self.assertTrue(back[100, 120])                    # island is back
        self.assertTrue(back[50, 60])
        iou = (back & m).sum() / (back | m).sum()
        self.assertGreater(iou, 0.985)

    def test_mask_layer_is_negative(self):
        import gerber_io
        ext, func, pol = gerber_io.LAYERS["F_Mask"]
        self.assertEqual((ext, pol), ("GTS", "Negative"))
        self.assertEqual(gerber_io.LAYERS["F_Cu"][0], "GTL")
        self.assertEqual(gerber_io.LAYERS["B_Silk"][0], "GBO")

    def test_excellon_format(self):
        import gerber_io
        H = 250
        drills = [(100.0, 50.0, 0.3, True), (200.0, 50.0, 0.3, True), (200.0, 50.0, 0.3, True),  # duplicate
                  (300.0, 125.0, 1.0, True)]
        txt = gerber_io.excellon_text(drills, H, "t")
        lines = txt.splitlines()
        self.assertEqual(lines[0], "M48")
        self.assertIn("METRIC,TZ", lines)
        self.assertIn("T1C0.300", lines)
        self.assertIn("T2C1.000", lines)
        self.assertEqual(lines[-1], "M30")
        self.assertLess(lines.index("%"), lines.index("T1"))
        coords = [l for l in lines if re.match(r"^X\d", l)]
        self.assertEqual(len(coords), 3)                    # duplicate dropped
        for l in coords:
            self.assertRegex(l, r"^X\d+\.\d{3}Y\d+\.\d{3}$")
        self.assertIn("X4.000Y8.000", coords)               # (100px, 250-50px) at 25 px/mm
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "t.drl")
            with open(p, "w") as f:
                f.write(txt)
            ex = gerber_io.parse_excellon(p)
        self.assertTrue(ex["M48"] and ex["M30"] and ex["metric"])
        self.assertEqual(len(ex["holes"]), 3)
        self.assertEqual(sorted({d for *_, d in ex["holes"]}), [0.3, 1.0])

    def test_outline_exact(self):
        import gerber_io
        for w, h, r in ((40, 30, 3), (100.5, 61.3, 2.4), (25, 25, 0)):
            with tempfile.TemporaryDirectory() as td:
                p = os.path.join(td, "o.gko")
                with open(p, "w") as f:
                    f.write(gerber_io.outline_text(w, h, r, "t"))
                x0, y0, x1, y1 = gerber_io.outline_bbox(p)
            self.assertAlmostEqual(x1 - x0, w, places=4)
            self.assertAlmostEqual(y1 - y0, h, places=4)


@unittest.skipUnless(HAVE, WHY)
class DRC(unittest.TestCase):
    W_MM, H_MM = 20, 10

    def layers(self):
        W, H = self.W_MM * PXMM, self.H_MM * PXMM
        z = lambda: np.zeros((H, W), bool)
        return {k: z() for k in ("F_Cu", "B_Cu", "F_Mask", "B_Mask", "F_Silk", "B_Silk")}

    def run_drc(self, L, drills=()):
        import drc
        return drc.run_drc(L, list(drills), (self.W_MM, self.H_MM, 1.0))

    def test_clean_board_passes(self):
        L = self.layers()
        L["F_Cu"][120:126, 100:400] = True              # 0.24 mm trace
        res = self.run_drc(L)
        self.assertTrue(res.ok, res.violations)

    def test_too_thin_trace_is_caught(self):
        L = self.layers()
        L["F_Cu"][120:122, 100:400] = True              # 2 px = 0.08 mm
        res = self.run_drc(L)
        self.assertFalse(res.ok)
        self.assertTrue(any(v["rule"] == "copper trace width" and v["layer"] == "top copper" for v in res.violations))

    def test_too_close_copper_is_caught(self):
        L = self.layers()
        L["F_Cu"][100:110, 100:400] = True
        L["F_Cu"][112:122, 100:400] = True              # 2 px = 0.08 mm gap
        res = self.run_drc(L)
        self.assertTrue(any(v["rule"] == "copper space" for v in res.violations))

    def test_thin_silk_and_bad_drill_caught(self):
        L = self.layers()
        L["F_Silk"][100:102, 100:300] = True
        res = self.run_drc(L, drills=[(10.0, 5.0, 0.15)])
        rules = {v["rule"] for v in res.violations}
        self.assertIn("silk stroke width", rules)
        self.assertIn("drill diameter", rules)

    def test_copper_at_board_edge_caught(self):
        L = self.layers()
        L["F_Cu"][100:130, 2:60] = True                 # 0.08 mm from the left edge
        res = self.run_drc(L)
        self.assertTrue(any(v["rule"] == "copper to board edge" for v in res.violations))

    def test_annular_ring(self):
        L = self.layers()
        for k in ("F_Cu", "B_Cu"):
            u = L[k].astype(np.uint8)
            cv2.circle(u, (250, 125), 5, 1, -1)          # pad r = 0.2 mm
            L[k] = u > 0
        res = self.run_drc(L, drills=[(10.0, 5.0, 0.3)])  # drill r = 0.15 -> ring 0.05
        self.assertTrue(any(v["rule"] == "annular ring" for v in res.violations))


@unittest.skipUnless(HAVE, WHY)
class LogoPrep(unittest.TestCase):
    def mask_of(self, **kw):
        import logo_prep
        with tempfile.TemporaryDirectory() as td:
            p = make_logo(os.path.join(td, "l.png"), **kw)
            rgb, a = logo_prep.load_image(p)
            fg, info = logo_prep.find_foreground(rgb, a)
        return fg, info

    def test_inverted_logos_give_the_same_mask(self):
        dark, i1 = self.mask_of(inverted=False)            # black logo on white
        light, i2 = self.mask_of(inverted=True)            # white logo on black
        alpha, i3 = self.mask_of(transparent=True)         # logo on transparent
        colr, i4 = self.mask_of(color=True)                # red logo on blue
        self.assertIn("dark on light", i1["polarity"])
        self.assertIn("light on dark", i2["polarity"])
        self.assertIn("transparent", i3["polarity"])
        for other in (light, alpha, colr):
            iou = (dark & other).sum() / (dark | other).sum()
            self.assertGreater(iou, 0.97)
        # and it picked the ring + bar (about 30% of the picture), not the background
        self.assertTrue(0.15 < dark.mean() < 0.45, dark.mean())

    def test_invert_flag_flips(self):
        import logo_prep
        with tempfile.TemporaryDirectory() as td:
            p = make_logo(os.path.join(td, "l.png"))
            rgb, a = logo_prep.load_image(p)
            fg, _ = logo_prep.find_foreground(rgb, a)
            inv, _ = logo_prep.find_foreground(rgb, a, invert=True)
        self.assertEqual(int((fg & inv).sum()), 0)

    def test_blank_image_is_rejected(self):
        import logo_prep
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "blank.png")
            Image.new("RGB", (300, 300), (255, 255, 255)).save(p)
            rgb, a = logo_prep.load_image(p)
            with self.assertRaises(logo_prep.LogoError):
                logo_prep.find_foreground(rgb, a)

    def test_thin_features_removed_and_reported(self):
        import logo_prep
        m = np.zeros((300, 600), bool)
        m[100:200, 50:250] = True               # 4 mm block: fine
        m[50:52, 300:580] = True                # 2 px = 0.08 mm hairline
        clean, rep, warns = logo_prep.clean_mask(m, "gold art")
        self.assertTrue(clean[150, 100])
        self.assertFalse(clean[51, 400])
        self.assertTrue(warns and "thinner than 0.20 mm" in warns[0])

    def test_tones_split_wordmark_from_shape(self):
        import logo_prep
        im = Image.new("RGB", (800, 300), (5, 5, 8))
        d = ImageDraw.Draw(im)
        d.rectangle([20, 60, 300, 240], fill=(190, 255, 60))      # lime shape
        d.rectangle([380, 60, 780, 240], fill=(244, 244, 248))    # near-white wordmark block
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "two.png"); im.save(p)
            rgb, a = logo_prep.load_image(p)
        fg, _ = logo_prep.find_foreground(rgb, a)
        gold, word, info = logo_prep.split_tones(rgb, fg, a, "auto")
        self.assertEqual(info["tones"], 2)
        self.assertTrue(word[150, 600] and not word[150, 100])
        self.assertTrue(gold[150, 100] and not gold[150, 600])
        g1, w1, i1 = logo_prep.split_tones(rgb, fg, a, "1")
        self.assertEqual(i1["tones"], 1)
        self.assertFalse(w1.any())


@unittest.skipUnless(HAVE, WHY)
class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import logo_to_pcb
        cls.mod = logo_to_pcb
        cls.td = tempfile.TemporaryDirectory()
        cls.logo = make_logo(os.path.join(cls.td.name, "ring.png"), transparent=True)
        cls.out = os.path.join(cls.td.name, "out")
        cls.summary = logo_to_pcb.generate(cls.logo, cls.out, width_mm=40, mask="blue", finish="enig",
                                           text="TEST", style="minimal", seed=3, name="ring", quiet=True)

    @classmethod
    def tearDownClass(cls):
        cls.td.cleanup()

    def test_outline_dimensions_match_width(self):
        import gerber_io
        s = self.summary
        self.assertEqual(s["board"]["width_mm"], 40)
        p = os.path.join(self.out, "gerbers", "ring.GKO")
        x0, y0, x1, y1 = gerber_io.outline_bbox(p)
        self.assertAlmostEqual(x1 - x0, 40.0, places=3)
        self.assertAlmostEqual(y1 - y0, s["board"]["height_mm"], places=3)
        # height follows the logo's aspect: square logo -> a bit taller than wide (margins + text line)
        self.assertGreater(s["board"]["height_mm"], 40)
        self.assertTrue(s["checks"]["outline_matches_width"])

    def test_outputs_exist_and_are_fab_ready(self):
        s = self.summary
        self.assertTrue(s["fab_ready"], s["report"])
        self.assertEqual(s["drc"]["violations"], [])
        for k in ("zip", "front_preview", "back_preview", "order_settings"):
            self.assertTrue(os.path.isfile(s["files"][k]), k)
        self.assertTrue(os.path.isfile(os.path.join(self.out, "summary.json")))
        with zipfile.ZipFile(s["files"]["zip"]) as z:
            names = sorted(z.namelist())
        for ext in ("GTL", "GBL", "GTS", "GBS", "GTO", "GKO", "DRL"):
            self.assertIn(f"ring.{ext}", names)
        with Image.open(s["files"]["front_preview"]) as im:
            self.assertGreater(im.width, 300)

    def test_order_settings_content(self):
        with open(self.summary["files"]["order_settings"]) as f:
            md = f.read()
        for needle in ("Layers: **2**", "PCB thickness: **1.6**", "PCB color: **Blue**", "ENIG",
                       "Untented", "Remove Mark", "PCB qty: **5**", "estimate", "art", "online"):
            self.assertIn(needle, md)
        lo, hi = self.summary["order"]["estimated_price_usd_range"]
        self.assertTrue(0 < lo <= hi)
        self.assertTrue(self.summary["order"]["price_is_estimate"])

    def test_readback_matches_design(self):
        gross = self.summary["checks"]["readback_gross_mismatch_px"]
        self.assertTrue(all(v < 200 for v in gross.values()), gross)

    def test_same_seed_same_board(self):
        out2 = os.path.join(self.td.name, "out2")
        self.mod.generate(self.logo, out2, width_mm=40, mask="blue", finish="enig", text="TEST",
                          style="minimal", seed=3, name="ring", quiet=True)
        strip = lambda t: "\n".join(l for l in t.splitlines() if "CreationDate" not in l)
        for ext in ("GTL", "GBL", "GTS", "DRL"):
            with open(os.path.join(self.out, "gerbers", f"ring.{ext}")) as fa, open(os.path.join(out2, "gerbers", f"ring.{ext}")) as fb:
                a, b = fa.read(), fb.read()
            self.assertEqual(strip(a), strip(b), ext)

    def test_text_too_long_is_an_error(self):
        from logo_prep import LogoError
        with self.assertRaises(LogoError):
            self.mod.generate(self.logo, os.path.join(self.td.name, "o3"), width_mm=30,
                              text="A VERY LONG SLOGAN THAT CANNOT FIT ON THIS TINY BOARD AT ALL", style="minimal", quiet=True)

    def test_thin_logo_warns(self):
        p = os.path.join(self.td.name, "thin.png")
        im = Image.new("RGB", (1000, 400), (255, 255, 255))
        d = ImageDraw.Draw(im)
        d.rectangle([50, 50, 400, 350], fill=(0, 0, 0))
        for x in range(450, 950, 40):
            d.line([x, 60, x, 340], fill=(0, 0, 0), width=1)      # hairlines
        im.save(p)
        s = self.mod.generate(p, os.path.join(self.td.name, "o4"), width_mm=60, style="minimal", quiet=True)
        self.assertTrue(any("thinner than 0.20 mm" in w for w in s["warnings"]), s["warnings"])
        self.assertTrue(s["fab_ready"], s["report"])             # thin parts removed, board still legal


@unittest.skipUnless(HAVE, WHY)
class Misc(unittest.TestCase):
    def test_font_fallback_warns_and_works(self):
        import fonts
        old = os.environ.get("PCBART_FONT")
        os.environ["PCBART_FONT"] = "none"
        fonts.find_font_path.cache_clear(); fonts.get_font.cache_clear(); fonts._warned = False
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                f = fonts.get_font(30)
            self.assertIsNotNone(f)
            self.assertIn("no TrueType font found", err.getvalue())
            self.assertEqual(fonts.font_used(), "PIL built-in default")
        finally:
            if old is None:
                os.environ.pop("PCBART_FONT", None)
            else:
                os.environ["PCBART_FONT"] = old
            fonts.find_font_path.cache_clear(); fonts.get_font.cache_clear()

    def test_missing_packages_message(self):
        import importlib.util
        import logo_to_pcb
        real = importlib.util.find_spec
        importlib.util.find_spec = lambda name, *a, **k: None if name == "cv2" else real(name, *a, **k)
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err), self.assertRaises(SystemExit) as cm:
                logo_to_pcb.check_deps()
        finally:
            importlib.util.find_spec = real
        self.assertEqual(cm.exception.code, 3)
        self.assertIn("pip install", err.getvalue())
        self.assertIn("opencv-python-headless", err.getvalue())

    def test_svg_helper_gets_absolute_path(self):
        import logo_prep, shutil, subprocess
        seen = []
        real_which, real_run = shutil.which, subprocess.run
        shutil.which = lambda n, *a, **k: "/bin/true" if n == "rsvg-convert" else None
        subprocess.run = lambda c, **k: seen.append(c) or (_ for _ in ()).throw(OSError("stub"))
        try:
            with tempfile.TemporaryDirectory() as td:
                cwd = os.getcwd(); os.chdir(td)
                try:
                    with self.assertRaises(logo_prep.LogoError):
                        logo_prep._svg_to_image("-evil.svg")
                finally:
                    os.chdir(cwd)
        finally:
            shutil.which, subprocess.run = real_which, real_run
        self.assertTrue(seen and os.path.isabs(seen[0][-1]) and not seen[0][-1].startswith("-"), seen)

    def test_missing_file_is_clean_error(self):
        import logo_prep
        with self.assertRaises(logo_prep.LogoError):
            logo_prep.load_image("/definitely/not/here.png")

    def test_price_estimate_is_a_range(self):
        import orderinfo
        lo, hi = orderinfo.estimate_price(100, 100, "hasl", "green")
        self.assertTrue(lo < hi)
        lo2, hi2 = orderinfo.estimate_price(100, 100, "enig", "purple")
        self.assertTrue(lo2 > lo and hi2 > hi)


@unittest.skipUnless(HAVE, WHY)
class ArtKeepoutAndTenting(unittest.TestCase):
    """art_region() must keep the pour out; --tent-vias must change the Gerber mask, not just the order sheet."""

    def _board(self, tent=False, region=False):
        from pcbfab import Board, mm
        b = Board(40, 30, "green", seed=1, tent_vias=tent)
        m = np.zeros((b.H, b.W), bool)
        m[int(mm(10)):int(mm(20)), int(mm(15)):int(mm(25))] = True      # a 10 x 10 mm art block
        if region:
            b.art_region(m, 0.9)
        b.via(mm(6), mm(6))
        return b, m, mm

    def test_art_region_keeps_pour_out_on_both_sides(self):
        ctrl, m, mm = self._board(region=False)
        ctrl.finalize(stitch_mm=3.0)
        b, m, mm = self._board(region=True)
        b.finalize(stitch_mm=3.0)
        # control: pour is everywhere around the block's halo; with the region it must be empty there
        from scipy import ndimage as ndi
        halo = ndi.distance_transform_edt(~m) <= mm(0.9) - 2
        self.assertGreater(int((ctrl.CU & halo).sum()), 1000, "control pour should fill the halo area")
        self.assertEqual(int((b.CU & halo).sum()), 0, "front pour entered the art region halo")
        self.assertEqual(int((b.BCU & halo).sum()), 0, "back pour entered the art region halo")
        # pour still exists outside the keepout
        self.assertGreater(int(b.CU.sum()), 10000)

    def test_tented_via_has_no_mask_opening(self):
        for tent in (False, True):
            b, m, mm = self._board(tent=tent)
            b.finalize(stitch_mm=3.0)
            self.assertGreater(len(b.via_pts), 1)           # the explicit via + stitching vias
            opened = sum(1 for x, y, _ in b.via_pts if b.MO[int(y), int(x)])
            if tent:
                self.assertEqual(opened, 0)
                self.assertEqual(b.exposed_vias, 0)
            else:
                self.assertEqual(opened, len(b.via_pts))

    def test_tent_vias_changes_the_gerber(self):
        import logo_to_pcb, gerber_io
        with tempfile.TemporaryDirectory() as td:
            logo = make_logo(os.path.join(td, "ring.png"), transparent=True)
            res = {}
            for tent in (False, True):
                out = os.path.join(td, f"t{int(tent)}")
                s = logo_to_pcb.generate(logo, out, width_mm=40, mask="blue", finish="enig", text="TEST",
                                         style="minimal", seed=3, name="ring", tent_vias=tent, quiet=True)
                res[tent] = s
                self.assertTrue(s["fab_ready"], s["report"])
                gts = open(s["files"]["gerber_dir"] + "/ring.GTS").read()
                res[tent, "gts"] = gts
            open_, tented = res[False], res[True]
            self.assertEqual(open_["order"]["via_covering"], "untented")
            self.assertEqual(tented["order"]["via_covering"], "tented")
            self.assertTrue(tented["checks"]["via_covering_matches_gerber"])
            self.assertEqual(tented["checks"]["vias_with_mask_opening"], 0)
            self.assertGreater(tented["checks"]["vias_total"], 0)
            self.assertGreater(open_["checks"]["vias_with_mask_opening"], 0.95 * open_["checks"]["vias_total"])
            self.assertNotEqual(res[False, "gts"], res[True, "gts"], "tenting did not change the solder-mask Gerber")


@unittest.skipUnless(HAVE, WHY)
class NoPromoInOutput(unittest.TestCase):
    """v0.1.1: the skill must not tell the agent to append a promo line, and no tool output may carry one."""

    ROOT = os.path.dirname(HERE)

    def test_skill_and_readme_have_no_forced_cta(self):
        for rel in ("skills/logo-to-pcb/SKILL.md", "README.md"):
            with open(os.path.join(self.ROOT, rel)) as f:
                t = f.read()
            self.assertNotIn("istep.dev/book", t, rel)
            self.assertNotIn("?ref=", t, rel)
            self.assertNotIn("Want iStep to set this up", t, rel)
        with open(os.path.join(self.ROOT, "skills/logo-to-pcb/SKILL.md")) as f:
            self.assertIn("What this skill touches", f.read())

    def test_generated_files_have_no_cta(self):
        import logo_to_pcb
        with tempfile.TemporaryDirectory() as td:
            logo = make_logo(os.path.join(td, "ring.png"), transparent=True)
            out = os.path.join(td, "o")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                logo_to_pcb.generate(logo, out, width_mm=40, mask="blue", text="TEST", style="minimal",
                                     seed=3, name="ring")
            blob = buf.getvalue()
            for fn in ("order-settings.md", "summary.json"):
                with open(os.path.join(out, fn)) as f:
                    blob += f.read()
            self.assertNotIn("istep.dev/book", blob)
            self.assertNotIn("Want iStep", blob)


if __name__ == "__main__":
    unittest.main()
