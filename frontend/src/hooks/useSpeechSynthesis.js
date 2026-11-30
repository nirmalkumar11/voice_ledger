import { useCallback, useEffect, useRef } from "react";

/**
 * AWS Polly TTS endpoint (Text → S3 MP3 URL).
 * POST { text } → { audioUrl: "https://s3.../speech-xxx.mp3" }
 * Falls back to browser SpeechSynthesis if this fails or is unavailable.
 */
const AWS_TTS_URL =
  import.meta.env.VITE_AWS_TTS_URL ||
  "https://v0l53lubr4.execute-api.ap-south-1.amazonaws.com/prod/tts";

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
 * Speak text using AWS Polly TTS API (primary) with browser SpeechSynthesis
 * as fallback. Returns a Promise that resolves when audio finishes playing.
 *
 * @param {string} text - Text to speak
 * @param {AbortSignal} signal - Abort signal for cancellation
 * @returns {Promise<void>}
 */
async function speakViaAwsTts(text, signal) {
  // POST text to AWS TTS endpoint
  const res = await fetch(AWS_TTS_URL, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
    signal,
  });

  if (!res.ok) {
    throw new Error(`AWS TTS HTTP ${res.status}`);
  }

  const data = await res.json();
  const audioUrl = data.audioUrl || data.audio_url || data.url;
  if (!audioUrl) {
    throw new Error("AWS TTS: no audioUrl in response");
  }

  // Play the returned MP3 via HTMLAudioElement
  return new Promise((resolve, reject) => {
    const audio = new Audio(audioUrl);
    audio.crossOrigin = "anonymous";

    const cleanup = () => {
      audio.onended = null;
      audio.onerror = null;
    };

    // Handle abort: pause and resolve cleanly
    if (signal) {
      signal.addEventListener("abort", () => {
        cleanup();
        audio.pause();
        resolve();
      });
    }

    audio.onended = () => {
      cleanup();
      resolve();
    };

    audio.onerror = (e) => {
      cleanup();
      reject(new Error(`Audio play error: ${e?.message || "unknown"}`));
    };

    audio.play().catch((err) => {
      cleanup();
      reject(err);
    });
  });
}

/**
 * Speech Synthesis hook.
 *
 * Primary: AWS Polly TTS API (high quality, Hindi/English natural voice).
 * Fallback: Browser SpeechSynthesis (works offline / when AWS fails).
 *
 * Exposes: { supported, speak(text, {replyLang, enabled}), stop }
 */
export default function useSpeechSynthesis() {
  const browserSupported =
    typeof window !== "undefined" &&
    "speechSynthesis" in window &&
    typeof window.SpeechSynthesisUtterance !== "undefined";

  // We're always "supported" because browser fallback is available
  const supported = true;

  const voicesRef = useRef([]);
  const safetyTimerRef = useRef(null);
  const resolverRef = useRef(null);
  const abortControllerRef = useRef(null);

  const refreshVoices = useCallback(() => {
    if (!browserSupported) return;
    try {
      voicesRef.current = window.speechSynthesis.getVoices() || [];
    } catch {
      voicesRef.current = [];
    }
  }, [browserSupported]);

  useEffect(() => {
    if (!browserSupported) return undefined;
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
  }, [browserSupported, refreshVoices]);

  const stop = useCallback(() => {
    // Cancel AWS TTS in-flight fetch or audio playback
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }

    // Cancel safety timer
    if (safetyTimerRef.current) {
      clearTimeout(safetyTimerRef.current);
      safetyTimerRef.current = null;
    }

    // Cancel browser synthesis
    if (browserSupported) {
      try {
        window.speechSynthesis.cancel();
      } catch {
        // Ignore
      }
    }

    // Resolve any pending promise
    if (resolverRef.current) {
      const resolve = resolverRef.current;
      resolverRef.current = null;
      resolve();
    }
  }, [browserSupported]);

  /**
   * Fallback: browser SpeechSynthesis
   */
  const speakViaBrowser = useCallback(
    (text, replyLang) => {
      if (!browserSupported) return Promise.resolve();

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
    [browserSupported, stop]
  );

  const speak = useCallback(
    async (text, { replyLang = "hinglish", enabled = true } = {}) => {
      if (!enabled || !text) {
        return;
      }

      // Stop any currently playing speech first
      stop();

      // Create abort controller for this speak session
      const ac = new AbortController();
      abortControllerRef.current = ac;

      let settled = false;
      const finishSession = () => {
        if (settled) return;
        settled = true;
        if (abortControllerRef.current === ac) {
          abortControllerRef.current = null;
        }
      };

      try {
        // Try AWS Polly TTS first
        await speakViaAwsTts(text, ac.signal);
        finishSession();
      } catch (awsErr) {
        // If aborted (user stopped), don't fall back
        if (awsErr?.name === "AbortError" || ac.signal.aborted) {
          finishSession();
          return;
        }

        // AWS TTS failed — fall back to browser synthesis
        console.warn("[useSpeechSynthesis] AWS TTS failed, using browser fallback:", awsErr.message);
        finishSession();

        // speakViaBrowser manages its own stop/resolver
        await speakViaBrowser(text, replyLang);
      }
    },
    [speakViaBrowser, stop]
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
