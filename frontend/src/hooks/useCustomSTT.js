import { useCallback, useEffect, useRef } from "react";

/**
 * AWS Transcribe-based Speech-to-Text hook using 3-step API:
 *
 *  Step 1: GET /prod/upload-url?fileName=recording-xxx.webm&contentType=audio%2Fwebm
 *          → { uploadUrl, fileName, contentType }
 *
 *  Step 2: PUT {uploadUrl}  (S3 presigned)  with raw audio bytes
 *          → 200 OK (empty)
 *
 *  Step 3: POST /prod/start-transcription  { fileName, languageCode? }
 *          → { jobName }
 *
 *  Step 4: Poll POST /prod/check-status  { jobName }
 *          → { status: "IN_PROGRESS"|"COMPLETED"|"FAILED", transcript, languageCode }
 *
 * Exposes the same interface as useSpeechRecognition.js so useVoiceFlow.js
 * needs no changes:  { supported, start({ lang, auto, onInterim, onFinal, onError, onEndNoResult }), stop, abort }
 */

const BASE_URL =
  import.meta.env.VITE_AWS_STT_BASE ||
  "https://v0l53lubr4.execute-api.ap-south-1.amazonaws.com/prod";

/** How long (ms) to wait between status polls */
const POLL_INTERVAL_MS = 2000;
/** Max total wait time before giving up */
const POLL_TIMEOUT_MS = 30000;
/** Preferred MediaRecorder MIME types in order */
const PREFERRED_MIME = [
  "audio/webm;codecs=opus",
  "audio/webm",
  "audio/ogg;codecs=opus",
  "audio/ogg",
  "audio/mp4",
];

function getSupportedMimeType() {
  for (const mime of PREFERRED_MIME) {
    if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(mime)) {
      return mime;
    }
  }
  return "audio/webm"; // fallback
}

/** Generate a unique filename key */
function makeFileName() {
  return `recording-${Date.now()}-${Math.random().toString(36).slice(2, 8)}.webm`;
}

/** Step 1: Get a presigned S3 upload URL */
async function getUploadUrl(fileName, contentType, signal) {
  const params = new URLSearchParams({ fileName, contentType });
  const res = await fetch(`${BASE_URL}/upload-url?${params}`, { signal });
  if (!res.ok) throw new Error(`upload-url HTTP ${res.status}`);
  const data = await res.json();
  if (!data.uploadUrl || !data.fileName) {
    throw new Error("upload-url: missing uploadUrl or fileName in response");
  }
  return data; // { uploadUrl, fileName, contentType }
}

/** Step 2: Upload raw audio blob to S3 presigned URL */
async function uploadAudio(uploadUrl, blob, contentType, signal) {
  const res = await fetch(uploadUrl, {
    method: "PUT",
    headers: { "Content-Type": contentType },
    body: blob,
    signal,
  });
  if (!res.ok) throw new Error(`S3 PUT HTTP ${res.status}`);
}

/** Step 3: Start transcription job */
async function startTranscription(fileName, languageCode, signal) {
  const body = { fileName };
  if (languageCode) body.languageCode = languageCode;
  const res = await fetch(`${BASE_URL}/start-transcription`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!res.ok) throw new Error(`start-transcription HTTP ${res.status}`);
  const data = await res.json();
  if (!data.jobName) throw new Error("start-transcription: no jobName in response");
  return data.jobName;
}

/** Step 4: Poll check-status until COMPLETED/FAILED or timeout */
async function pollTranscript(jobName, signal) {
  const deadline = Date.now() + POLL_TIMEOUT_MS;

  while (Date.now() < deadline) {
    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");

    // Wait before each poll (first poll also waits a little so job can start)
    await new Promise((r) => setTimeout(r, POLL_INTERVAL_MS));

    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");

    const res = await fetch(`${BASE_URL}/check-status`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jobName }),
      signal,
    });
    if (!res.ok) throw new Error(`check-status HTTP ${res.status}`);

    const data = await res.json();
    const { status, transcript } = data;

    if (status === "COMPLETED") {
      return (transcript || "").trim();
    }
    if (status === "FAILED") {
      throw new Error("Transcription job failed");
    }
    // IN_PROGRESS → keep polling
  }

  throw new Error("Transcription timed out");
}

/**
 * Custom STT hook using AWS Transcribe.
 * Drop-in replacement for useSpeechRecognition.js.
 */
export default function useCustomSTT() {
  const supported =
    typeof navigator !== "undefined" &&
    Boolean(navigator.mediaDevices?.getUserMedia) &&
    typeof MediaRecorder !== "undefined";

  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);
  const abortControllerRef = useRef(null);
  const stoppedRef = useRef(false);
  const callbacksRef = useRef({});

  const _cleanup = useCallback(() => {
    // Abort any in-flight fetch
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    // Stop media recorder if still running
    if (mediaRecorderRef.current) {
      try {
        if (mediaRecorderRef.current.state !== "inactive") {
          mediaRecorderRef.current.stop();
        }
      } catch {
        // ignore
      }
      // Release mic tracks
      try {
        const stream = mediaRecorderRef.current.stream;
        if (stream) stream.getTracks().forEach((t) => t.stop());
      } catch {
        // ignore
      }
      mediaRecorderRef.current = null;
    }
    chunksRef.current = [];
  }, []);

  const stop = useCallback(() => {
    stoppedRef.current = true;
    // If recorder is active, stopping it triggers onstop which runs the STT pipeline
    const rec = mediaRecorderRef.current;
    if (rec && rec.state === "recording") {
      try {
        rec.stop();
      } catch {
        // ignore
      }
    }
  }, []);

  const abort = useCallback(() => {
    stoppedRef.current = true;
    // Mark as aborted so the STT pipeline bails out silently
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    _cleanup();
  }, [_cleanup]);

  const start = useCallback(
    ({ lang = "hi-IN", auto = false, onInterim, onFinal, onError, onEndNoResult } = {}) => {
      if (!supported) return false;

      // Store callbacks so onstop closure can reach them
      callbacksRef.current = { onInterim, onFinal, onError, onEndNoResult };
      stoppedRef.current = false;

      // Clean up any previous session
      _cleanup();

      const ac = new AbortController();
      abortControllerRef.current = ac;

      const mimeType = getSupportedMimeType();

      // Map lang (e.g. "hi-IN") to AWS languageCode (Transcribe uses same format)
      const languageCode = lang || "hi-IN";

      // Show recording indicator immediately
      onInterim?.("🎤 Recording...");

      navigator.mediaDevices
        .getUserMedia({ audio: true })
        .then((stream) => {
          if (ac.signal.aborted) {
            stream.getTracks().forEach((t) => t.stop());
            return;
          }

          const recorder = new MediaRecorder(stream, { mimeType });
          mediaRecorderRef.current = recorder;
          chunksRef.current = [];

          recorder.ondataavailable = (e) => {
            if (e.data && e.data.size > 0) {
              chunksRef.current.push(e.data);
            }
          };

          recorder.onstop = async () => {
            // Release mic immediately so the browser shows mic off
            stream.getTracks().forEach((t) => t.stop());

            if (ac.signal.aborted) return;

            const { onFinal: _onFinal, onError: _onError, onEndNoResult: _onEndNoResult } =
              callbacksRef.current;

            const blob = new Blob(chunksRef.current, { type: mimeType });
            chunksRef.current = [];

            if (blob.size < 1000) {
              // Too small — no meaningful audio
              _onEndNoResult?.("Kuch sunai nahi diya. Dobara try karein.");
              abortControllerRef.current = null;
              return;
            }

            // Show processing indicator
            callbacksRef.current.onInterim?.("⏳ Processing...");

            try {
              const fileName = makeFileName();
              const contentType = mimeType.split(";")[0]; // "audio/webm"

              // Step 1: get presigned S3 URL
              const { uploadUrl, fileName: s3Key } = await getUploadUrl(
                fileName,
                contentType,
                ac.signal
              );

              // Step 2: upload audio
              await uploadAudio(uploadUrl, blob, contentType, ac.signal);

              // Step 3: start transcription
              const jobName = await startTranscription(s3Key, languageCode, ac.signal);

              // Step 4: poll for result
              const transcript = await pollTranscript(jobName, ac.signal);

              if (ac.signal.aborted) return;

              if (!transcript) {
                _onEndNoResult?.("Kuch sunai nahi diya. Dobara try karein.");
              } else {
                _onFinal?.([transcript]);
              }
            } catch (err) {
              if (err?.name === "AbortError" || ac.signal.aborted) return;

              console.error("[useCustomSTT] STT pipeline error:", err);
              _onError?.({
                code: "stt-error",
                message: "Awaaz samajh nahi aaya. Dobara try karein.",
              });
            } finally {
              if (abortControllerRef.current === ac) {
                abortControllerRef.current = null;
              }
            }
          };

          recorder.onerror = (e) => {
            stream.getTracks().forEach((t) => t.stop());
            if (ac.signal.aborted) return;
            callbacksRef.current.onError?.({
              code: "recorder-error",
              message: `Mic error: ${e?.error?.message || "unknown"}`,
            });
          };

          // Collect chunks every 250ms so we have data even if stop() is called quickly
          recorder.start(250);

          // Auto-stop after 10s (or 8s in auto mode) if user doesn't tap stop
          const maxMs = auto ? 8000 : 10000;
          setTimeout(() => {
            if (!stoppedRef.current && recorder.state === "recording") {
              stoppedRef.current = true;
              try {
                recorder.stop();
              } catch {
                // ignore
              }
            }
          }, maxMs);
        })
        .catch((err) => {
          if (ac.signal.aborted) return;
          const { onError: _onError } = callbacksRef.current;
          if (err?.name === "NotAllowedError" || err?.name === "PermissionDeniedError") {
            _onError?.({
              code: "not-allowed",
              disableAutoListen: true,
              message:
                "Mic ki permission band hai. Address bar me mic allow karein aur dobara try karein.",
            });
          } else if (err?.name === "NotFoundError") {
            _onError?.({
              code: "audio-capture",
              message: "Mic nahi mila. Neeche type karke bhi bol sakte hain.",
            });
          } else {
            _onError?.({
              code: "audio-capture",
              message: `Mic nahi khul paya: ${err?.message || "unknown"}`,
            });
          }
        });

      return true;
    },
    [supported, _cleanup]
  );

  useEffect(() => {
    return () => {
      abort();
    };
  }, [abort]);

  return { supported, start, stop, abort };
}
