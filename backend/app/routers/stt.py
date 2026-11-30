"""
STT (Speech-to-Text) proxy router.

Proxies the 3-step AWS Transcribe flow through the backend so that the
browser never has to make a cross-origin PUT to S3 (which S3 CORS rejects
for browser preflight requests).

Endpoints (all relative to /api/stt):
  POST /upload      — receives raw audio bytes in request body, fetches presigned
                      URL from AWS, PUTs audio to S3, returns { fileName }
  POST /transcribe  — starts AWS Transcribe job, returns { jobName }
  POST /status      — checks transcription status, returns { status, transcript }
"""

from __future__ import annotations

import logging
import uuid

import httpx
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

logger = logging.getLogger("awaaz_khata.stt")

# AWS API Gateway base (same backend account as TTS endpoint)
AWS_BASE = "https://v0l53lubr4.execute-api.ap-south-1.amazonaws.com/prod"

router = APIRouter(prefix="/api/stt", tags=["stt"])


class TranscribeRequest(BaseModel):
    fileName: str
    languageCode: str = "hi-IN"


class StatusRequest(BaseModel):
    jobName: str


@router.post("/upload")
async def upload_audio(request: Request):
    """
    Receive raw audio blob from browser and proxy-upload to S3 via presigned URL.
    Uses raw request body so python-multipart is not required.
    Returns { fileName } (the S3 key) to pass to /transcribe.
    """
    audio_bytes = await request.body()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Empty audio body")

    raw_ct = request.headers.get("content-type", "audio/webm")
    content_type = raw_ct.split(";")[0].strip() or "audio/webm"
    file_name = f"recording-{uuid.uuid4()}.webm"

    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.get(
                f"{AWS_BASE}/upload-url",
                params={"fileName": file_name, "contentType": content_type},
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            logger.error("STT upload-url failed: %s", exc)
            raise HTTPException(
                status_code=502,
                detail="Could not get upload URL from STT service",
            )

        upload_url: str = data.get("uploadUrl", "")
        s3_key: str = data.get("fileName", "")
        signed_ct: str = data.get("contentType") or content_type

        if not upload_url or not s3_key:
            raise HTTPException(
                status_code=502,
                detail="STT service returned incomplete upload URL",
            )

        try:
            put_resp = await client.put(
                upload_url,
                content=audio_bytes,
                headers={"Content-Type": signed_ct},
            )
            put_resp.raise_for_status()
        except Exception as exc:
            logger.error("STT S3 PUT failed: %s", exc)
            raise HTTPException(
                status_code=502,
                detail="Failed to upload audio to storage",
            )

    return {"fileName": s3_key}


@router.post("/transcribe")
async def start_transcription(body: TranscribeRequest):
    """Start AWS Transcribe job. Returns { jobName }."""
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.post(
                f"{AWS_BASE}/start-transcription",
                json={"fileName": body.fileName, "languageCode": body.languageCode},
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            logger.error("STT start-transcription failed: %s", exc)
            raise HTTPException(
                status_code=502,
                detail="Could not start transcription job",
            )

    job_name = data.get("jobName", "")
    if not job_name:
        raise HTTPException(
            status_code=502,
            detail="STT service did not return a jobName",
        )

    return {"jobName": job_name}


@router.post("/status")
async def check_status(body: StatusRequest):
    """
    Poll transcription job status.
    Returns { status: "IN_PROGRESS"|"COMPLETED"|"FAILED", transcript }.
    """
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            resp = await client.post(
                f"{AWS_BASE}/check-status",
                json={"jobName": body.jobName},
            )
            resp.raise_for_status()
            data = resp.json()
        except Exception as exc:
            logger.error("STT check-status failed: %s", exc)
            raise HTTPException(
                status_code=502,
                detail="Could not check transcription status",
            )

    return {
        "status": data.get("status", "FAILED"),
        "transcript": (data.get("transcript") or "").strip(),
    }
