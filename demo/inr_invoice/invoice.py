"""Tiny invoicing helpers for Indian small businesses.

This file ships with real bugs on purpose: it is the demo project that
Patch Race fixes on stage. Run `python -m unittest` in this folder to see them.
"""
from decimal import Decimal, ROUND_HALF_UP

GST_RATES = {
    "standard": Decimal("18"),
    "reduced": Decimal("5"),
    "essential": Decimal("0"),
}


def format_inr(amount):
    """Format a number as Indian rupees.

    Indian grouping keeps the last three digits together and then groups
    by two: 1234567.5 -> '₹12,34,567.50'. Negative amounts put the sign
    before the symbol: -2500 -> '-₹2,500.00'.
    """
    amount = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    whole, frac = f"{amount:.2f}".split(".")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return "₹" + ",".join(groups) + "." + frac


def line_total(qty, unit_price, category="standard"):
    """Price of one invoice line including GST, rounded to paise."""
    base = Decimal(str(qty)) * Decimal(str(unit_price))
    tax = base * GST_RATES[category] / 100
    return (base + tax).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def build_invoice(lines):
    """Return printable invoice text for (description, qty, unit_price, category) lines."""
    rows = []
    total = Decimal("0")
    for description, qty, unit_price, category in lines:
        amount = line_total(qty, unit_price, category)
        total += amount
        rows.append(f"{description:<20} {format_inr(amount):>16}")
    rows.append("-" * 37)
    rows.append(f"{'TOTAL':<20} {format_inr(total):>16}")
    return "\n".join(rows)
