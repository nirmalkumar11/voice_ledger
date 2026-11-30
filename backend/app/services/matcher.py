"""Fuzzy matching for catalog items and customers using rapidfuzz."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Iterable, Sequence
from rapidfuzz import fuzz

from app.models import CatalogItem, Customer


@dataclass(frozen=True)
class CustomerMatchResult:
    """Result of matching a spoken customer query against the database."""

    status: str  # "matched" | "ambiguous" | "not_found"
    customer: Customer | None = None
    candidates: tuple[Customer, ...] = ()
    score: float = 0.0


@dataclass(frozen=True)
class ItemMatchResult:
    """Best catalog match for a spoken item query."""

    item: CatalogItem | None
    score: float


def parse_aliases(aliases_json: str | Sequence[str]) -> list[str]:
    """Safely deserialize JSON aliases column or pass through a sequence."""
    if not aliases_json:
        return []
    if isinstance(aliases_json, str):
        try:
            loaded = json.loads(aliases_json)
            return [str(x) for x in loaded] if isinstance(loaded, list) else []
        except json.JSONDecodeError:
            return []
    return [str(x) for x in aliases_json]


def _customer_terms(customer: Customer) -> list[str]:
    """Return lowercase name and aliases for a customer."""
    terms = [customer.name.lower()]
    terms.extend(a.lower() for a in parse_aliases(customer.aliases) if a.strip())
    return terms


def _item_terms(item: CatalogItem) -> list[str]:
    """Return lowercase name and aliases for a catalog item."""
    terms = [item.name.lower()]
    terms.extend(a.lower() for a in parse_aliases(item.aliases) if a.strip())
    return terms


def score_customer(query: str, customer: Customer) -> float:
    """Score a query against a customer's name and aliases using token_set_ratio."""
    q = query.strip().lower()
    if not q:
        return 0.0
    best = 0.0
    for term in _customer_terms(customer):
        if q == term:
            return 100.0
        score = float(fuzz.token_set_ratio(q, term))
        if score > best:
            best = score
    return best


def match_customer(
    query: str,
    customers: Iterable[Customer],
    threshold: int = 80,
) -> CustomerMatchResult:
    """Resolve a customer query against known customers.

    - If one customer scores >= threshold and no other is within 5 points -> matched.
    - If two or more customers are within 5 points of the top score -> ambiguous.
    - Otherwise -> not_found.
    """
    q = query.strip().lower()
    if not q:
        return CustomerMatchResult(status="not_found")

    scored: list[tuple[Customer, float]] = []
    for cust in customers:
        score = score_customer(q, cust)
        if score >= threshold:
            scored.append((cust, score))

    if not scored:
        return CustomerMatchResult(status="not_found")

    scored.sort(key=lambda pair: pair[1], reverse=True)
    top_score = scored[0][1]
    close_candidates = [cust for cust, sc in scored if top_score - sc <= 5.0]

    if len(close_candidates) > 1:
        # Check if exact full-name match beats partial token_set_ratio ties
        exact = [cust for cust in close_candidates if cust.name.lower() == q]
        if len(exact) == 1:
            return CustomerMatchResult(status="matched", customer=exact[0], score=100.0)
        return CustomerMatchResult(
            status="ambiguous",
            candidates=tuple(close_candidates),
            score=top_score,
        )

    return CustomerMatchResult(status="matched", customer=scored[0][0], score=top_score)


def score_item(query: str, item: CatalogItem) -> float:
    """Score a query against a catalog item's name and aliases using token_sort_ratio.

    Using token_sort_ratio avoids WRatio's substring partial_ratio false positives
    (e.g. 'dairy milk' matching 'milk' or 'matar' matching 'tamatar').
    """
    q = query.strip().lower()
    if not q:
        return 0.0
    best = 0.0
    for term in _item_terms(item):
        if q == term:
            return 100.0
        score = float(fuzz.token_sort_ratio(q, term))
        if score > best:
            best = score
    return best


def match_item(
    query: str,
    catalog: Iterable[CatalogItem],
    threshold: int = 80,
) -> ItemMatchResult:
    """Find the best matching catalog item above threshold, or None."""
    q = query.strip().lower()
    if not q:
        return ItemMatchResult(item=None, score=0.0)

    # Require >= 85 for fuzzy matching so short unrelated words (e.g. matar/tamatar, candle/anda)
    # do not falsely match existing catalog items. Exact names/aliases still score 100.
    effective_threshold = max(threshold, 85)

    best_item: CatalogItem | None = None
    best_score = 0.0
    for item in catalog:
        sc = score_item(q, item)
        if sc >= effective_threshold and sc > best_score:
            best_score = sc
            best_item = item

    return ItemMatchResult(item=best_item, score=best_score)


def match_customer_options(answer: str, options: list[str], threshold: int = 80) -> str | None:
    """Resolve a clarification answer against candidate customer names."""
    q = re.sub(r"[.,?!।|;:\"'()\[\]{}]+", " ", answer.strip().lower())
    q = re.sub(r"\s+", " ", q).strip()
    if not q:
        return None

    # First check high-confidence direct option match
    scores = sorted(
        [(opt, float(fuzz.token_set_ratio(q, opt.lower()))) for opt in options],
        key=lambda x: x[1],
        reverse=True,
    )
    if scores and scores[0][1] >= threshold:
        if len(scores) == 1 or (scores[0][1] - scores[1][1]) >= 5.0:
            return scores[0][0]

    first_words = {"1", "1st", "pehla", "pehle", "pahla", "first", "one", "ek", "पहला", "पहले", "एक", "१"}
    second_words = {"2", "2nd", "doosra", "dusra", "second", "two", "do", "दूसरा", "दो", "२"}
    third_words = {"3", "3rd", "teesra", "tisra", "third", "three", "teen", "तीसरा", "तीन", "३"}

    tokens = set(q.split())
    if tokens & first_words and len(options) >= 1:
        return options[0]
    if tokens & second_words and len(options) >= 2:
        return options[1]
    if tokens & third_words and len(options) >= 3:
        return options[2]

    best_opt = scores[0][0] if scores else None
    best_score = scores[0][1] if scores else 0.0

    # Also allow lower threshold if one option is clearly closer (e.g. just surname "sharma")
    if best_opt and best_score >= max(60, threshold - 20):
        if len(scores) == 1 or (scores[0][1] - scores[1][1]) >= 5.0:
            return scores[0][0]
        if best_score >= threshold:
            return best_opt

    return None
