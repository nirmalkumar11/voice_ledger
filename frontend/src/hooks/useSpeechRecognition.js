import { useCallback, useEffect, useRef } from "react";

function getSpeechRecognitionCtor() {
  if (typeof window === "undefined") return null;
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

/**
 * Browser Web Speech API speech-to-text hook.
 * Wraps SpeechRecognition with feature detection, single-instance guard,
 * 8s auto-listen silence timeout, and Hinglish error mapping.
 */
export default function useSpeechRecognition() {
  const ctor = getSpeechRecognitionCtor();
  const supported = Boolean(ctor);

  const recognitionRef = useRef(null);
  const silenceTimerRef = useRef(null);
  const manualStopRef = useRef(false);
  const gotFinalRef = useRef(false);
  const retriedLangRef = useRef(false);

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

      // Ensure only one recognition instance runs at a time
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

      const launch = (useLang) => {
        const rec = new Recognition();
        rec.lang = useLang;
        rec.interimResults = true;
        rec.continuous = false;
        rec.maxAlternatives = 1;

        rec.onresult = (event) => {
          clearSilenceTimer();
          let interimText = "";
          for (let i = event.resultIndex; i < event.results.length; i += 1) {
            const res = event.results[i];
            const transcript = res[0]?.transcript?.trim() || "";
            if (res.isFinal) {
              if (transcript) {
                gotFinalRef.current = true;
                recognitionRef.current = null;
                onFinal?.(transcript);
                return;
              }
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

          if (code === "aborted") {
            return;
          }

          if (code === "language-not-supported" && !retriedLangRef.current && useLang !== "en-IN") {
            retriedLangRef.current = true;
            recognitionRef.current = null;
            launch("en-IN");
            return;
          }

          gotFinalRef.current = true; // prevent duplicate onend no-result message
          recognitionRef.current = null;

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
                "Mic ki permission band hai. Address bar me mic allow karein aur dobara try karein.",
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
              message: "Kuch sunai nahi diya. Dobara try karein.",
            });
          }
        };

        rec.onend = () => {
          clearSilenceTimer();
          if (recognitionRef.current === rec) {
            recognitionRef.current = null;
          }
          if (!gotFinalRef.current && !manualStopRef.current) {
            onEndNoResult?.("Kuch sunai nahi diya. Dobara try karein.");
          } else if (!gotFinalRef.current && manualStopRef.current) {
            onEndNoResult?.(null);
          }
        };

        recognitionRef.current = rec;
        try {
          rec.start();
          if (auto) {
            silenceTimerRef.current = setTimeout(() => {
              manualStopRef.current = true;
              try {
                rec.stop();
              } catch {
                // Ignore
              }
              onEndNoResult?.("Kuch sunai nahi diya. Dobara try karein.");
            }, 8000);
          }
          return true;
        } catch {
          recognitionRef.current = null;
          clearSilenceTimer();
          return false;
        }
      };

      retriedLangRef.current = false;
      return launch(lang);
    },
    [clearSilenceTimer]
  );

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
