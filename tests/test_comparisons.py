"""Tests of the rules that pair answers in the comparisons of the corrector and of the 2x2 (runs/), and of the check
that keeps analysis.py from pooling a model's answers with and without the figures. The run scripts are loaded from
their files, since their names start with a date."""
import csv
import importlib.util
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import analysis  # noqa: E402


def load(script: str, name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "runs" / f"{script}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MODEL, RUN = "fake/a", 1


def key(part: str) -> tuple:
    return (MODEL, RUN, "exam", part)


class CorrectorPairs(unittest.TestCase):
    """runs/2026-12-09_correct_compare.py pair(): each corrected answer with the answer it corrects."""

    @classmethod
    def setUpClass(cls):
        cls.compare = load("2026-12-09_correct_compare", "correct_compare_under_test")

    def test_the_rules(self):
        parts = [("exam", p) for p in ("graded", "handed in", "no correction", "proposal ungraded",
                                       "correction ungraded", "never answered")]
        answered_before = {key(p) for p in ("graded", "handed in", "no correction", "proposal ungraded",
                                            "correction ungraded")}
        points_before = {key(p): 1.0 for p in ("graded", "handed in", "no correction", "correction ungraded")}
        text_before = {k: "proposal" for k in answered_before}
        answered_after = {key(p) for p in ("graded", "handed in", "proposal ungraded", "correction ungraded")}
        points_after = {key("graded"): 2.0, key("handed in"): 5.0, key("proposal ungraded"): 2.0}
        text_after = {key("graded"): "correction", key("handed in"): "proposal",
                      key("proposal ungraded"): "correction", key("correction ungraded"): "correction"}
        pairs, rules = self.compare.pair((points_before, answered_before, text_before),
                                         (points_after, answered_after, text_after), [MODEL], [RUN], parts)
        self.assertEqual(pairs, {key("graded"): (1.0, 2.0),
                                 key("handed in"): (1.0, 1.0),  # the proposal keeps its grade
                                 key("no correction"): (1.0, 1.0),  # the proposal's grade
                                 key("never answered"): (0.0, 0.0)})  # a missing answer counts 0
        self.assertEqual(rules, Counter({"proposal handed in: its grade kept": 1, "no correction: proposal's grade": 1,
                                         "left out: proposal not graded": 1, "left out: correction not graded": 1}))


class TwoByTwoPoints(unittest.TestCase):
    """runs/2026-12-10_2x2.py answer_points(): the four arms on the same answers."""

    @classmethod
    def setUpClass(cls):
        cls.module = load("2026-12-10_2x2", "two_by_two_under_test")

    def test_the_rules(self):
        parts = {("exam", p): {} for p in ("graded", "handed in", "no correction", "ungraded", "never answered")}
        everywhere = {key(p) for p in ("graded", "handed in", "ungraded")}
        arms = {  # (points, answered, text) of each arm, as compare.read_arm gives them
            "bare+continue": ({key("graded"): 1.0, key("handed in"): 1.0, key("no correction"): 1.0},
                              everywhere | {key("no correction")}, {}),
            "bare+continue+rag-courses": ({key("graded"): 2.0, key("handed in"): 2.0, key("no correction"): 2.0},
                                          everywhere | {key("no correction")}, {}),
            "correct+continue": ({key("graded"): 3.0, key("handed in"): 9.0}, everywhere,
                                 {key("graded"): "correction", key("handed in"): "proposal"}),
            "correct+continue+rag-courses": ({key("graded"): 4.0, key("handed in"): 4.0}, everywhere,
                                             {key("graded"): "correction", key("handed in"): "correction"}),
        }
        arms["bare+continue"][2][key("handed in")] = "proposal"  # the proposal the corrector handed in unchanged
        compare = self.module.compare
        with mock.patch.object(compare, "read_arm", side_effect=lambda folder, name: arms[name]), \
                mock.patch.object(compare, "report_folder", return_value=Path("unused")), \
                mock.patch.object(self.module, "Report", return_value=SimpleNamespace(parts=parts)):
            points, left, _ = self.module.answer_points()
        mine = {k[3]: row for k, row in points.items() if k[:2] == (MODEL, RUN)}
        self.assertEqual(mine["graded"], {"continue": 1.0, "rag": 2.0, "correct": 3.0, "rag_correct": 4.0})
        self.assertEqual(mine["handed in"]["correct"], 1.0)  # the proposal's grade, not the 9.0 of the correction
        self.assertEqual(mine["no correction"]["correct"], 1.0)
        self.assertEqual(mine["never answered"], dict.fromkeys(("continue", "rag", "correct", "rag_correct"), 0.0))
        self.assertNotIn("ungraded", mine)  # left out of all four arms
        self.assertEqual(left["left out of all arms: an answer without a grade"], 1)


class PooledFigures(unittest.TestCase):
    """analysis.Report stops when one model answered both with and without the figures."""

    def test_a_model_with_and_without_figures_stops_the_charts(self):
        columns = ["grader_model", "grader_images", "solver_model", "solver_images", "run", "exam_id", "item_id",
                   "problem", "answer_type", "figures", "points", "max_points", "answer_chars", "stale"]
        with tempfile.TemporaryDirectory() as tmp:
            with (Path(tmp) / "items.csv").open("w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=columns)
                writer.writeheader()
                for images in ("True", "False"):
                    writer.writerow({"grader_model": "fake/grader", "grader_images": "True", "solver_model": MODEL,
                                     "solver_images": images, "run": "1", "exam_id": "exam", "item_id": "1.a",
                                     "problem": "1", "answer_type": "derivation", "figures": "0", "points": "1",
                                     "max_points": "2", "answer_chars": "10", "stale": ""})
            with self.assertRaises(SystemExit) as stop:
                analysis.Report(Path(tmp))
        self.assertIn("with and without the figures", str(stop.exception))


if __name__ == "__main__":
    unittest.main()
