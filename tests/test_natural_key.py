import unittest

from psytags.albumorder import natural_key
from psytags.numbering import _split


class NaturalKeyTests(unittest.TestCase):
    def test_superscript_digit_is_text(self):
        # "¹" counts as a digit for str.isdigit() but int() cannot read it
        self.assertEqual(natural_key("Album 7¹"),
                         [(1, 0, "album "), (0, 7, ""), (1, 0, "¹")])

    def test_superscript_names_sort_without_error(self):
        names = ["Band - 7²", "Band - 7¹", "Band - 10", "Band - 2"]
        ordered = sorted(names, key=natural_key)
        self.assertEqual(ordered[0], "Band - 2")
        self.assertEqual(ordered[-1], "Band - 10")

    def test_numbers_still_sort_naturally(self):
        self.assertLess(natural_key("Track 2"), natural_key("Track 10"))

    def test_other_decimal_scripts_count_as_numbers(self):
        self.assertEqual(natural_key("٣"), [(0, 3, "")])


class TrackNumberTests(unittest.TestCase):
    def test_superscript_track_number_is_no_number(self):
        self.assertIsNone(_split("\u00b9"))
        self.assertEqual(_split("3/\u00b9"), (3, 0))


if __name__ == "__main__":
    unittest.main()
