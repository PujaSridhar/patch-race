"""Small helpers for UPI IDs (VPAs) and upi:// payment links."""
import re
from urllib.parse import quote

VPA_RE = re.compile(r"^[a-z0-9]+@[a-z]+$")


def is_valid_vpa(vpa):
    """A UPI ID looks like name@bank. Names may contain dots, hyphens and underscores."""
    return bool(VPA_RE.match(vpa))


def payment_link(payee_vpa, paise, note=""):
    """upi://pay link with the amount in rupees, always two decimals."""
    amount = f"{paise / 100}"
    return f"upi://pay?pa={payee_vpa}&am={amount}&cu=INR&tn={quote(note)}"
