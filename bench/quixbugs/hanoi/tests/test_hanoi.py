import copy
import unittest

from hanoi import hanoi

CASES = [[[0, 1, 3], []], [[1, 1, 3], [[1, 3]]], [[2, 1, 3], [[1, 2], [1, 3], [2, 3]]], [[3, 1, 3], [[1, 3], [1, 2], [3, 2], [1, 3], [2, 1], [2, 3], [1, 3]]], [[4, 1, 3], [[1, 2], [1, 3], [2, 3], [1, 2], [3, 1], [3, 2], [1, 2], [1, 3], [2, 3], [2, 1], [3, 1], [2, 3], [1, 2], [1, 3], [2, 3]]], [[2, 1, 2], [[1, 3], [1, 2], [3, 2]]], [[2, 1, 1], [[1, 2], [1, 1], [2, 1]]], [[2, 3, 1], [[3, 2], [3, 1], [2, 1]]]]


class HanoiTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = hanoi(*copy.deepcopy(args))
                self.assertEqual([list(m) for m in got], expected)


if __name__ == "__main__":
    unittest.main()
