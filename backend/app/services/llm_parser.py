"""LLM parser supporting Google Gemini (primary) and Anthropic Claude (fallback)."""

from __future__ import annotations

import json
import re
from typing import Sequence

from app.config import Settings
from app.models import CatalogItem, Customer
from app.schemas import ParsedIntent

SYSTEM_PROMPT = (
    "You convert a shopkeeper's spoken sentence (Hindi, Hinglish or English, Roman or Devanagari) "
    "into one JSON object matching the given schema. Output JSON only, no prose, no code fences. "
    "The transcript comes from browser speech-to-text and may contain phonetic/homophone or "
    "transliteration errors (e.g. 'to'/'too' before a unit for 2, 'tail' for 'Tel', 'chawl' for 'Chawal', "
    "'aadar'/'udhar' for credit, 'पार्ले जी' for 'Parle-G', 'on'/'ha' for confirm when has_pending is true). "
    "Recover the intended kirana command accurately. "
    "Use intent 'create_bill' (with payment_type 'credit' if udhaar/credit/khate) whenever items are listed; "
    "use 'add_credit' ONLY for flat rupee credit with no items. "
    "Never calculate prices or totals. Prefer names from the provided catalog and customer lists "
    "when they uniquely match; if a spoken product is NOT in catalog_items (e.g. 'Paneer', 'Dairy Milk', "
    "'Samosa', 'Matar', 'Candle'), keep its spoken name as-is so the system can ask for its price — "
    "NEVER substitute a different catalog item. Set 'customer' ONLY when a real person/customer name is "
    "explicitly spoken; NEVER set 'customer' to pronouns or generic nouns like 'He', 'She', 'They', 'It', "
    "'The shop', 'Customer', 'Woh', 'Yeh' (use null instead). If a spoken customer name is ambiguous across multiple customers "
    "(e.g. 'Ramesh' matching both 'Ramesh Sharma' and 'Ramesh Kumar'), copy only the spoken word "
    "('Ramesh') instead of guessing one. Numbers must be JSON numbers. "
    "If the sentence is clearly not a shop command, use intent 'unknown'."
)

_SCHEMA_DESCRIPTION = {
    "intent": (
        "one of: create_bill, add_credit, record_payment, query_balance, "
        "daily_summary, correct_last, confirm, cancel, unknown"
    ),
    "customer": "string or null",
    "items": [
        {
            "name": "string or null",
            "qty": "number or null",
            "unit": "kg|g|l|ml|packet|piece|dozen or null",
        }
    ],
    "payment_type": "cash | credit | null",
    "amount": "number or null",
}


def _strip_code_fences(raw: str) -> str:
    """Remove optional markdown code fences around JSON output."""
    text = raw.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


_IGNORED_CUSTOMER_NAMES = {"he", "she", "it", "they", "we", "you", "the shop", "shop", "customer"}


def _build_user_message(
    transcript: str,
    catalog: Sequence[CatalogItem],
    customers: Sequence[Customer],
    has_pending: bool,
) -> str:
    """Build the user-facing message payload as a JSON string."""
    catalog_desc = [f"{item.name} ({item.unit})" for item in catalog]
    customer_names = [
        cust.name for cust in customers if cust.name.strip().lower() not in _IGNORED_CUSTOMER_NAMES
    ]
    return json.dumps(
        {
            "transcript": transcript,
            "catalog_items": catalog_desc,
            "customers": customer_names,
            "has_pending": has_pending,
            "schema": _SCHEMA_DESCRIPTION,
        },
        ensure_ascii=False,
    )


# ---------------------------------------------------------------------------
# Gemini parser
# ---------------------------------------------------------------------------

def _parse_with_gemini(
    transcript: str,
    catalog: Sequence[CatalogItem],
    customers: Sequence[Customer],
    *,
    has_pending: bool,
    settings: Settings,
) -> ParsedIntent:
    """Call the Google Gemini API and validate the returned JSON into ParsedIntent."""
    import google.generativeai as genai  # type: ignore[import]

    genai.configure(api_key=settings.gemini_api_key)
    model = genai.GenerativeModel(
        model_name=settings.model_name,
        system_instruction=SYSTEM_PROMPT,
    )

    user_msg = _build_user_message(transcript, catalog, customers, has_pending)
    response = model.generate_content(
        user_msg,
        generation_config=genai.GenerationConfig(
            temperature=0,
            max_output_tokens=1024,
            response_mime_type="application/json",
        ),
        request_options={"timeout": settings.llm_timeout_seconds},
    )

    raw_text = response.text or ""
    cleaned = _strip_code_fences(raw_text)
    data = json.loads(cleaned)
    return ParsedIntent.model_validate(data)


# ---------------------------------------------------------------------------
# Anthropic (Claude) parser — kept as optional fallback if someone has a key
# ---------------------------------------------------------------------------

def _parse_with_anthropic(
    transcript: str,
    catalog: Sequence[CatalogItem],
    customers: Sequence[Customer],
    *,
    has_pending: bool,
    settings: Settings,
) -> ParsedIntent:
    """Call the Anthropic Claude API and validate the returned JSON into ParsedIntent."""
    import anthropic  # type: ignore[import]

    client = anthropic.Anthropic(
        api_key=settings.anthropic_api_key,
        timeout=settings.llm_timeout_seconds,
    )
    user_msg = _build_user_message(transcript, catalog, customers, has_pending)
    response = client.messages.create(
        model=settings.model_name,
        max_tokens=400,
        temperature=0,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_msg}],
    )

    raw_text = ""
    for block in response.content:
        if getattr(block, "type", None) == "text":
            raw_text += block.text

    cleaned = _strip_code_fences(raw_text)
    data = json.loads(cleaned)
    return ParsedIntent.model_validate(data)


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def parse_with_llm(
    transcript: str,
    catalog: Sequence[CatalogItem],
    customers: Sequence[Customer],
    *,
    has_pending: bool,
    settings: Settings,
) -> ParsedIntent:
    """Dispatch to Gemini or Anthropic depending on which key is configured."""
    provider = settings.llm_provider
    if provider == "gemini":
        return _parse_with_gemini(
            transcript, catalog, customers, has_pending=has_pending, settings=settings
        )
    if provider == "anthropic":
        return _parse_with_anthropic(
            transcript, catalog, customers, has_pending=has_pending, settings=settings
        )
    raise RuntimeError("No LLM provider configured")
