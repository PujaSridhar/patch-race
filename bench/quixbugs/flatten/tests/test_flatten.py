import copy
import unittest

from flatten import flatten

CASES = [[[[[1, [], [2, 3]], [[4]], 5]], [1, 2, 3, 4, 5]], [[[[], [], [], [], []]], []], [[[[], [], 1, [], 1, [], []]], [1, 1]], [[[1, 2, 3, [[4]]]], [1, 2, 3, 4]], [[[1, 4, 6]], [1, 4, 6]], [[['moe', 'curly', 'larry']], ['moe', 'curly', 'larry']], [[['a', 'b', ['c'], ['d'], [['e']]]], ['a', 'b', 'c', 'd', 'e']]]


class FlattenTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = list(flatten(*copy.deepcopy(args)))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
