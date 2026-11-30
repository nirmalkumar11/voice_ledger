"""
STT (Speech-to-Text) proxy router.

Proxies the 3-step AWS Transcribe flow through the backend so that the
browser is never required to make a cross-origin PUT to S3 (which the
S3 bucket CORS policy blocks for browser preflight requests).

Endpoints (all relative to /api/stt):
  POST /upload        — receives raw audio blob, uploads to S3 via presigned URL
                        returns { fileName }
  POST /transcribe    — starts transcription job
                        returns { jobName }
  POST /status        — checks transcription status
                        returns { status, transcript }
"""

from __future__ import annotations

import logging
import uuid

import httpx
from fastapi import APIRouter, HTTPException, Request, UploadFile, File
from fastapi.responses import JSONResponse
from pydantic import BaseModel

logger = logging.getLogger("awaaz_khata.stt")

# AWS API Gateway base (same account as the TTS endpoint)
AWS_BASE = "https://v0l53lubr4.execute-api.ap-south-1.amazonaws.com/prod"

router = APIRouter(prefix="/api/stt", tags=["stt"])

# ── Shared async httpx client (reused across requests) ──────────────────────
_client: httpx.AsyncClient | None = None


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=30.0)
    return _client


# ── Schema models ────────────────────────────────────────────────────────────

class TranscribeRequest(BaseModel):
    fileName: str
    languageCode: str = "hi-IN"


class StatusRequest(BaseModel):
    jobName: str


# ── Step 1 + 2: Upload audio ─────────────────────────────────────────────────

@router.post("/upload")
async def upload_audio(file: UploadFile = File(...)):
    """
    Receive audio blob from browser, proxy-upload to S3 via presigned URL.
    Returns { fileName } (the S3 key) to pass to /transcribe.
    """
    client = get_client()
    content_type = file.content_type or "audio/webm"

    # Build a stable file name key
    unique_id = uuid.uuid4()
    file_name = f"recording-{unique_id}.webm"

    try:
        # Step 1: get presigned S3 URL from AWS
        params = {"fileName": file_name, "contentType": content_type}
        resp = await client.get(f"{AWS_BASE}/upload-url", params=params)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        logger.error("STT upload-url failed: %s", exc)
        raise HTTPException(status_code=502, detail="Could not get upload URL from STT service")

    upload_url: str = data.get("uploadUrl", "")
    s3_key: str = data.get("fileName", "")

    if not upload_url or not s3_key:
        raise HTTPException(status_code=502, detail="STT service returned incomplete upload URL")

    # Step 2: read audio bytes and PUT to S3 (server-side — no CORS restriction)
    try:
        audio_bytes = await file.read()
        put_resp = await client.put(
            upload_url,
            content=audio_bytes,
            headers={"Content-Type": content_type},
        )
        put_resp.raise_for_status()
    except Exception as exc:
        logger.error("STT S3 PUT failed: %s", exc)
        raise HTTPException(status_code=502, detail="Failed to upload audio to storage")

    return {"fileName": s3_key}


# ── Step 3: Start transcription ───────────────────────────────────────────────

@router.post("/transcribe")
async def start_transcription(body: TranscribeRequest):
    """Start AWS Transcribe job. Returns { jobName }."""
    client = get_client()
    try:
        resp = await client.post(
            f"{AWS_BASE}/start-transcription",
            json={"fileName": body.fileName, "languageCode": body.languageCode},
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        logger.error("STT start-transcription failed: %s", exc)
        raise HTTPException(status_code=502, detail="Could not start transcription job")

    job_name = data.get("jobName", "")
    if not job_name:
        raise HTTPException(status_code=502, detail="STT service did not return a jobName")

    return {"jobName": job_name}


# ── Step 4: Check status ──────────────────────────────────────────────────────

@router.post("/status")
async def check_status(body: StatusRequest):
    """
    Poll transcription job status.
    Returns { status: "IN_PROGRESS"|"COMPLETED"|"FAILED", transcript }.
    """
    client = get_client()
    try:
        resp = await client.post(
            f"{AWS_BASE}/check-status",
            json={"jobName": body.jobName},
        )
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        logger.error("STT check-status failed: %s", exc)
        raise HTTPException(status_code=502, detail="Could not check transcription status")

    return {
        "status": data.get("status", "FAILED"),
        "transcript": (data.get("transcript") or "").strip(),
    }
