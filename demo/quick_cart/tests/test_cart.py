import unittest

from cart import apply_discount, cart_total


class CartTest(unittest.TestCase):
    def test_discount(self):
        self.assertEqual(apply_discount(200, 10), 180.0)
        self.assertEqual(apply_discount(99.99, 0), 99.99)

    def test_cart_total(self):
        self.assertEqual(cart_total([(50, 2), (25, 4)], percent=20), 160.0)
        self.assertEqual(cart_total([(10, 3)]), 30.0)


if __name__ == "__main__":
    unittest.main()
