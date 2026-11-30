import React, { useCallback, useEffect, useReducer } from "react";
import * as api from "./api";
import { ACTIONS, initialState, reducer } from "./state";
import useVoiceFlow from "./hooks/useVoiceFlow";
import Header from "./components/Header";
import MessageBanner from "./components/MessageBanner";
import MicButton from "./components/MicButton";
import TranscriptBox from "./components/TranscriptBox";
import TypedInput from "./components/TypedInput";
import DemoChips from "./components/DemoChips";
import PreviewCard from "./components/PreviewCard";
import ClarificationCard from "./components/ClarificationCard";
import AnswerCard from "./components/AnswerCard";
import LedgerTab from "./components/LedgerTab";
import SummaryTab from "./components/SummaryTab";
import SettingsPanel from "./components/SettingsPanel";

const TABS = [
  { id: "bill", label: "Bill" },
  { id: "ledger", label: "Ledger" },
  { id: "summary", label: "Summary" },
];

export default function App() {
  const [state, dispatch] = useReducer(reducer, initialState);

  const checkHealth = useCallback(async () => {
    try {
      const data = await api.health();
      dispatch({
        type: ACTIONS.SET_HEALTH,
        payload: {
          ok: data?.status === "ok",
          llmEnabled: Boolean(data?.llm_enabled),
        },
      });
    } catch {
      dispatch({
        type: ACTIONS.SET_HEALTH,
        payload: { ok: false, llmEnabled: false },
      });
    }
  }, []);

  const refreshCustomers = useCallback(async () => {
    dispatch({ type: ACTIONS.SET_CUSTOMERS_LOADING, payload: true });
    try {
      const data = await api.customers();
      dispatch({ type: ACTIONS.SET_CUSTOMERS, payload: data });
    } catch {
      dispatch({ type: ACTIONS.SET_CUSTOMERS_LOADING, payload: false });
      dispatch({
        type: ACTIONS.SET_BANNER,
        payload: {
          type: "error",
          text: "Server se connect nahi ho paya. Thodi der me dobara try karein.",
        },
      });
    }
  }, []);

  const openCustomerLedger = useCallback(async (customerId) => {
    dispatch({ type: ACTIONS.SET_LEDGER_LOADING, payload: true });
    try {
      const data = await api.ledger(customerId);
      dispatch({ type: ACTIONS.SET_LEDGER, payload: data });
    } catch {
      dispatch({ type: ACTIONS.SET_LEDGER_LOADING, payload: false });
      dispatch({
        type: ACTIONS.SET_BANNER,
        payload: {
          type: "error",
          text: "Server se connect nahi ho paya. Thodi der me dobara try karein.",
        },
      });
    }
  }, []);

  const refreshSummary = useCallback(async () => {
    dispatch({ type: ACTIONS.SET_SUMMARY_LOADING, payload: true });
    try {
      const data = await api.summaryToday();
      dispatch({ type: ACTIONS.SET_SUMMARY, payload: data });
    } catch {
      dispatch({ type: ACTIONS.SET_SUMMARY_LOADING, payload: false });
      dispatch({
        type: ACTIONS.SET_BANNER,
        payload: {
          type: "error",
          text: "Server se connect nahi ho paya. Thodi der me dobara try karein.",
        },
      });
    }
  }, []);

  const handleConfirmedSideEffects = useCallback(() => {
    refreshCustomers();
    refreshSummary();
    if (state.ledger?.customer?.id) {
      openCustomerLedger(state.ledger.customer.id);
    }
  }, [openCustomerLedger, refreshCustomers, refreshSummary, state.ledger]);

  const {
    voiceSupported,
    toggleMic,
    handleTranscript,
    handleConfirm,
    handleCancel,
    speakSummaryText,
  } = useVoiceFlow(state, dispatch, {
    onConfirmed: handleConfirmedSideEffects,
  });

  useEffect(() => {
    checkHealth();
    const interval = setInterval(checkHealth, 60000);
    return () => clearInterval(interval);
  }, [checkHealth]);

  useEffect(() => {
    if (state.tab === "ledger") {
      refreshCustomers();
    } else if (state.tab === "summary") {
      refreshSummary();
    }
  }, [state.tab, refreshCustomers, refreshSummary]);

  useEffect(() => {
    const onOnline = () => dispatch({ type: ACTIONS.SET_ONLINE, payload: true });
    const onOffline = () => dispatch({ type: ACTIONS.SET_ONLINE, payload: false });
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  // Space key toggles mic when focus is not in a text input
  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.code !== "Space" || state.tab !== "bill" || state.settingsOpen) {
        return;
      }
      const tag = e.target?.tagName?.toLowerCase();
      if (
        tag === "input" ||
        tag === "textarea" ||
        tag === "select" ||
        e.target?.isContentEditable
      ) {
        return;
      }
      e.preventDefault();
      toggleMic();
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [state.settingsOpen, state.tab, toggleMic]);

  return (
    <div className="min-h-screen bg-slate-100">
      <div className="mx-auto max-w-[640px] min-h-screen bg-slate-50 shadow-sm flex flex-col">
        <Header
          online={state.online}
          health={state.health}
          voiceSupported={voiceSupported}
          onToggleSettings={() => dispatch({ type: ACTIONS.TOGGLE_SETTINGS })}
        />

        <nav
          aria-label="Primary tabs"
          className="grid grid-cols-3 bg-white border-b border-slate-200"
        >
          {TABS.map((t) => {
            const active = state.tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() =>
                  dispatch({ type: ACTIONS.SET_TAB, payload: t.id })
                }
                className={`min-h-[48px] text-sm font-semibold border-b-2 transition-colors ${
                  active
                    ? "border-indigo-600 text-indigo-700 bg-indigo-50/40"
                    : "border-transparent text-slate-600 hover:text-slate-900 hover:bg-slate-50"
                }`}
              >
                {t.label}
              </button>
            );
          })}
        </nav>

        <main className="flex-1 p-3 space-y-4">
          <MessageBanner
            banner={state.banner}
            onDismiss={() => dispatch({ type: ACTIONS.CLEAR_BANNER })}
          />

          {state.tab === "bill" && (
            <>
              <MicButton
                phase={state.phase}
                supported={voiceSupported}
                disabled={state.inFlight}
                onClick={toggleMic}
              />

              <TranscriptBox
                interim={state.interim}
                lastTranscript={state.lastTranscript}
                lastSpeak={state.lastSpeak}
              />

              <PreviewCard
                preview={state.preview}
                disabled={state.inFlight}
                onConfirm={handleConfirm}
                onCancel={handleCancel}
              />

              <ClarificationCard
                clarification={state.clarification}
                disabled={state.inFlight}
                onSelectOption={(opt) =>
                  handleTranscript(opt, { fromVoice: false })
                }
                onCancel={handleCancel}
              />

              <AnswerCard answer={state.answer} />

              <TypedInput
                disabled={state.inFlight}
                onSend={(text) => handleTranscript(text, { fromVoice: false })}
              />

              <DemoChips
                hasPreview={Boolean(state.preview)}
                disabled={state.inFlight}
                onSelect={(text) =>
                  handleTranscript(text, { fromVoice: false })
                }
              />
            </>
          )}

          {state.tab === "ledger" && (
            <LedgerTab
              customers={state.customers}
              customersLoading={state.customersLoading}
              ledger={state.ledger}
              ledgerLoading={state.ledgerLoading}
              onSelectCustomer={openCustomerLedger}
              onBack={() => dispatch({ type: ACTIONS.SET_LEDGER, payload: null })}
              onRefresh={refreshCustomers}
            />
          )}

          {state.tab === "summary" && (
            <SummaryTab
              summary={state.summary}
              loading={state.summaryLoading}
              onRefresh={refreshSummary}
              onReadAloud={speakSummaryText}
            />
          )}
        </main>
      </div>

      <SettingsPanel
        open={state.settingsOpen}
        settings={state.settings}
        onChange={(patch) =>
          dispatch({ type: ACTIONS.SET_SETTINGS, payload: patch })
        }
        onClose={() =>
          dispatch({ type: ACTIONS.TOGGLE_SETTINGS, payload: false })
        }
      />
    </div>
  );
}
