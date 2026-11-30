"""Parser orchestration: tries LLM when configured, falls back to rule parser."""

from __future__ import annotations

import logging
import time
from typing import Literal, Sequence

from app.config import Settings, get_settings
from app.models import CatalogItem, Customer
from app.schemas import ParsedIntent
from app.services import llm_parser, rule_parser

logger = logging.getLogger("awaaz_khata.parser")


def parse_transcript(
    transcript: str,
    catalog: Sequence[CatalogItem],
    customers: Sequence[Customer],
    *,
    has_pending: bool = False,
    settings: Settings | None = None,
) -> tuple[ParsedIntent, Literal["llm", "rule"]]:
    """Parse transcript using LLM first if enabled, falling back to rule parser on any error."""
    cfg = settings or get_settings()
    start = time.perf_counter()
    parser_used: Literal["llm", "rule"] = "rule"
    parsed: ParsedIntent | None = None

    if cfg.llm_enabled:
        try:
            parsed = llm_parser.parse_with_llm(
                transcript,
                catalog,
                customers,
                has_pending=has_pending,
                settings=cfg,
            )
            parser_used = "llm"
        except Exception as exc:
            logger.warning(
                "LLM parser failed (provider=%s, error=%s); falling back to rule parser",
                cfg.llm_provider,
                exc,
            )
            parsed = None

    if parsed is None:
        parsed = rule_parser.parse_transcript(
            transcript,
            catalog,
            customers,
            has_pending=has_pending,
            threshold=cfg.fuzzy_threshold,
        )
        parser_used = "rule"

    elapsed_ms = (time.perf_counter() - start) * 1000.0
    logger.info(
        "parse intent=%s parser=%s duration_ms=%.2f",
        parsed.intent,
        parser_used,
        elapsed_ms,
    )
    return parsed, parser_used
