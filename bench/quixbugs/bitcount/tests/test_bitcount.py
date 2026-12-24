import copy
import unittest

from bitcount import bitcount

CASES = [[[127], 7], [[128], 1], [[3005], 9], [[13], 3], [[14], 3], [[27], 4], [[834], 4], [[254], 7], [[256], 1]]


class BitcountTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = bitcount(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
