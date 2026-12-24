import copy
import unittest

from kheapsort import kheapsort

CASES = [[[[1, 2, 3, 4, 5], 0], [1, 2, 3, 4, 5]], [[[3, 2, 1, 5, 4], 2], [1, 2, 3, 4, 5]], [[[5, 4, 3, 2, 1], 4], [1, 2, 3, 4, 5]], [[[3, 12, 5, 1, 6], 3], [1, 3, 5, 6, 12]]]


class KheapsortTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = list(kheapsort(*copy.deepcopy(args)))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
