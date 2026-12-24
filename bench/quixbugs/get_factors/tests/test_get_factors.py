import copy
import unittest

from get_factors import get_factors

CASES = [[[1], []], [[100], [2, 2, 5, 5]], [[101], [101]], [[104], [2, 2, 2, 13]], [[2], [2]], [[3], [3]], [[17], [17]], [[63], [3, 3, 7]], [[74], [2, 37]], [[73], [73]], [[9837], [3, 3, 1093]]]


class GetFactorsTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = get_factors(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
