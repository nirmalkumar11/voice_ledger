import { useCallback, useEffect, useRef } from "react";

function getSpeechRecognitionCtor() {
  if (typeof window === "undefined") return null;
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

/**
 * Browser Web Speech API speech-to-text hook.
 *
 * Key design decisions:
 * - continuous:false  so the browser auto-stops after one utterance (saves
 *   quota and avoids the Chrome "ghost restart" bug on mobile).
 * - interimResults:true  so we can show live transcript while user speaks.
 * - Silence timer resets on EVERY interim event, not just on start, so an
 *   actively-speaking user never gets cut off.
 * - gotFinalRef gates onEndNoResult so we never double-fire after a good result.
 * - finalHandledRef prevents onend from calling onEndNoResult when onresult
 *   already delivered a final transcript (they sometimes race on Chrome).
 */
export default function useSpeechRecognition() {
  const ctor = getSpeechRecognitionCtor();
  const supported = Boolean(ctor);

  const recognitionRef = useRef(null);
  const silenceTimerRef = useRef(null);
  const manualStopRef = useRef(false);
  const gotFinalRef = useRef(false);
  const retriedLangRef = useRef(false);
  // Tracks whether we have already dispatched a final result so onend
  // does not emit a spurious "no-result" message.
  const finalHandledRef = useRef(false);

  const clearSilenceTimer = useCallback(() => {
    if (silenceTimerRef.current) {
      clearTimeout(silenceTimerRef.current);
      silenceTimerRef.current = null;
    }
  }, []);

  const stop = useCallback(() => {
    clearSilenceTimer();
    manualStopRef.current = true;
    const rec = recognitionRef.current;
    if (rec) {
      try {
        rec.stop();
      } catch {
        // Ignore if already stopped
      }
    }
  }, [clearSilenceTimer]);

  const abort = useCallback(() => {
    clearSilenceTimer();
    manualStopRef.current = true;
    const rec = recognitionRef.current;
    if (rec) {
      try {
        rec.abort();
      } catch {
        // Ignore
      }
      recognitionRef.current = null;
    }
  }, [clearSilenceTimer]);

  const start = useCallback(
    ({
      lang = "hi-IN",
      auto = false,
      onInterim,
      onFinal,
      onError,
      onEndNoResult,
    }) => {
      const Recognition = getSpeechRecognitionCtor();
      if (!Recognition) return false;

      // Kill any existing instance before starting a new one
      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {
          // Ignore
        }
        recognitionRef.current = null;
      }

      clearSilenceTimer();
      manualStopRef.current = false;
      gotFinalRef.current = false;
      finalHandledRef.current = false;

      // resetSilenceTimer: called on every interim result so silence is
      // measured from the LAST sound, not from when listening started.
      const SILENCE_MS = auto ? 8000 : 10000;
      const resetSilenceTimer = (rec) => {
        clearSilenceTimer();
        silenceTimerRef.current = setTimeout(() => {
          manualStopRef.current = true;
          try {
            rec.stop();
          } catch {
            // Ignore
          }
          if (!finalHandledRef.current) {
            onEndNoResult?.("Kuch sunai nahi diya. Dobara try karein.");
          }
        }, SILENCE_MS);
      };

      const launch = (useLang) => {
        const rec = new Recognition();
        rec.lang = useLang;
        rec.interimResults = true;
        rec.continuous = false; // let browser stop after one utterance
        rec.maxAlternatives = 3; // get alternatives for better accuracy

        rec.onresult = (event) => {
          // Reset silence timer on every speech event (user is still talking)
          resetSilenceTimer(rec);

          let interimText = "";
          for (let i = event.resultIndex; i < event.results.length; i += 1) {
            const res = event.results[i];
            // Pick the top alternative
            const transcript = res[0]?.transcript?.trim() || "";
            if (res.isFinal) {
              if (transcript) {
                clearSilenceTimer();
                gotFinalRef.current = true;
                finalHandledRef.current = true;
                // Keep ref so onend identity check still works
                onFinal?.(transcript);
                return;
              }
              // Empty final result – treat as no-speech
            } else {
              interimText += transcript + " ";
            }
          }
          if (interimText.trim()) {
            onInterim?.(interimText.trim());
          }
        };

        rec.onerror = (event) => {
          clearSilenceTimer();
          const code = event?.error || "";

          // "aborted" fires when we call rec.abort() ourselves – ignore
          if (code === "aborted") {
            return;
          }

          // Retry with English if the requested language is not supported
          if (
            code === "language-not-supported" &&
            !retriedLangRef.current &&
            useLang !== "en-IN"
          ) {
            retriedLangRef.current = true;
            recognitionRef.current = null;
            launch("en-IN");
            return;
          }

          // Mark as handled so onend does not double-fire
          gotFinalRef.current = true;
          finalHandledRef.current = true;
          if (recognitionRef.current === rec) {
            recognitionRef.current = null;
          }

          if (code === "no-speech") {
            onError?.({
              code,
              message: "Kuch sunai nahi diya. Dobara try karein.",
            });
          } else if (code === "audio-capture") {
            onError?.({
              code,
              message: "Mic nahi mila. Neeche type karke bhi bol sakte hain.",
            });
          } else if (code === "not-allowed" || code === "service-not-allowed") {
            onError?.({
              code,
              disableAutoListen: true,
              message:
                "Mic ki permission band hai. Address bar mein mic Allow karein aur dobara try karein.",
            });
          } else if (code === "network") {
            onError?.({
              code,
              message:
                "Voice ke liye internet chahiye. Neeche type karke try karein.",
            });
          } else {
            onError?.({
              code,
              message: `Mic error (${code}). Dobara try karein.`,
            });
          }
        };

        rec.onend = () => {
          clearSilenceTimer();
          if (recognitionRef.current === rec) {
            recognitionRef.current = null;
          }
          // Only fire onEndNoResult if we never got a final transcript
          // AND the stop was not triggered by us (manualStop without a result)
          if (!finalHandledRef.current && !manualStopRef.current) {
            onEndNoResult?.("Kuch sunai nahi diya. Dobara try karein.");
          } else if (!finalHandledRef.current && manualStopRef.current) {
            // User tapped stop before speaking – silent end, no banner
            onEndNoResult?.(null);
          }
          // If finalHandledRef.current is true, onFinal already ran – do nothing
        };

        recognitionRef.current = rec;
        try {
          rec.start();
          // Start the initial silence timer (resets on each interim result)
          resetSilenceTimer(rec);
          return true;
        } catch (err) {
          recognitionRef.current = null;
          clearSilenceTimer();
          // InvalidStateError = already started; just return false
          return false;
        }
      };

      retriedLangRef.current = false;
      return launch(lang);
    },
    [clearSilenceTimer]
  );

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      abort();
    };
  }, [abort]);

  return {
    supported,
    start,
    stop,
    abort,
  };
}
