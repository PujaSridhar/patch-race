import copy
import unittest

from is_valid_parenthesization import is_valid_parenthesization

CASES = [[['((()()))()'], True], [[')()('], False], [['(('], False]]


class IsValidParenthesizationTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = is_valid_parenthesization(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
