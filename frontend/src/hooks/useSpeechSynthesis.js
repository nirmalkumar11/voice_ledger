import { useCallback, useEffect, useRef } from "react";

function pickVoice(voices, replyLang) {
  if (!voices || voices.length === 0) return null;

  const findByPrefix = (prefix) =>
    voices.find((v) => v.lang && v.lang.toLowerCase() === prefix.toLowerCase()) ||
    voices.find((v) =>
      v.lang && v.lang.toLowerCase().startsWith(prefix.toLowerCase())
    );

  if (replyLang === "en") {
    return (
      findByPrefix("en-IN") ||
      findByPrefix("en-GB") ||
      findByPrefix("en") ||
      voices[0]
    );
  }

  // Hinglish (Roman-script Hindi)
  return (
    findByPrefix("en-IN") ||
    findByPrefix("hi-IN") ||
    findByPrefix("en") ||
    voices[0]
  );
}

/**
 * Browser SpeechSynthesis hook with voice caching, Chrome safety timeout,
 * and clean cancellation for barge-in.
 */
export default function useSpeechSynthesis() {
  const supported =
    typeof window !== "undefined" &&
    "speechSynthesis" in window &&
    typeof window.SpeechSynthesisUtterance !== "undefined";

  const voicesRef = useRef([]);
  const safetyTimerRef = useRef(null);
  const resolverRef = useRef(null);

  const refreshVoices = useCallback(() => {
    if (!supported) return;
    try {
      voicesRef.current = window.speechSynthesis.getVoices() || [];
    } catch {
      voicesRef.current = [];
    }
  }, [supported]);

  useEffect(() => {
    if (!supported) return undefined;
    refreshVoices();
    try {
      window.speechSynthesis.addEventListener("voiceschanged", refreshVoices);
      return () => {
        window.speechSynthesis.removeEventListener(
          "voiceschanged",
          refreshVoices
        );
      };
    } catch {
      return undefined;
    }
  }, [supported, refreshVoices]);

  const stop = useCallback(() => {
    if (safetyTimerRef.current) {
      clearTimeout(safetyTimerRef.current);
      safetyTimerRef.current = null;
    }
    if (supported) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Ignore
      }
    }
    if (resolverRef.current) {
      const resolve = resolverRef.current;
      resolverRef.current = null;
      resolve();
    }
  }, [supported]);

  const speak = useCallback(
    (text, { replyLang = "hinglish", enabled = true } = {}) => {
      if (!enabled || !supported || !text) {
        return Promise.resolve();
      }

      stop();

      return new Promise((resolve) => {
        let settled = false;
        const finish = () => {
          if (settled) return;
          settled = true;
          if (safetyTimerRef.current) {
            clearTimeout(safetyTimerRef.current);
            safetyTimerRef.current = null;
          }
          if (resolverRef.current === finish) {
            resolverRef.current = null;
          }
          resolve();
        };

        resolverRef.current = finish;

        try {
          const utterance = new window.SpeechSynthesisUtterance(text);
          const voice = pickVoice(voicesRef.current, replyLang);
          if (voice) {
            utterance.voice = voice;
            utterance.lang = voice.lang;
          } else {
            utterance.lang = "en-IN";
          }
          utterance.rate = 0.95;
          utterance.pitch = 1;
          utterance.onend = finish;
          utterance.onerror = finish;

          const timeoutMs = Math.max(4000, text.length * 90);
          safetyTimerRef.current = setTimeout(finish, timeoutMs);

          window.speechSynthesis.speak(utterance);
        } catch {
          finish();
        }
      });
    },
    [supported, stop]
  );

  useEffect(() => {
    return () => {
      stop();
    };
  }, [stop]);

  return {
    supported,
    speak,
    stop,
  };
}
