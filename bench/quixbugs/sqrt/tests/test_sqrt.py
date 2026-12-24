import copy
import unittest

from sqrt import sqrt

CASES = [[[2, 0.01], 1.4166666666666665], [[2, 0.5], 1.5], [[2, 0.3], 1.5], [[4, 0.2], 2], [[27, 0.01], 5.196164639727311], [[33, 0.05], 5.744627526262464], [[170, 0.03], 13.038404876679632]]


class SqrtTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = sqrt(*copy.deepcopy(args))
                self.assertAlmostEqual(got, expected, delta=args[-1])


if __name__ == "__main__":
    unittest.main()
