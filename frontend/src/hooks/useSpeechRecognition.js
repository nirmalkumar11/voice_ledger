import { useCallback, useEffect, useRef } from "react";

function getSpeechRecognitionCtor() {
  if (typeof window === "undefined") return null;
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

const SHORT_REPLY_RE =
  /^(haan|ha|han|haa|haan ji|ha ji|yes|yeah|ok|okay|sahi|theek|thik|theek hai|nahi|nahin|no|cancel|हाँ|हां|हाँ जी|हां जी|जी|नहीं|नही|ना)$/i;

/**
 * Append a segment to an accumulated transcript while avoiding duplicate overlaps
 * sometimes emitted by Android Chrome Web Speech API in continuous mode.
 */
function appendSegment(accumulated, segment) {
  const seg = (segment || "").trim();
  if (!seg) return accumulated;
  if (!accumulated) return seg;
  const accLower = accumulated.toLowerCase();
  const segLower = seg.toLowerCase();
  if (accLower === segLower || accLower.endsWith(" " + segLower)) {
    return accumulated;
  }
  if (segLower.startsWith(accLower)) {
    return seg;
  }
  return `${accumulated} ${seg}`.trim();
}

/**
 * Build combined primary transcript, alternative full transcripts, and interim tail
 * across ALL results in a SpeechRecognitionResultList.
 */
function collectResults(results) {
  let finalText = "";
  let interimText = "";
  const segmentAlts = [];

  for (let i = 0; i < results.length; i += 1) {
    const res = results[i];
    const top = res[0]?.transcript?.trim() || "";
    if (!top) continue;

    if (res.isFinal) {
      finalText = appendSegment(finalText, top);
      const alts = [];
      for (let a = 0; a < res.length; a += 1) {
        const alt = res[a]?.transcript?.trim();
        if (alt && !alts.includes(alt)) {
          alts.push(alt);
        }
      }
      segmentAlts.push(alts.length > 0 ? alts : [top]);
    } else {
      interimText = appendSegment(interimText, top);
    }
  }

  // Combine segment alternatives into full-utterance candidate strings (up to 5).
  let candidates = [];
  if (segmentAlts.length > 0) {
    candidates = segmentAlts[0].slice(0, 5);
    for (let s = 1; s < segmentAlts.length; s += 1) {
      const nextSegs = segmentAlts[s];
      const nextPrimary = nextSegs[0];
      const updated = [];
      for (const base of candidates) {
        updated.push(appendSegment(base, nextPrimary));
      }
      for (let a = 1; a < nextSegs.length && updated.length < 5; a += 1) {
        updated.push(appendSegment(candidates[0], nextSegs[a]));
      }
      candidates = updated;
    }
  }

  const displayLive = appendSegment(finalText, interimText);
  return {
    finalText,
    interimText,
    displayLive,
    candidates,
  };
}

/**
 * Browser Web Speech API speech-to-text hook.
 *
 * Uses continuous=true with a smart speech-end pause timer so natural pauses
 * between customer name, items, and quantities don't cut off the sentence,
 * while still finalizing quickly after the user finishes speaking.
 */
export default function useSpeechRecognition() {
  const ctor = getSpeechRecognitionCtor();
  const supported = Boolean(ctor);

  const recognitionRef = useRef(null);
  const noSpeechTimerRef = useRef(null);
  const endDebounceTimerRef = useRef(null);
  const manualStopRef = useRef(false);
  const finalHandledRef = useRef(false);
  const retriedLangRef = useRef(false);

  const clearTimers = useCallback(() => {
    if (noSpeechTimerRef.current) {
      clearTimeout(noSpeechTimerRef.current);
      noSpeechTimerRef.current = null;
    }
    if (endDebounceTimerRef.current) {
      clearTimeout(endDebounceTimerRef.current);
      endDebounceTimerRef.current = null;
    }
  }, []);

  const stop = useCallback(() => {
    clearTimers();
    manualStopRef.current = true;
    const rec = recognitionRef.current;
    if (rec) {
      try {
        rec.stop();
      } catch {
        // Ignore if already stopped
      }
    }
  }, [clearTimers]);

  const abort = useCallback(() => {
    clearTimers();
    manualStopRef.current = true;
    finalHandledRef.current = true;
    const rec = recognitionRef.current;
    if (rec) {
      try {
        rec.abort();
      } catch {
        // Ignore
      }
      recognitionRef.current = null;
    }
  }, [clearTimers]);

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

      if (recognitionRef.current) {
        try {
          recognitionRef.current.abort();
        } catch {
          // Ignore
        }
        recognitionRef.current = null;
      }

      clearTimers();
      manualStopRef.current = false;
      finalHandledRef.current = false;

      const launch = (useLang) => {
        const rec = new Recognition();
        rec.lang = useLang;
        rec.interimResults = true;
        rec.continuous = true;
        rec.maxAlternatives = 5;

        let latestFinal = "";
        let latestInterim = "";
        let latestCandidates = [];
        let heardAnySpeech = false;

        const commitAndStop = () => {
          if (finalHandledRef.current) return;
          clearTimers();

          const full = appendSegment(latestFinal, latestInterim).trim();
          const finalCandidates = [];
          for (const c of latestCandidates) {
            const merged = latestInterim ? appendSegment(c, latestInterim) : c;
            if (merged && !finalCandidates.includes(merged)) {
              finalCandidates.push(merged);
            }
          }
          if (full && !finalCandidates.includes(full)) {
            finalCandidates.unshift(full);
          }

          if (finalCandidates.length === 0) {
            return;
          }

          finalHandledRef.current = true;
          try {
            rec.stop();
          } catch {
            // Ignore
          }
          onFinal?.(finalCandidates);
        };

        const scheduleEndDebounce = (delayMs) => {
          if (endDebounceTimerRef.current) {
            clearTimeout(endDebounceTimerRef.current);
          }
          endDebounceTimerRef.current = setTimeout(() => {
            commitAndStop();
          }, delayMs);
        };

        rec.onresult = (event) => {
          if (finalHandledRef.current) return;

          if (noSpeechTimerRef.current) {
            clearTimeout(noSpeechTimerRef.current);
            noSpeechTimerRef.current = null;
          }

          const { finalText, interimText, displayLive, candidates } =
            collectResults(event.results);

          latestFinal = finalText;
          latestInterim = interimText;
          latestCandidates = candidates;

          if (displayLive) {
            heardAnySpeech = true;
            onInterim?.(displayLive);
          }

          // Commit fast for crisp 1-word answers like "haan"/"nahi" when finalized;
          // otherwise wait 1400ms after last speech activity so natural pauses work.
          if (finalText && !interimText && SHORT_REPLY_RE.test(finalText)) {
            scheduleEndDebounce(450);
          } else if (displayLive) {
            scheduleEndDebounce(1400);
          }
        };

        rec.onerror = (event) => {
          clearTimers();
          const code = event?.error || "";

          if (code === "aborted") {
            return;
          }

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

          // If we already captured spoken text before a trailing error, deliver it!
          const captured = appendSegment(latestFinal, latestInterim).trim();
          if (captured && !finalHandledRef.current) {
            commitAndStop();
            return;
          }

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
              message: `Mic error (${code}). Dobara try karein.`,
            });
          }
        };

        rec.onend = () => {
          clearTimers();
          if (recognitionRef.current === rec) {
            recognitionRef.current = null;
          }

          if (finalHandledRef.current) {
            return;
          }

          // If Chrome ended (via manual stop or natural end) and we have speech, commit it!
          const captured = appendSegment(latestFinal, latestInterim).trim();
          if (captured) {
            const finalCandidates = [];
            for (const c of latestCandidates) {
              const merged = latestInterim
                ? appendSegment(c, latestInterim)
                : c;
              if (merged && !finalCandidates.includes(merged)) {
                finalCandidates.push(merged);
              }
            }
            if (!finalCandidates.includes(captured)) {
              finalCandidates.unshift(captured);
            }
            finalHandledRef.current = true;
            onFinal?.(finalCandidates);
            return;
          }

          if (!manualStopRef.current && !heardAnySpeech) {
            onEndNoResult?.("Kuch sunai nahi diya. Dobara try karein.");
          } else {
            onEndNoResult?.(null);
          }
        };

        recognitionRef.current = rec;
        try {
          rec.start();
          const initialWaitMs = auto ? 8000 : 10000;
          noSpeechTimerRef.current = setTimeout(() => {
            if (heardAnySpeech || finalHandledRef.current) return;
            manualStopRef.current = false;
            try {
              rec.stop();
            } catch {
              // Ignore
            }
            if (!finalHandledRef.current) {
              finalHandledRef.current = true;
              onEndNoResult?.("Kuch sunai nahi diya. Dobara try karein.");
            }
          }, initialWaitMs);
          return true;
        } catch {
          recognitionRef.current = null;
          clearTimers();
          return false;
        }
      };

      retriedLangRef.current = false;
      return launch(lang);
    },
    [clearTimers]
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
