import { useCallback, useEffect, useRef } from "react";
import * as api from "../api";
import { ACTIONS } from "../state";
import useCustomSTT from "./useCustomSTT";
import useSpeechRecognition from "./useSpeechRecognition"; // browser fallback
import useSpeechSynthesis from "./useSpeechSynthesis";

const CONFIRM_CANCEL_EXACT = new Set([
  "haan",
  "ha",
  "han",
  "haa",
  "haan ji",
  "ha ji",
  "hanji",
  "yes",
  "yeah",
  "ok",
  "okay",
  "sahi",
  "theek",
  "thik",
  "theek hai",
  "kar do",
  "save",
  "confirm",
  "हाँ",
  "हां",
  "हाँ जी",
  "हां जी",
  "जी",
  "सही",
  "ठीक",
  "ठीक है",
  "कर दो",
  "nahi",
  "nahin",
  "no",
  "cancel",
  "rehne do",
  "mat karo",
  "chhodo",
  "नहीं",
  "नही",
  "ना",
  "रहने दो",
  "मत करो",
  "कैंसिल",
  "छोड़ो",
]);

const DOMAIN_HINTS = [
  "kilo",
  "kg",
  "gram",
  "gm",
  "litre",
  "liter",
  "packet",
  "piece",
  "dozen",
  "udhaar",
  "udhar",
  "cash",
  "khate",
  "khata",
  "baaki",
  "baki",
  "hisaab",
  "hisab",
  "rupaye",
  "rupees",
  "diye",
  "diya",
  "aaj",
  "chawal",
  "atta",
  "cheeni",
  "namak",
  "tel",
  "dal",
  "chai",
  "doodh",
  "parle",
  "maggi",
  "sabun",
  "haldi",
  "jeera",
  "mirch",
  "aloo",
  "pyaaz",
  "tamatar",
  "anda",
  "bread",
  "surf",
  "किलो",
  "ग्राम",
  "लीटर",
  "पैकेट",
  "उधार",
  "खाते",
  "बाकी",
  "हिसाब",
  "रुपये",
  "दिए",
  "चावल",
  "आटा",
  "चीनी",
  "नमक",
  "तेल",
  "दाल",
  "दूध",
];

function pickBestAlternative(candidates, { hasPending, customerNames }) {
  if (!Array.isArray(candidates) || candidates.length === 0) return "";
  if (candidates.length === 1) return candidates[0];

  let bestText = candidates[0];
  let bestScore = -1;

  for (let idx = 0; idx < candidates.length; idx += 1) {
    const text = (candidates[idx] || "").trim();
    if (!text) continue;
    const lower = text.toLowerCase();

    let score = (candidates.length - idx) * 1.5;

    if (hasPending && CONFIRM_CANCEL_EXACT.has(lower)) {
      score += 20;
    }
    if (/\d/.test(lower)) {
      score += 4;
    }
    for (const hint of DOMAIN_HINTS) {
      if (lower.includes(hint)) {
        score += 3;
      }
    }
    for (const cname of customerNames) {
      if (cname && lower.includes(cname)) {
        score += 5;
      }
    }

    if (score > bestScore) {
      bestScore = score;
      bestText = text;
    }
  }

  return bestText;
}

/**
 * Voice and transaction dialogue state machine.
 * Supports both classic single-utterance preview/confirm flow and
 * continuous "New Bill" open-bill accumulation sessions.
 */
export default function useVoiceFlow(state, dispatch, { onConfirmed, onCustomersRefresh, onCatalogRefresh } = {}) {
  // Primary: AWS Transcribe (MediaRecorder → S3 → Transcribe → text)
  const customSTT = useCustomSTT();
  // Fallback: browser Web Speech API (used only if MediaRecorder not supported)
  const browserSTT = useSpeechRecognition();
  // Pick whichever is supported — customSTT preferred for accuracy
  const recognition = customSTT.supported ? customSTT : browserSTT;
  const synthesis = useSpeechSynthesis();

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
        }, 500);
      } else {
        dispatch({ type: ACTIONS.SET_PHASE, payload: "idle" });
      }
    },
    [clearAutoListenTimer, dispatch, recognition.supported, synthesis]
  );

  const handleTranscript = useCallback(
    async (text, { fromVoice = false } = {}) => {
      const trimmed = (text || "").trim();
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
        // If an Open Bill session is active, route spoken products straight into it
        if (current.activeBill) {
          const res = await api.speakIntoBill(
            current.activeBill.id,
            trimmed,
            current.activeBillPendingId,
            current.settings.replyLang
          );

          if (res.speak_text) {
            speakText = res.speak_text;
            dispatch({ type: ACTIONS.SET_LAST_SPEAK, payload: res.speak_text });
          }

          const syncCustomerFromBill = (bill) => {
            if (!bill?.customer_id) return;
            const known = (stateRef.current.customers || []).some(
              (c) => String(c.id) === String(bill.customer_id)
            );
            if (!known) {
              dispatch({
                type: ACTIONS.SET_CUSTOMERS,
                payload: [
                  ...(stateRef.current.customers || []),
                  {
                    id: bill.customer_id,
                    name: bill.customer_name || `Customer #${bill.customer_id}`,
                    phone: null,
                    balance: 0,
                  },
                ],
              });
              onCustomersRefresh?.();
            }
          };

          if (res.status === "ok") {
            syncCustomerFromBill(res.bill);
            dispatch({ type: ACTIONS.SET_ACTIVE_BILL, payload: res.bill });
            dispatch({
              type: ACTIONS.SET_ACTIVE_BILL_PENDING,
              payload: { pendingId: null, clarification: null },
            });
            if (Array.isArray(res.added) && res.added.length > 0) {
              onCatalogRefresh?.();
            }
            shouldAutoListen = true;
          } else if (res.status === "needs_clarification") {
            if (res.bill) {
              syncCustomerFromBill(res.bill);
              dispatch({ type: ACTIONS.SET_ACTIVE_BILL, payload: res.bill });
            }
            dispatch({
              type: ACTIONS.SET_ACTIVE_BILL_PENDING,
              payload: {
                pendingId: res.pending_id,
                clarification: {
                  question: res.question,
                  options: res.options || null,
                },
              },
            });
            shouldAutoListen = true;
          } else if (res.status === "closed") {
            dispatch({ type: ACTIONS.SET_ACTIVE_BILL, payload: null });
            dispatch({
              type: ACTIONS.SET_ACTIVE_BILL_PENDING,
              payload: { pendingId: null, clarification: null },
            });
            dispatch({
              type: ACTIONS.SET_BANNER,
              payload: { type: "success", text: "Bill save ho gaya" },
            });
            onConfirmed?.();
          } else if (res.status === "error") {
            // Keep pending clarification alive on unclear_answer so user's next reply still answers it
            if (res.code !== "unclear_answer") {
              dispatch({
                type: ACTIONS.SET_ACTIVE_BILL_PENDING,
                payload: { pendingId: null, clarification: null },
              });
            }
            dispatch({
              type: ACTIONS.SET_BANNER,
              payload: {
                type: "error",
                text: res.speak_text || res.message || "Samajh nahi aaya",
              },
            });
            shouldAutoListen = true;
          }
        } else {
          // Standard single-utterance flow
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
            if (
              res.code === "unclear_answer" ||
              res.code === "customer_not_found" ||
              res.code === "pending_expired"
            ) {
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
    [clearAutoListenTimer, dispatch, onCatalogRefresh, onConfirmed, onCustomersRefresh, speakAndMaybeListen, synthesis]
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
        onFinal: (alternatives) => {
          const latest = stateRef.current;
          const customerNames = (latest.customers || [])
            .map((c) => (c.name || "").toLowerCase().split(" ")[0])
            .filter(Boolean);
          const chosen = Array.isArray(alternatives)
            ? pickBestAlternative(alternatives, {
                hasPending: Boolean(latest.pendingId || latest.activeBillPendingId),
                customerNames,
              })
            : alternatives;
          const trimmedChosen = (chosen || "").trim();
          if (trimmedChosen) {
            dispatch({ type: ACTIONS.SET_TYPED_TEXT, payload: trimmedChosen });
          }
          handleTranscript(trimmedChosen, { fromVoice: true });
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
      recognition.stop();
      return;
    }

    if (current.phase === "speaking") {
      synthesis.stop();
      startListening({ auto: false });
      return;
    }

    startListening({ auto: false });
  }, [recognition, startListening, synthesis]);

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
    if (current.inFlight) return;

    // If clarifying inside an active open bill, simply cancel the clarification
    if (current.activeBill && current.activeBillPendingId) {
      dispatch({
        type: ACTIONS.SET_ACTIVE_BILL_PENDING,
        payload: { pendingId: null, clarification: null },
      });
      return;
    }

    if (!current.pendingId) return;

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

  const openNewBill = useCallback(async () => {
    const current = stateRef.current;
    if (current.inFlight) return;
    clearAutoListenTimer();
    recognition.abort();
    synthesis.stop();
    dispatch({ type: ACTIONS.CLEAR_PENDING });
    dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: true });

    try {
      const bill = await api.openBill({ payment_type: "cash" });
      dispatch({ type: ACTIONS.SET_ACTIVE_BILL, payload: bill });
      dispatch({
        type: ACTIONS.SET_BANNER,
        payload: {
          type: "info",
          text: `Bill #${bill.id} open hai. Products boliye, phir Close & Save dabaiye.`,
        },
      });
      onConfirmed?.();
    } catch (err) {
      dispatch({
        type: ACTIONS.SET_BANNER,
        payload: {
          type: "error",
          text: err.body?.message || err.message || "Bill open nahi ho paya",
        },
      });
    } finally {
      dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: false });
    }
  }, [clearAutoListenTimer, dispatch, onConfirmed, recognition, synthesis]);

  const closeActiveBill = useCallback(async () => {
    const current = stateRef.current;
    if (!current.activeBill || current.inFlight) return;
    clearAutoListenTimer();
    recognition.abort();
    synthesis.stop();

    dispatch({ type: ACTIONS.SET_PHASE, payload: "thinking" });
    dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: true });

    let speakText = "";
    try {
      const res = await api.closeBill(
        current.activeBill.id,
        current.settings.replyLang
      );
      speakText = res.speak_text || "";
      if (speakText) {
        dispatch({ type: ACTIONS.SET_LAST_SPEAK, payload: speakText });
      }
      dispatch({ type: ACTIONS.SET_ACTIVE_BILL, payload: null });
      dispatch({
        type: ACTIONS.SET_ACTIVE_BILL_PENDING,
        payload: { pendingId: null, clarification: null },
      });
      dispatch({
        type: ACTIONS.SET_BANNER,
        payload: { type: "success", text: "Bill save ho gaya" },
      });
      onConfirmed?.();
    } catch (err) {
      dispatch({
        type: ACTIONS.SET_BANNER,
        payload: {
          type: "error",
          text:
            err.body?.message ||
            err.message ||
            "Bill close karne se pehle kam se kam ek product add karein.",
        },
      });
    } finally {
      dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: false });
    }

    await speakAndMaybeListen(speakText, false);
  }, [clearAutoListenTimer, dispatch, onConfirmed, recognition, speakAndMaybeListen, synthesis]);

  const discardActiveBill = useCallback(async () => {
    const current = stateRef.current;
    if (!current.activeBill || current.inFlight) return;
    clearAutoListenTimer();
    recognition.abort();
    synthesis.stop();
    dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: true });

    try {
      await api.discardBill(current.activeBill.id);
      dispatch({ type: ACTIONS.SET_ACTIVE_BILL, payload: null });
      dispatch({
        type: ACTIONS.SET_ACTIVE_BILL_PENDING,
        payload: { pendingId: null, clarification: null },
      });
      dispatch({
        type: ACTIONS.SET_BANNER,
        payload: { type: "info", text: "Open bill cancel kar diya" },
      });
      onConfirmed?.();
    } catch (err) {
      dispatch({
        type: ACTIONS.SET_BANNER,
        payload: {
          type: "error",
          text: err.body?.message || err.message || "Discard failed",
        },
      });
    } finally {
      dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: false });
    }
  }, [clearAutoListenTimer, dispatch, onConfirmed, recognition, synthesis]);

  const updateActiveBillMeta = useCallback(
    async (patch) => {
      const current = stateRef.current;
      if (!current.activeBill || current.inFlight) return;
      dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: true });
      try {
        const updated = await api.updateBill(current.activeBill.id, patch);
        dispatch({ type: ACTIONS.SET_ACTIVE_BILL, payload: updated });
      } catch (err) {
        dispatch({
          type: ACTIONS.SET_BANNER,
          payload: {
            type: "error",
            text: err.body?.message || err.message || "Update failed",
          },
        });
      } finally {
        dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: false });
      }
    },
    [dispatch]
  );

  const addManualItemToActiveBill = useCallback(
    async (itemInput) => {
      const current = stateRef.current;
      if (!current.activeBill || current.inFlight) return;
      dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: true });
      try {
        const updated = await api.addBillItem(current.activeBill.id, itemInput);
        dispatch({ type: ACTIONS.SET_ACTIVE_BILL, payload: updated });
      } catch (err) {
        dispatch({
          type: ACTIONS.SET_BANNER,
          payload: {
            type: "error",
            text: err.body?.message || err.message || "Item add failed",
          },
        });
      } finally {
        dispatch({ type: ACTIONS.SET_IN_FLIGHT, payload: false });
      }
    },
    [dispatch]
  );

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
    openNewBill,
    closeActiveBill,
    discardActiveBill,
    updateActiveBillMeta,
    addManualItemToActiveBill,
    speakSummaryText,
  };
}
