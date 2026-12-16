"""Algorithm invariants, reporting regressions, optional native round-trips."""
from dataclasses import replace
import json
import math
import os
from pathlib import Path
import tempfile
import unittest

from engine import Optimizer, Tools, blocks, crop_boxes, fingerprint, gain_passes, region_count, run_image
from report import summaries
from suite import HERE, base_settings, cases

CONFIG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))


class OptimizerTests(unittest.TestCase):
    def test_jxl_keeps_the_bracket_after_multiple_bisections(self):
        opt = Optimizer(base_settings(CONFIG, "jxl", "quality"))
        self.assertEqual(opt.observe(1, True), (1.5, None))
        midpoint, reason = opt.observe(1.5, False)
        self.assertAlmostEqual(midpoint, math.sqrt(1.5))
        self.assertIsNone(reason)
        next_value, reason = opt.observe(midpoint, False)
        self.assertAlmostEqual(next_value, math.sqrt(midpoint))
        self.assertEqual(opt.ok, 1)
        self.assertIsNone(reason)
        value, reason = opt.observe(next_value, True)
        self.assertAlmostEqual(value, math.sqrt(next_value * midpoint))
        value, reason = opt.observe(value, False)
        self.assertIsNone(value)
        self.assertEqual(reason, "converged")

    def test_avif_reaches_the_last_passing_integer(self):
        opt = Optimizer(base_settings(CONFIG, "avif", "quality"))
        value, reason = 70, None
        visited = []
        while value is not None:
            visited.append(value)
            value, reason = opt.observe(value, value >= 60)
        self.assertEqual(visited, [70, 62, 54, 58, 60, 59])
        self.assertEqual((opt.ok, opt.ko, reason), (60, 59, "converged"))

    def test_saturated_failure_is_not_convergence(self):
        for codec, value in [("jxl", .05), ("avif", 99), ("heif", 100)]:
            with self.subTest(codec=codec):
                opt = Optimizer(base_settings(CONFIG, codec, "quality"))
                self.assertEqual(opt.observe(value, False), (None, "parameter_limit"))

    def test_lowest_quality_passing_is_a_valid_boundary_solution(self):
        opt = Optimizer(base_settings(CONFIG, "heif", "quality"))
        self.assertEqual(opt.observe(1, True), (None, "converged"))

    def test_invalid_steps_and_fractional_quality_rejected(self):
        baseline = base_settings(CONFIG, "avif", "quality")
        for changed in [{"step": 0}, {"step": 1.1}, {"initial": 99.5}, {"initial": 100},
                        {"budget_seconds": float("nan")}, {"max_attempts": 0}, {"threads": 0}]:
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                replace(baseline, **changed).validate()
        with self.assertRaises(ValueError):
            replace(base_settings(CONFIG, "jxl", "quality"), step=1).validate()

    def test_relative_and_absolute_gain_must_both_pass(self):
        settings = base_settings(CONFIG, "jxl", "quality")
        self.assertFalse(gain_passes(100_000, 75_000, settings))  # 25%, but <32 KiB.
        self.assertFalse(gain_passes(1_000_000, 950_000, settings))  # >32 KiB, but 5%.
        self.assertTrue(gain_passes(1_000_000, 900_000, settings))


class RegionTests(unittest.TestCase):
    def test_megapixel_boundaries_are_in_pixels(self):
        for pixels, expected in [(1_000_000, 1), (1_000_001, 2), (3_000_000, 2),
                                 (3_000_001, 4), (6_000_000, 4), (6_000_001, 6),
                                 (9_000_000, 6), (9_000_001, 7)]:
            self.assertEqual(region_count(pixels, 1), expected)
        self.assertEqual(region_count(1024, 1024), 2)

    def test_arbitrary_regions_tile_landscape_and_portrait_without_overlap(self):
        for width, height in [(4096, 2731), (1701, 2560), (6001, 5999)]:
            for count in (2, 4, 6, 7, 8, 11, 17):
                with self.subTest(width=width, height=height, count=count):
                    rectangles = blocks(width, height, count)
                    self.assertEqual(len(rectangles), count)
                    self.assertEqual(sum(w * h for _, _, w, h in rectangles), width * height)
                    for i, (x, y, w, h) in enumerate(rectangles):
                        self.assertTrue(0 <= x < x + w <= width and 0 <= y < y + h <= height)
                        for xx, yy, ww, hh in rectangles[i + 1:]:
                            self.assertTrue(x + w <= xx or xx + ww <= x or y + h <= yy or yy + hh <= y)
                    for x, y, w, h in crop_boxes(width, height, count):
                        self.assertTrue(w <= 384 and h <= 384 and x + w <= width and y + h <= height)

    def test_full_image_and_narrow_image_crops(self):
        self.assertEqual(crop_boxes(400, 300, 1), [(0, 0, 400, 300)])
        for x, y, w, h in crop_boxes(150, 10000, 2):
            self.assertEqual(w, 150)
            self.assertEqual(h, 384)


class ExperimentTests(unittest.TestCase):
    def test_reference_cases_are_shared_between_experiments(self):
        experiments = ["initial_quality", "optimization_step", "max_attempts", "time_budget"]
        specs = cases(CONFIG, ["jxl", "avif", "heif"], list(CONFIG["modes"]), experiments)
        self.assertEqual(len(specs), 216)
        self.assertEqual(len({fingerprint(s["settings"]) for s in specs}), 180)

    def test_each_sweep_changes_at_most_its_own_parameter(self):
        mapping = {"initial_quality": "initial", "optimization_step": "step", "max_attempts": "max_attempts", "time_budget": "budget_seconds"}
        specs = cases(CONFIG, ["jxl", "avif", "heif"], list(CONFIG["modes"]), list(mapping))
        for spec in specs:
            if spec["experiment"] == "baseline":
                continue
            settings = spec["settings"]
            baseline = base_settings(CONFIG, settings["codec"], settings["mode"]).__dict__
            changed = {key for key, value in settings.items() if value != baseline[key]}
            self.assertTrue(changed <= {mapping[spec["experiment"]]})

    def test_retained_original_does_not_inflate_compressed_quality(self):
        common = {"experiment": "initial_quality", "value": 1, "codec": "jxl", "mode": "quality", "size_group": "small",
                  "converged": True, "search_quality_reached": True, "final_quality_reached": True,
                  "final_quality_rejected": False, "attempt_count": 3, "total_seconds": 1, "budget_exceeded": False,
                  "status": "ok", "primary_candidate_ssimulacra2": 80}
        first = {**common, "image": "a", "input_bytes": 100, "output_bytes": 50, "gain_bytes": 50,
                 "gain_percent": 50, "selected_original": False, "output_ssimulacra2": 80}
        second = {**common, "image": "b", "input_bytes": 900, "output_bytes": 900, "gain_bytes": 0,
                  "gain_percent": 0, "selected_original": True, "output_ssimulacra2": 100}
        summary = next(r for r in summaries([first, second]) if r["size_group"] == "all")
        self.assertEqual(summary["compressed_mean_ssimulacra2"], 80)
        self.assertEqual(summary["weighted_gain_percent"], 5)
        self.assertEqual(summary["mean_gain_percent"], 25)


@unittest.skipUnless(os.environ.get("PIXSEEK_NATIVE_TESTS") == "1", "Set PIXSEEK_NATIVE_TESTS=1 for native round-trips")
class NativeRoundTripTests(unittest.TestCase):
    def test_jpeg_reconstruction_is_byte_exact_and_not_counted_as_an_attempt(self):
        tools = Tools()
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            source = work / "input.jpg"
            tools.magick(["-size", "512x512", "plasma:fractal", "-seed", "42", "-depth", "8", "-quality", "95", source])
            settings = replace(base_settings(CONFIG, "jxl", "perceptual_lossless"), max_attempts=1)
            result = run_image(source, settings, tools, work / "run")
            self.assertEqual(result["status"], "ok", result["errors"])
            self.assertTrue(result["jpeg_lossless_verified"])
            self.assertEqual(result["attempt_count"], 1)
            self.assertEqual(len(result["candidates"]), 2)

    def test_alpha_is_checked_after_all_three_codecs(self):
        tools = Tools()
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            source = work / "alpha.png"
            tools.magick(["-size", "256x256", "gradient:red-blue", "(", "-size", "256x256", "gradient:black-white", ")",
                          "-alpha", "off", "-compose", "CopyOpacity", "-composite", "-depth", "8", source])
            for codec in ("jxl", "avif", "heif"):
                settings = replace(base_settings(CONFIG, codec, "quality"), max_attempts=1)
                result = run_image(source, settings, tools, work / codec)
                self.assertEqual(result["status"], "ok", result["errors"])
                self.assertEqual(len(result["candidates"]), 1)
                self.assertNotIn("alpha_changed", result["candidates"][0]["technical_issues"])
                self.assertEqual(len(result["attempts"][0]["region_scores"][0]["background_scores"]), 2)

    def test_16_bit_is_preserved_in_jxl_and_refused_for_8_bit_paths(self):
        tools = Tools()
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            source = work / "16bit.png"
            tools.magick(["-size", "257x257", "gradient:red-blue", "-depth", "16", "-define", "png:bit-depth=16", source])
            for codec in ("jxl", "avif", "heif"):
                settings = replace(base_settings(CONFIG, codec, "quality"), max_attempts=1)
                result = run_image(source, settings, tools, work / codec)
                if codec == "jxl":
                    self.assertEqual(result["status"], "ok", result["errors"])
                    self.assertNotIn("bit_depth_changed", result["candidates"][0]["technical_issues"])
                else:
                    self.assertEqual(result["status"], "unsupported")
                    self.assertEqual(result["stop_reason"], "unsupported_bit_depth")

    def test_animated_input_is_not_silently_truncated(self):
        tools = Tools()
        with tempfile.TemporaryDirectory() as temporary:
            work = Path(temporary)
            source = work / "two-pages.tiff"
            tools.magick(["-size", "32x32", "xc:red", "xc:blue", source])
            settings = base_settings(CONFIG, "jxl", "quality")
            result = run_image(source, settings, tools, work / "run")
            self.assertEqual(result["status"], "unsupported")
            self.assertEqual(result["stop_reason"], "animated_or_multipage")


if __name__ == "__main__":
    unittest.main(verbosity=2)
