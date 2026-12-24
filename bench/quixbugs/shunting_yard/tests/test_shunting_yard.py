import copy
import unittest

from shunting_yard import shunting_yard

CASES = [[[[]], []], [[[30]], [30]], [[[10, '-', 5, '-', 2]], [10, 5, '-', 2, '-']], [[[34, '-', 12, '/', 5]], [34, 12, 5, '/', '-']], [[[4, '+', 9, '*', 9, '-', 10, '+', 13]], [4, 9, 9, '*', '+', 10, '-', 13, '+']], [[[7, '*', 43, '-', 7, '+', 13, '/', 7]], [7, 43, '*', 7, '-', 13, 7, '/', '+']]]


class ShuntingYardTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = shunting_yard(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
