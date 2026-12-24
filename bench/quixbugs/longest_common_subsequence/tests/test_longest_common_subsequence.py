import copy
import unittest

from longest_common_subsequence import longest_common_subsequence

CASES = [[['headache', 'pentadactyl'], 'eadac'], [['daenarys', 'targaryen'], 'aary'], [['XMJYAUZ', 'MZJAWXU'], 'MJAU'], [['thisisatest', 'testing123testing'], 'tsitest'], [['1234', '1224533324'], '1234'], [['abcbdab', 'bdcaba'], 'bcba'], [['TATAGC', 'TAGCAG'], 'TAAG'], [['ABCBDAB', 'BDCABA'], 'BCBA'], [['ABCD', 'XBCYDQ'], 'BCD'], [['acbdegcedbg', 'begcfeubk'], 'begceb']]


class LongestCommonSubsequenceTest(unittest.TestCase):
    def test_cases(self):
        for i, (args, expected) in enumerate(CASES):
            with self.subTest(case=i, args=args):
                got = longest_common_subsequence(*copy.deepcopy(args))
                self.assertEqual(got, expected)


if __name__ == "__main__":
    unittest.main()
