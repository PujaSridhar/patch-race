import copy
import unittest

from lcs_length import lcs_length

CASES = [[['witch', 'sandwich'], 2], [['meow', 'homeowner'], 4], [['fun', ''], 0], [['fun', 'function'], 3], [['cyborg', 'cyber'], 3], [['physics', 'physics'], 7], [['space age', 'pace a'], 6], [['flippy', 'floppy'], 3], [['acbdegcedbg', 'begcfeubk'], 3]]


class LcsLengthTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = lcs_length(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
