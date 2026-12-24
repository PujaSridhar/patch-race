import copy
import unittest

from possible_change import possible_change

CASES = [[[[1, 4, 2], -7], 0], [[[1, 5, 10, 25], 11], 4], [[[1, 5, 10, 25], 75], 121], [[[1, 5, 10, 25], 34], 18], [[[1, 5, 10], 34], 16], [[[1, 5, 10, 25], 140], 568], [[[1, 5, 10, 25, 50], 140], 786], [[[1, 5, 10, 25, 50, 100], 140], 817], [[[1, 3, 7, 42, 78], 140], 981], [[[3, 7, 42, 78], 140], 20]]


class PossibleChangeTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = possible_change(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
