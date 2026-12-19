import unittest

from invoice import build_invoice, format_inr, line_total


class FormatINRTest(unittest.TestCase):
    def test_small_amounts(self):
        self.assertEqual(format_inr(999), "₹999.00")
        self.assertEqual(format_inr(1500), "₹1,500.00")

    def test_lakh(self):
        self.assertEqual(format_inr(100000), "₹1,00,000.00")

    def test_crore(self):
        self.assertEqual(format_inr(12345678.9), "₹1,23,45,678.90")

    def test_negative(self):
        self.assertEqual(format_inr(-250000), "-₹2,50,000.00")

    def test_rounding(self):
        self.assertEqual(format_inr(0.125), "₹0.13")


class InvoiceTest(unittest.TestCase):
    def test_line_total_includes_gst(self):
        self.assertEqual(str(line_total(2, 500, "standard")), "1180.00")

    def test_invoice_total(self):
        text = build_invoice([
            ("Laptop", 1, 85000, "standard"),
            ("Rice 25kg", 4, 1250, "essential"),
        ])
        self.assertIn("₹1,05,300.00", text)


if __name__ == "__main__":
    unittest.main()
