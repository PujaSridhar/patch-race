import copy
import unittest

from kth import kth

CASES = [[[[1, 2, 3, 4, 5, 6, 7], 4], 5], [[[3, 6, 7, 1, 6, 3, 8, 9], 5], 7], [[[3, 6, 7, 1, 6, 3, 8, 9], 2], 3], [[[2, 6, 8, 3, 5, 7], 0], 2], [[[34, 25, 7, 1, 9], 4], 34], [[[45, 2, 6, 8, 42, 90, 322], 1], 6], [[[45, 2, 6, 8, 42, 90, 322], 6], 322]]


class KthTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = kth(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
