import unittest

from split import requests_for, split_equally, to_paise
from upi import is_valid_vpa, payment_link


class SplitTest(unittest.TestCase):
    def test_to_paise_is_exact(self):
        self.assertEqual(to_paise("19.99"), 1999)
        self.assertEqual(to_paise("0.29"), 29)

    def test_shares_add_up(self):
        shares = split_equally("100.00", ["asha", "ravi", "meera"])
        self.assertEqual(sum(shares.values()), 10000)
        self.assertEqual(shares, {"asha": 3334, "ravi": 3333, "meera": 3333})


class UPITest(unittest.TestCase):
    def test_vpa_formats(self):
        self.assertTrue(is_valid_vpa("puja.s@okaxis"))
        self.assertTrue(is_valid_vpa("ravi_99@ybl"))
        self.assertTrue(is_valid_vpa("meera-k@oksbi"))
        self.assertFalse(is_valid_vpa("no-at-sign"))

    def test_link_has_two_decimals(self):
        self.assertIn("am=50.00", payment_link("puja@okaxis", 5000))
        self.assertIn("am=33.34", payment_link("puja@okaxis", 3334))

    def test_requests(self):
        links = requests_for("100.00", "puja.s@okaxis", ["puja.s@okaxis", "ravi_99@ybl", "meera-k@oksbi"])
        self.assertEqual(sorted(links), ["meera-k@oksbi", "ravi_99@ybl"])
        self.assertIn("am=33.33", links["ravi_99@ybl"])


if __name__ == "__main__":
    unittest.main()
