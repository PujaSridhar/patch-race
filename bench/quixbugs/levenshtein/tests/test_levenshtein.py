import copy
import unittest

from levenshtein import levenshtein

CASES = [[['electron', 'neutron'], 3], [['kitten', 'sitting'], 3], [['rosettacode', 'raisethysword'], 8], [['abcdefg', 'gabcdef'], 2], [['', ''], 0], [['hello', 'olleh'], 4]]


class LevenshteinTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = levenshtein(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
