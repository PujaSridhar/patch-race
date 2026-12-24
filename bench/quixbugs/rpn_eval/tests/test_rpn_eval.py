import copy
import unittest

from rpn_eval import rpn_eval

CASES = [[[[3.0, 5.0, '+', 2.0, '/']], 4.0], [[[2.0, 2.0, '+']], 4.0], [[[7.0, 4.0, '+', 3.0, '-']], 8.0], [[[1.0, 2.0, '*', 3.0, 4.0, '*', '+']], 14.0], [[[5.0, 9.0, 2.0, '*', '+']], 23.0], [[[5.0, 1.0, 2.0, '+', 4.0, '*', '+', 3.0, '-']], 14.0]]


class RpnEvalTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = rpn_eval(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
