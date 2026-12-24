import copy
import unittest

from gcd import gcd

CASES = [[[17, 0], 17], [[13, 13], 13], [[37, 600], 1], [[20, 100], 20], [[624129, 2061517], 18913], [[3, 12], 3]]


class GcdTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = gcd(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
