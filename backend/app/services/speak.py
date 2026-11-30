"""Spoken text templates in Hinglish and English."""

from __future__ import annotations

from app.schemas import PreviewLine
from app.services.billing import clean_qty, paise_to_rupees

_UNIT_SPOKEN = {
    "kg": "kilo",
    "l": "litre",
    "g": "gram",
    "ml": "ml",
    "packet": "packet",
    "piece": "piece",
    "dozen": "dozen",
}


def format_unit_word(unit: str) -> str:
    """Convert canonical unit code to spoken word."""
    return _UNIT_SPOKEN.get(unit, unit)


def format_lines_speech(lines: list[PreviewLine]) -> str:
    """Format preview lines as '2 kilo Chawal, 1 litre Tel'."""
    parts: list[str] = []
    for line in lines:
        qty_str = str(clean_qty(line.qty))
        unit_word = format_unit_word(line.unit)
        parts.append(f"{qty_str} {unit_word} {line.item}")
    return ", ".join(parts)


def speak_bill_preview(
    lines: list[PreviewLine],
    total_paise: int,
    payment_type: str,
    customer_name: str | None,
    is_new_customer: bool,
    lang: str = "hinglish",
) -> str:
    """Generate spoken preview sentence for a bill."""
    lines_str = format_lines_speech(lines)
    total_str = str(paise_to_rupees(total_paise))
    prefix = (
        ("New customer. " if lang == "en" else "Naya customer. ")
        if is_new_customer and customer_name
        else ""
    )

    if lang == "en":
        if customer_name:
            body = f"{lines_str} for {customer_name}. Total {total_str} rupees, {payment_type}. Is that right?"
        else:
            body = f"{lines_str}. Total {total_str} rupees, cash. Is that right?"
    else:
        pay_word = "udhaar" if payment_type == "credit" else "cash"
        if customer_name:
            body = f"{customer_name} ko {lines_str}. Total {total_str} rupaye, {pay_word}. Sahi hai?"
        else:
            body = f"{lines_str}. Total {total_str} rupaye, cash. Sahi hai?"

    return f"{prefix}{body}"


def speak_credit_preview(
    customer_name: str,
    amount_paise: int,
    is_new_customer: bool,
    lang: str = "hinglish",
) -> str:
    """Generate spoken preview sentence for a flat credit entry."""
    amount_str = str(paise_to_rupees(amount_paise))
    prefix = (
        ("New customer. " if lang == "en" else "Naya customer. ")
        if is_new_customer
        else ""
    )
    if lang == "en":
        body = f"{amount_str} rupees credit on {customer_name}'s account. Is that right?"
    else:
        body = f"{customer_name} ke khate mein {amount_str} rupaye udhaar. Sahi hai?"
    return f"{prefix}{body}"


def speak_payment_preview(
    customer_name: str,
    amount_paise: int,
    lang: str = "hinglish",
) -> str:
    """Generate spoken preview sentence for a payment entry."""
    amount_str = str(paise_to_rupees(amount_paise))
    if lang == "en":
        return f"Received {amount_str} rupees from {customer_name}. Is that right?"
    return f"{customer_name} se {amount_str} rupaye mile. Sahi hai?"


def speak_balance(
    customer_name: str,
    balance_paise: int,
    *,
    after_save: bool = False,
    lang: str = "hinglish",
) -> str:
    """Generate spoken balance sentence (positive owes, zero, or negative advance)."""
    if balance_paise == 0:
        if lang == "en":
            return f"{customer_name} owes nothing."
        return f"{customer_name} ka kuch baaki nahi hai."

    if balance_paise < 0:
        adv_str = str(paise_to_rupees(abs(balance_paise)))
        if lang == "en":
            return f"{customer_name} has {adv_str} rupees in advance."
        return f"{customer_name} ne {adv_str} rupaye advance diye hain."

    bal_str = str(paise_to_rupees(balance_paise))
    if lang == "en":
        verb = "now owes" if after_save else "owes"
        return f"{customer_name} {verb} {bal_str} rupees."
    if after_save:
        return f"{customer_name} ka baaki ab {bal_str} rupaye hai."
    return f"{customer_name} ka {bal_str} rupaye baaki hai."


def speak_confirmed(
    customer_name: str | None,
    balance_paise: int | None,
    lang: str = "hinglish",
) -> str:
    """Generate spoken confirmation saved message."""
    base = "Done, saved." if lang == "en" else "Theek hai, save ho gaya."
    if customer_name is not None and balance_paise is not None:
        bal_text = speak_balance(customer_name, balance_paise, after_save=True, lang=lang)
        return f"{base} {bal_text}"
    return base


def speak_cancelled(lang: str = "hinglish") -> str:
    """Generate spoken cancellation message."""
    return "Okay, cancelled." if lang == "en" else "Theek hai, cancel kar diya."


def speak_item_price_question(item_name: str, lang: str = "hinglish") -> str:
    """Ask for the price of an unknown catalog item."""
    if lang == "en":
        return f"What is the price of {item_name}?"
    return f"{item_name} ka rate kya hai?"


def speak_customer_missing(lang: str = "hinglish") -> str:
    """Ask which customer a credit bill belongs to."""
    if lang == "en":
        return "Whose account should I write this on?"
    return "Kiske khate mein likhna hai?"


def speak_customer_choice(options: list[str], lang: str = "hinglish") -> str:
    """Ask the user to disambiguate between matching customers."""
    if lang == "en":
        if len(options) == 2:
            return f"{options[0]} or {options[1]}?"
        return f"{', '.join(options[:-1])}, or {options[-1]}?"
    if len(options) == 2:
        return f"{options[0]} ya {options[1]}?"
    return f"{', '.join(options[:-1])}, ya {options[-1]}?"


def speak_summary(
    total_sales: int | float,
    credit_given: int | float,
    payments_received: int | float,
    top_item: str | None,
    lang: str = "hinglish",
) -> str:
    """Generate spoken daily summary sentence."""
    if lang == "en":
        base = (
            f"Today's sales are {total_sales} rupees. "
            f"Credit {credit_given}, payments {payments_received}."
        )
        if top_item:
            return f"{base} Top item: {top_item}."
        return base
    base = (
        f"Aaj ki bikri {total_sales} rupaye. "
        f"Udhaar {credit_given}, jama {payments_received}."
    )
    if top_item:
        return f"{base} Sabse zyada bika: {top_item}."
    return base


def speak_error(code: str, lang: str = "hinglish") -> str:
    """Generate spoken text for user-level error codes."""
    if code == "customer_not_found":
        return (
            "Customer not found."
            if lang == "en"
            else "Yeh customer khate mein nahi mila."
        )
    if code == "unclear_answer":
        return (
            "Sorry, I could not understand your answer. Please start again."
            if lang == "en"
            else "Jawab samajh nahi aaya, kripya dobara shuru karein."
        )
    if code == "pending_expired":
        return (
            "That entry has expired. Please say it again."
            if lang == "en"
            else "Woh entry purani ho gayi, dobara boliye."
        )
    return (
        "Sorry, I did not understand. Please say it again."
        if lang == "en"
        else "Samajh nahi aaya, dobara boliye."
    )
