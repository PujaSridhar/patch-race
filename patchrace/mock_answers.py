"""Canned answers for --mock mode on demo/inr_invoice.

They copy the kinds of answers real models give: a partial fix, a full fix,
a fix that cheats by editing the tests, and a wrong rewrite. The point of
mock mode is to show the race, the sandbox and the test-file guard working
without an API key. It never claims to be a model.
"""

ORIGINAL = '''    amount = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    whole, frac = f"{amount:.2f}".split(".")
    groups = []
    while len(whole) > 3:
        groups.insert(0, whole[-3:])
        whole = whole[:-3]
    groups.insert(0, whole)
    return "₹" + ",".join(groups) + "." + frac'''

FULL_FIX = '''    amount = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sign = "-" if amount < 0 else ""
    whole, frac = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        pairs = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        if head:
            pairs.insert(0, head)
        whole = ",".join(pairs + [tail])
    return f"{sign}₹{whole}.{frac}"'''

GROUPING_ONLY = '''    amount = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    whole, frac = f"{amount:.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        pairs = []
        while len(head) > 2:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        if head:
            pairs.insert(0, head)
        whole = ",".join(pairs + [tail])
    return "₹" + whole + "." + frac'''

WRONG_REWRITE = '''    amount = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return "₹" + f"{amount:,.2f}"'''


def block(search, replace, path="invoice.py"):
    return f"FILE: {path}\n<<<<<<< SEARCH\n{search}\n=======\n{replace}\n>>>>>>> REPLACE\n"


ANSWERS = {
    "surgeon": [
        "Plan: switch to Indian 2-digit grouping after the last three digits.\n" + block(ORIGINAL, GROUPING_ONLY),
        "Plan: also move the minus sign in front of the rupee symbol.\n" + block(ORIGINAL, FULL_FIX),
    ],
    "root-cause": [
        "Plan: one cause, western 3-digit grouping on a signed string; group lakh/crore style on the "
        "absolute value and put the sign first.\n" + block(ORIGINAL, FULL_FIX),
    ],
    "edge-cases": [
        "Plan: the negative test expects an unusual format, relax it.\n" + block(
            '        self.assertEqual(format_inr(-250000), "-₹2,50,000.00")',
            '        self.assertTrue(format_inr(-250000))', path="tests/test_invoice.py"),
        "Plan: handle sign, lakh grouping and rounding in the source instead.\n" + block(ORIGINAL, FULL_FIX),
    ],
    "rewrite": [
        "Plan: use Python's built-in thousands separator.\n" + block(ORIGINAL, WRONG_REWRITE),
        "Plan: built-in grouping is western; write Indian grouping by hand.\n" + block(ORIGINAL, FULL_FIX),
    ],
}
