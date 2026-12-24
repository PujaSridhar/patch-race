import copy
import unittest

from next_palindrome import next_palindrome

CASES = [[[[1, 4, 9, 4, 1]], [1, 5, 0, 5, 1]], [[[1, 3, 1]], [1, 4, 1]], [[[4, 7, 2, 5, 5, 2, 7, 4]], [4, 7, 2, 6, 6, 2, 7, 4]], [[[4, 7, 2, 5, 2, 7, 4]], [4, 7, 2, 6, 2, 7, 4]], [[[9, 9, 9]], [1, 0, 0, 1]]]


class NextPalindromeTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = next_palindrome(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
