"""A tiny shopping cart. Ships with one real bug: the easiest demo, for small local models."""


def apply_discount(price, percent):
    """Price after a percentage discount, rounded to 2 decimals: apply_discount(200, 10) -> 180.0"""
    return round(price * percent / 100, 2)


def cart_total(items, percent=0):
    """Sum of (price, qty) pairs, then the discount on the whole cart."""
    subtotal = sum(price * qty for price, qty in items)
    return apply_discount(subtotal, percent)
