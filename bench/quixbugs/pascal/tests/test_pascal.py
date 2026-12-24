import copy
import unittest

from pascal import pascal

CASES = [[[1], [[1]]], [[2], [[1], [1, 1]]], [[3], [[1], [1, 1], [1, 2, 1]]], [[4], [[1], [1, 1], [1, 2, 1], [1, 3, 3, 1]]], [[5], [[1], [1, 1], [1, 2, 1], [1, 3, 3, 1], [1, 4, 6, 4, 1]]]]


class PascalTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = pascal(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
