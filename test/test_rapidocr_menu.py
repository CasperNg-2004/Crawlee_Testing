import importlib.util
import unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "src" / "rapidocr-menu.py"
spec = importlib.util.spec_from_file_location("rapidocr_menu", SOURCE)
rapidocr_menu = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rapidocr_menu)


def box(x1, y1, x2, y2):
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


class RapidOcrMenuTests(unittest.TestCase):
    def test_tall_boxes_mark_a_sideways_page(self):
        self.assertTrue(rapidocr_menu.is_tall(box(0, 0, 24, 118)))
        self.assertFalse(rapidocr_menu.is_tall(box(0, 0, 118, 24)))

    def test_read_score_penalizes_flipped_lines(self):
        read = [(box(0, 0, 10, 2), "Latte", 0.99), (box(0, 5, 10, 7), "RM 12", 0.95)]
        self.assertEqual(rapidocr_menu.read_score(read, 0), 2)
        self.assertEqual(rapidocr_menu.read_score(read, 2), 0)

    def test_normalize_matches_paddle_shape_and_finds_prices(self):
        raw = [
            (box(10, 50, 90, 60), "RM 12.90", 0.97),
            (box(10, 10, 90, 20), "Flat  White", 0.99),
        ]
        result = rapidocr_menu.normalize(Path("menu.jpg"), raw, 90, 1.5)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["pageRotation"], 90)
        self.assertEqual([line["text"] for line in result["lines"]], ["Flat White", "RM 12.90"])
        self.assertEqual(result["lines"][0]["box"], [10, 10, 90, 20])
        self.assertEqual(result["priceCandidates"][0]["priceValue"], 12.9)
        self.assertEqual(result["priceCandidates"][0]["lineIndex"], 1)

    def test_empty_read_is_none_not_failed(self):
        result = rapidocr_menu.normalize(Path("blank.jpg"), [], 0, 0.2)
        self.assertEqual(result["status"], "none")
        self.assertIsNone(result["text"])


if __name__ == "__main__":
    unittest.main()
