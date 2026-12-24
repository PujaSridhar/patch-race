import copy
import unittest

from sieve import sieve

CASES = [[[1], []], [[2], [2]], [[4], [2, 3]], [[7], [2, 3, 5, 7]], [[20], [2, 3, 5, 7, 11, 13, 17, 19]], [[50], [2, 3, 5, 7, 11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47]]]


class SieveTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = sieve(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
