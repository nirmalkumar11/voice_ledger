import { useCallback, useEffect, useRef } from "react";

/**
 * AWS Transcribe-based Speech-to-Text hook routed via our backend proxy (/api/stt/*)
 * so the browser never sends a cross-origin PUT to S3 (blocked by S3 CORS preflight).
 *
 *  Step 1: POST /api/stt/upload      (raw audio blob) → { fileName }
 *  Step 2: POST /api/stt/transcribe  { fileName, languageCode } → { jobName }
 *  Step 3: Poll POST /api/stt/status { jobName } → { status, transcript }
 *
 * Exposes the same interface as useSpeechRecognition.js:
 *  { supported, start({ lang, auto, onInterim, onFinal, onError, onEndNoResult }), stop, abort }
 */

const API_BASE = import.meta.env.VITE_API_BASE || "";

/** How long (ms) to wait between status polls */
const POLL_INTERVAL_MS = 1500;
/** Max total wait time before giving up */
const POLL_TIMEOUT_MS = 45000;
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
  return "audio/webm";
}

/** Step 1: Upload raw audio blob to backend proxy -> S3 */
async function uploadAudioViaProxy(blob, contentType, signal) {
  const res = await fetch(`${API_BASE}/api/stt/upload`, {
    method: "POST",
    headers: { "Content-Type": contentType },
    body: blob,
    signal,
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(`stt upload HTTP ${res.status}: ${errText}`);
  }
  const data = await res.json();
  if (!data.fileName) {
    throw new Error("stt upload: missing fileName in response");
  }
  return data.fileName;
}

/** Step 2: Start transcription job via backend proxy */
async function startTranscriptionViaProxy(fileName, languageCode, signal) {
  const res = await fetch(`${API_BASE}/api/stt/transcribe`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ fileName, languageCode }),
    signal,
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(`stt transcribe HTTP ${res.status}: ${errText}`);
  }
  const data = await res.json();
  if (!data.jobName) {
    throw new Error("stt transcribe: no jobName in response");
  }
  return data.jobName;
}

/** Step 3: Poll /api/stt/status until COMPLETED/FAILED or timeout.
 *  Returns:
 *    string  — transcript text (may be empty string if COMPLETED but silent)
 *    null    — job FAILED (audio format/quality issue, not a JS error)
 *  Throws only on network errors, HTTP failures, or AbortError.
 */
async function pollTranscriptViaProxy(jobName, signal) {
  const deadline = Date.now() + POLL_TIMEOUT_MS;
  let pollCount = 0;

  while (Date.now() < deadline) {
    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");

    await new Promise((r) => setTimeout(r, POLL_INTERVAL_MS));
    pollCount += 1;

    if (signal?.aborted) throw new DOMException("Aborted", "AbortError");

    const res = await fetch(`${API_BASE}/api/stt/status`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jobName }),
      signal,
    });
    if (!res.ok) {
      const errText = await res.text().catch(() => "");
      throw new Error(`stt status HTTP ${res.status}: ${errText}`);
    }

    const data = await res.json();
    const { status, transcript } = data;
    console.log(`[useCustomSTT] Poll #${pollCount} status=${status} transcript="${transcript}"`);

    if (status === "COMPLETED") {
      return (transcript || "").trim();
    }
    if (status === "FAILED") {
      // Return null sentinel — caller shows a soft "try again" message, not an error banner
      console.error("[useCustomSTT] Transcription job FAILED:", jobName);
      return null;
    }
    // IN_PROGRESS or unknown — keep polling
  }

  console.warn("[useCustomSTT] Transcription timed out for job:", jobName);
  // Treat timeout same as FAILED — soft path so user can retry
  return null;
}

/**
 * Custom STT hook using AWS Transcribe via backend proxy.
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
  const maxTimerRef = useRef(null);
  const stoppedRef = useRef(false);
  const callbacksRef = useRef({});

  const clearMaxTimer = useCallback(() => {
    if (maxTimerRef.current) {
      clearTimeout(maxTimerRef.current);
      maxTimerRef.current = null;
    }
  }, []);

  const _cleanup = useCallback(() => {
    clearMaxTimer();
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    if (mediaRecorderRef.current) {
      try {
        if (mediaRecorderRef.current.state !== "inactive") {
          mediaRecorderRef.current.stop();
        }
      } catch {
        // ignore
      }
      try {
        const stream = mediaRecorderRef.current.stream;
        if (stream) stream.getTracks().forEach((t) => t.stop());
      } catch {
        // ignore
      }
      mediaRecorderRef.current = null;
    }
    chunksRef.current = [];
  }, [clearMaxTimer]);

  const stop = useCallback(() => {
    stoppedRef.current = true;
    clearMaxTimer();
    const rec = mediaRecorderRef.current;
    if (rec && rec.state === "recording") {
      try {
        rec.stop();
      } catch {
        // ignore
      }
    }
  }, [clearMaxTimer]);

  const abort = useCallback(() => {
    stoppedRef.current = true;
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    _cleanup();
  }, [_cleanup]);

  const start = useCallback(
    ({ lang = "hi-IN", auto = false, onInterim, onFinal, onError, onEndNoResult } = {}) => {
      if (!supported) return false;

      callbacksRef.current = { onInterim, onFinal, onError, onEndNoResult };
      stoppedRef.current = false;

      _cleanup();

      const ac = new AbortController();
      abortControllerRef.current = ac;

      const mimeType = getSupportedMimeType();
      const languageCode = lang || "hi-IN";

      onInterim?.("Recording... (tap mic again when done)");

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
            clearMaxTimer();
            stream.getTracks().forEach((t) => t.stop());

            if (ac.signal.aborted) return;

            const {
              onFinal: _onFinal,
              onError: _onError,
              onEndNoResult: _onEndNoResult,
              onInterim: _onInterim,
            } = callbacksRef.current;

            const blob = new Blob(chunksRef.current, { type: mimeType });
            chunksRef.current = [];

            console.log(`[useCustomSTT] Recorded blob: size=${blob.size} type=${mimeType}`);

            // Skip blobs that are too small to contain real speech
            if (blob.size < 2000) {
              console.warn("[useCustomSTT] Blob too small (<2000 bytes), skipping transcription");
              _onEndNoResult?.("Awaaz bahut choti thi. Thodi der boliye aur dobara try karein.");
              abortControllerRef.current = null;
              return;
            }

            _onInterim?.("Transcribing audio...");

            try {
              const contentType = mimeType.split(";")[0] || "audio/webm";

              // Step 1: upload audio via backend proxy -> S3
              console.log(`[useCustomSTT] Step 1: uploading ${blob.size}B as ${contentType}`);
              const s3Key = await uploadAudioViaProxy(blob, contentType, ac.signal);
              console.log("[useCustomSTT] Step 2: starting transcription for key=", s3Key);

              // Step 2: start transcription job
              const jobName = await startTranscriptionViaProxy(s3Key, languageCode, ac.signal);
              console.log("[useCustomSTT] Step 3: polling jobName=", jobName);

              // Step 3: poll for transcript
              // Returns: string (transcript text), "" (silent), or null (FAILED/timeout)
              const transcript = await pollTranscriptViaProxy(jobName, ac.signal);

              if (ac.signal.aborted) return;

              if (transcript === null) {
                // Job failed or timed out — soft retry message, NOT an error banner
                console.warn("[useCustomSTT] Job failed/timed-out, prompting retry");
                _onEndNoResult?.("Awaaz clear nahi tha. Thodi tej boliye aur dobara try karein.");
              } else if (!transcript) {
                // Completed but nothing was detected
                _onEndNoResult?.("Kuch sunai nahi diya. Dobara try karein.");
              } else {
                console.log("[useCustomSTT] Final transcript:", transcript);
                _onFinal?.([transcript]);
              }
            } catch (err) {
              if (err?.name === "AbortError" || ac.signal.aborted) return;

              console.error("[useCustomSTT] STT pipeline error:", err);
              // Network / HTTP error — show a more specific message
              _onError?.({
                code: "stt-error",
                message: "Network error. Dobara try karein.",
              });
            } finally {
              if (abortControllerRef.current === ac) {
                abortControllerRef.current = null;
              }
            }
          };

          recorder.onerror = (e) => {
            clearMaxTimer();
            stream.getTracks().forEach((t) => t.stop());
            if (ac.signal.aborted) return;
            callbacksRef.current.onError?.({
              code: "recorder-error",
              message: `Mic error: ${e?.error?.message || "unknown"}`,
            });
          };

          recorder.start(250);

          // Auto-stop after 10s (or 8s in auto mode) if user doesn't tap stop
          const maxMs = auto ? 8000 : 10000;
          maxTimerRef.current = setTimeout(() => {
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
    [supported, _cleanup, clearMaxTimer]
  );

  useEffect(() => {
    return () => {
      abort();
    };
  }, [abort]);

  return { supported, start, stop, abort };
}
