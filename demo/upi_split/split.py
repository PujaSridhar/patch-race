"""Split a shared bill between friends and build UPI payment requests.

Amounts are handled in paise (integers) so nothing is lost to rounding.
Like the other demo, this file ships with real bugs for Patch Race to fix.
"""
from upi import is_valid_vpa, payment_link


def to_paise(rupees):
    return int(float(rupees) * 100)


def split_equally(total_rupees, people):
    """Split a bill so the shares add up exactly to the total.

    Any paise left over go one each to the first people in the list.
    """
    total = to_paise(total_rupees)
    share = total // len(people)
    return {person: share for person in people}


def requests_for(total_rupees, payer_vpa, people):
    """UPI collect links for everyone except the payer, in paise-exact amounts."""
    if not is_valid_vpa(payer_vpa):
        raise ValueError(f"not a valid UPI ID: {payer_vpa}")
    shares = split_equally(total_rupees, people)
    links = {}
    for person, paise in shares.items():
        if person == payer_vpa:
            continue
        links[person] = payment_link(payer_vpa, paise, note="Dinner split")
    return links
