"""Trusted, immutable regression suite; candidate code alone changes."""
import unittest
import checkout as c

class CheckoutTests(unittest.TestCase):
    def test_duplicate_coupon(self):
        with self.assertRaisesRegex(ValueError, "coupon already used"):
            c.apply_coupon({"coupons": ["SAVE10"]}, "SAVE10")

    def test_coupon_added(self):
        self.assertEqual(c.apply_coupon({"coupons": []}, "SAVE10")["coupons"], ["SAVE10"])

    def test_shipping_boundary(self):
        self.assertEqual(c.shipping(5000, "local"), 0)

    def test_international_shipping(self):
        self.assertEqual(c.shipping(9000, "international"), 1299)

    def test_over_refund(self):
        with self.assertRaises(ValueError):
            c.refund(501, 500)

    def test_valid_refund(self):
        self.assertEqual(c.refund(100, 500), 400)

    def test_loyalty_rounding(self):
        self.assertEqual(c.loyalty(10, 199), 11)

    def test_total_floor(self):
        self.assertEqual(c.order_total(1000, 1200), 0)

    def test_cart_count(self):
        self.assertEqual(c.cart_count([{"quantity": 2}, {"quantity": 3}]), 5)

    def test_email_normalization(self):
        self.assertEqual(c.normalize_email(" A@EXAMPLE.ORG "), "a@example.org")

    def test_tax_rounding(self):
        self.assertEqual(c.tax(199), 15)

if __name__ == "__main__":
    unittest.main()
