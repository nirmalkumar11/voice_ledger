"""Parse, confirm, and cancel endpoints."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas import ParseRequest, PendingActionRequest
from app.services import flow, speak

logger = logging.getLogger("awaaz_khata.parse")
router = APIRouter(prefix="/api", tags=["parse"])


def _json_error(http_status: int, code: str, message: str, speak_text: str) -> JSONResponse:
    """Return an error JSONResponse in the standard Awaaz Khata error shape."""
    return JSONResponse(
        status_code=http_status,
        content={
            "status": "error",
            "code": code,
            "message": message,
            "speak_text": speak_text,
        },
    )


@router.post("/parse")
def parse_transcript_endpoint(
    payload: ParseRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Parse a shopkeeper transcript and return preview, clarification, answer, or confirmation."""
    return flow.handle_parse(
        db,
        payload.transcript,
        pending_id=payload.pending_id,
        reply_lang=payload.reply_lang,
    )


@router.post("/confirm")
def confirm_endpoint(
    payload: PendingActionRequest,
    db: Session = Depends(get_db),
) -> Any:
    """Confirm a pending entry and save the transaction atomically."""
    try:
        return flow.confirm_pending(db, payload.pending_id)
    except flow.PendingNotFoundError as exc:
        return _json_error(
            status.HTTP_404_NOT_FOUND,
            "pending_not_found",
            str(exc),
            speak.speak_error("pending_expired"),
        )
    except flow.PendingExpiredError as exc:
        return _json_error(
            status.HTTP_410_GONE,
            "pending_expired",
            str(exc),
            speak.speak_error("pending_expired"),
        )
    except flow.PendingNotReadyError as exc:
        return _json_error(
            status.HTTP_409_CONFLICT,
            "pending_not_ready",
            str(exc),
            "Pehle sawaal ka jawab dijiye.",
        )
    except Exception as exc:
        logger.exception("Database error during confirm for %s", payload.pending_id)
        return _json_error(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "confirm_failed",
            f"Could not save transaction: {type(exc).__name__}",
            "Save karne mein dikkat aayi, dobara try karein.",
        )


@router.post("/cancel")
def cancel_endpoint(
    payload: PendingActionRequest,
    db: Session = Depends(get_db),
) -> Any:
    """Cancel a pending entry without saving a transaction."""
    try:
        return flow.cancel_pending(db, payload.pending_id)
    except flow.PendingNotFoundError as exc:
        return _json_error(
            status.HTTP_404_NOT_FOUND,
            "pending_not_found",
            str(exc),
            speak.speak_error("pending_expired"),
        )
    except flow.PendingExpiredError as exc:
        return _json_error(
            status.HTTP_410_GONE,
            "pending_expired",
            str(exc),
            speak.speak_error("pending_expired"),
        )
    except flow.PendingNotReadyError as exc:
        return _json_error(
            status.HTTP_409_CONFLICT,
            "already_confirmed",
            str(exc),
            "Yeh entry pehle hi save ho chuki hai.",
        )
