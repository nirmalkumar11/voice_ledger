import { useCallback, useEffect, useRef } from "react";
import * as api from "../api";
import { ACTIONS } from "../state";
import useSpeechRecognition from "./useSpeechRecognition";
import useSpeechSynthesis from "./useSpeechSynthesis";

/**
 * Voice and transaction dialogue state machine.
 * Owns phase transitions (idle / listening / thinking / speaking),
 * transcript parsing, Confirm/Cancel calls, read-back, and auto-listen.
 */
export default function useVoiceFlow(state, dispatch, { onConfirmed } = {}) {
  const recognition = useSpeechRecognition();
  const synthesis = useSpeechSynthesis();

  // Refs prevent stale closures across async speech & timer callbacks
  const stateRef = useRef(state);
  stateRef.current = state;

  const autoListenTimerRef = useRef(null);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      if (autoListenTimerRef.current) {
        clearTimeout(autoListenTimerRef.current);
      }
    };
  }, []);

  const clearAutoListenTimer = useCallback(() => {
    if (autoListenTimerRef.current) {
      clearTimeout(autoListenTimerRef.current);
      autoListenTimerRef.current = null;
    }
  }, []);

  const startListeningRef = useRef(null);

  const speakAndMaybeListen = useCallback(
    async (text, shouldAutoListen) => {
      const current = stateRef.current;
      if (text && current.settings.voiceReplies && synthesis.supported) {
        dispatch({ type: ACTIONS.SET_PHASE, payload: "speaking" });
        await synthesis.speak(text, {
          replyLang: current.settings.replyLang,
          enabled: current.settings.voiceReplies,
        });
      }

      if (!mountedRef.current) return;

      const latest = stateRef.current;
      const canAutoListen =
        shouldAutoListen &&
        recognition.supported &&
        latest.settings.autoListen &&
        !latest.sessionAutoListenDisabled &&
        latest.usedMicInSession;

      if (canAutoListen) {
        clearAutoListenTimer();
        autoListenTimerRef.current = setTimeout(() => {
          if (!mountedRef.current) return;
          if (!stateRef.current.inFlight && stateRef.current.phase !== "listening") {
            startListeningRef.current?.({ auto: true });
          }
        }, 500); // 500ms: enough for Chrome speechSynthesis to fully release the mic
      } else {
        dispatch({ type: ACTIONS.SET_PHASE, payload: "idle" });
      }
    },
    [clearAutoListenTimer, dispatch, recognition.supported, synthesis]
  );

  const handleTranscript = useCallback(
    async (text, { fromVoice = false } = {}) => {
      const trimmed = text.trim();
      const current = stateRef.current;
      if (!trimmed || current.inFlight) return;

      clearAutoListenTimer();
      synthesis.stop();

      if (fromVoice) {
        dispatch({ type: ACTIONS.SET_USED_MIC, payload: true });
      }

      dispatch({ type: ACTIONS.SET_LAST_TRANSCRIPT, payload: trimmed });
      dispatch({ type: ACTIONS.SET_PHASE, payload: "thinking" });
      dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: true });

      let shouldAutoListen = false;
      let speakText = "";

      try {
        const res = await api.parse(
          trimmed,
          current.pendingId,
          current.settings.replyLang
        );

        if (res.note === "pending_expired") {
          dispatch({ type: ACTIONS.CLEAR_PENDING });
          dispatch({
            type: ACTIONS.SET_BANNER,
            payload: {
              type: "info",
              text: "Woh entry purani ho gayi, dobara boliye.",
            },
          });
        }

        if (res.speak_text) {
          speakText = res.speak_text;
          dispatch({ type: ACTIONS.SET_LAST_SPEAK, payload: res.speak_text });
        }

        if (res.status === "ok") {
          dispatch({
            type: ACTIONS.SET_PREVIEW,
            payload: { pendingId: res.pending_id, preview: res.preview },
          });
          shouldAutoListen = true;
        } else if (res.status === "needs_clarification") {
          dispatch({
            type: ACTIONS.SET_CLARIFICATION,
            payload: {
              pendingId: res.pending_id,
              clarification: {
                question: res.question,
                options: res.options || null,
              },
            },
          });
          shouldAutoListen = true;
        } else if (res.status === "confirmed") {
          dispatch({ type: ACTIONS.CLEAR_PENDING });
          dispatch({
            type: ACTIONS.SET_BANNER,
            payload: { type: "success", text: "Save ho gaya" },
          });
          onConfirmed?.();
        } else if (res.status === "cancelled") {
          dispatch({ type: ACTIONS.CLEAR_PENDING });
          dispatch({
            type: ACTIONS.SET_BANNER,
            payload: { type: "info", text: "Cancel kar diya" },
          });
        } else if (res.status === "answer") {
          dispatch({
            type: ACTIONS.SET_ANSWER,
            payload: { intent: res.intent, data: res.answer },
          });
        } else if (res.status === "error") {
          if (res.code === "unclear_answer") {
            dispatch({ type: ACTIONS.CLEAR_PENDING });
          }
          dispatch({
            type: ACTIONS.SET_BANNER,
            payload: {
              type: "error",
              text: res.speak_text || res.message || "Error",
            },
          });
        }
      } catch (err) {
        if (err.network) {
          dispatch({
            type: ACTIONS.SET_BANNER,
            payload: {
              type: "error",
              text: "Server se connect nahi ho paya. Thodi der me dobara try karein.",
            },
          });
        } else {
          dispatch({
            type: ACTIONS.SET_BANNER,
            payload: {
              type: "error",
              text: err.body?.speak_text || err.message || "Request failed",
            },
          });
        }
      } finally {
        dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: false });
      }

      await speakAndMaybeListen(speakText, shouldAutoListen);
    },
    [clearAutoListenTimer, dispatch, onConfirmed, speakAndMaybeListen, synthesis]
  );

  const startListening = useCallback(
    ({ auto = false } = {}) => {
      const current = stateRef.current;
      if (!recognition.supported || current.inFlight) return;

      clearAutoListenTimer();
      synthesis.stop();

      if (!auto) {
        dispatch({ type: ACTIONS.SET_USED_MIC, payload: true });
      }

      dispatch({ type: ACTIONS.SET_PHASE, payload: "listening" });
      dispatch({ type: ACTIONS.SET_INTERIM, payload: "" });

      const started = recognition.start({
        lang: current.settings.micLang,
        auto,
        onInterim: (interim) => {
          dispatch({ type: ACTIONS.SET_INTERIM, payload: interim });
        },
        onFinal: (finalText) => {
          handleTranscript(finalText, { fromVoice: true });
        },
        onError: (err) => {
          dispatch({ type: ACTIONS.SET_INTERIM, payload: "" });
          dispatch({ type: ACTIONS.SET_PHASE, payload: "idle" });
          if (err.disableAutoListen) {
            dispatch({ type: ACTIONS.DISABLE_SESSION_AUTO_LISTEN });
          }
          dispatch({
            type: ACTIONS.SET_BANNER,
            payload: { type: "error", text: err.message },
          });
        },
        onEndNoResult: (msg) => {
          dispatch({ type: ACTIONS.SET_INTERIM, payload: "" });
          dispatch({ type: ACTIONS.SET_PHASE, payload: "idle" });
          if (msg) {
            dispatch({
              type: ACTIONS.SET_BANNER,
              payload: { type: "info", text: msg },
            });
          }
        },
      });

      if (!started) {
        dispatch({ type: ACTIONS.SET_PHASE, payload: "idle" });
      }
    },
    [clearAutoListenTimer, dispatch, handleTranscript, recognition, synthesis]
  );

  startListeningRef.current = startListening;

  const toggleMic = useCallback(() => {
    const current = stateRef.current;
    if (!recognition.supported || current.inFlight) return;

    if (current.phase === "listening") {
      // Stop listening – onEndNoResult(null) will be called by the hook,
      // which already resets phase to idle via onEndNoResult handler.
      // We also force-reset here in case onend fires before our handler.
      recognition.stop();
      dispatch({ type: ACTIONS.SET_INTERIM, payload: "" });
      dispatch({ type: ACTIONS.SET_PHASE, payload: "idle" });
      return;
    }

    // Barge-in when speaking: cancel TTS and start listening immediately
    if (current.phase === "speaking") {
      synthesis.stop();
      startListening({ auto: false });
      return;
    }

    startListening({ auto: false });
  }, [dispatch, recognition, startListening, synthesis]);

  const handleConfirm = useCallback(async () => {
    const current = stateRef.current;
    if (!current.pendingId || current.inFlight) return;

    clearAutoListenTimer();
    recognition.abort();
    synthesis.stop();

    dispatch({ type: ACTIONS.SET_PHASE, payload: "thinking" });
    dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: true });

    let speakText = "";
    try {
      const res = await api.confirm(current.pendingId);
      if (res.speak_text) {
        speakText = res.speak_text;
        dispatch({ type: ACTIONS.SET_LAST_SPEAK, payload: res.speak_text });
      }
      dispatch({ type: ACTIONS.CLEAR_PENDING });
      dispatch({
        type: ACTIONS.SET_BANNER,
        payload: { type: "success", text: "Save ho gaya" },
      });
      onConfirmed?.();
    } catch (err) {
      if (err.network) {
        dispatch({
          type: ACTIONS.SET_BANNER,
          payload: {
            type: "error",
            text: "Server se connect nahi ho paya. Thodi der me dobara try karein.",
          },
        });
      } else if (err.httpStatus === 404 || err.httpStatus === 410) {
        dispatch({ type: ACTIONS.CLEAR_PENDING });
        dispatch({
          type: ACTIONS.SET_BANNER,
          payload: {
            type: "info",
            text: "Woh entry purani ho gayi, dobara boliye.",
          },
        });
      } else if (err.httpStatus === 409) {
        dispatch({
          type: ACTIONS.SET_BANNER,
          payload: {
            type: "info",
            text: "Pehle sawaal ka jawab dijiye.",
          },
        });
      } else {
        dispatch({
          type: ACTIONS.SET_BANNER,
          payload: {
            type: "error",
            text: err.body?.speak_text || err.message || "Confirm failed",
          },
        });
      }
    } finally {
      dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: false });
    }

    await speakAndMaybeListen(speakText, false);
  }, [clearAutoListenTimer, dispatch, onConfirmed, recognition, speakAndMaybeListen, synthesis]);

  const handleCancel = useCallback(async () => {
    const current = stateRef.current;
    if (!current.pendingId || current.inFlight) return;

    clearAutoListenTimer();
    recognition.abort();
    synthesis.stop();

    dispatch({ type: ACTIONS.SET_PHASE, payload: "thinking" });
    dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: true });

    let speakText = "";
    try {
      const res = await api.cancel(current.pendingId);
      if (res.speak_text) {
        speakText = res.speak_text;
        dispatch({ type: ACTIONS.SET_LAST_SPEAK, payload: res.speak_text });
      }
      dispatch({ type: ACTIONS.CLEAR_PENDING });
      dispatch({
        type: ACTIONS.SET_BANNER,
        payload: { type: "info", text: "Cancel kar diya" },
      });
    } catch (err) {
      if (err.network) {
        dispatch({
          type: ACTIONS.SET_BANNER,
          payload: {
            type: "error",
            text: "Server se connect nahi ho paya. Thodi der me dobara try karein.",
          },
        });
      } else if (err.httpStatus === 404 || err.httpStatus === 410) {
        dispatch({ type: ACTIONS.CLEAR_PENDING });
        dispatch({
          type: ACTIONS.SET_BANNER,
          payload: {
            type: "info",
            text: "Woh entry purani ho gayi, dobara boliye.",
          },
        });
      } else {
        dispatch({
          type: ACTIONS.SET_BANNER,
          payload: {
            type: "error",
            text: err.body?.speak_text || err.message || "Cancel failed",
          },
        });
      }
    } finally {
      dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: false });
    }

    await speakAndMaybeListen(speakText, false);
  }, [clearAutoListenTimer, dispatch, recognition, speakAndMaybeListen, synthesis]);

  const speakSummaryText = useCallback(
    async (text) => {
      if (!text) return;
      await speakAndMaybeListen(text, false);
    },
    [speakAndMaybeListen]
  );

  return {
    voiceSupported: recognition.supported,
    toggleMic,
    handleTranscript,
    handleConfirm,
    handleCancel,
    speakSummaryText,
  };
}
