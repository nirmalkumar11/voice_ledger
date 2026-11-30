import React, { useCallback, useEffect, useReducer, useRef } from "react";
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
import OpenBillCard from "./components/OpenBillCard";
import BillsTab from "./components/BillsTab";
import BillEditorModal from "./components/BillEditorModal";
import ProductsTab from "./components/ProductsTab";
import AnalyticsTab from "./components/AnalyticsTab";
import LedgerTab from "./components/LedgerTab";
import SummaryTab from "./components/SummaryTab";
import SettingsPanel from "./components/SettingsPanel";

const TABS = [
  { id: "bill", label: "Bill" },
  { id: "bills", label: "Bills" },
  { id: "products", label: "Products" },
  { id: "analytics", label: "Analytics" },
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

  const refreshCatalog = useCallback(async () => {
    try {
      const data = await api.catalog();
      dispatch({ type: ACTIONS.SET_CATALOG, payload: data });
    } catch {
      // Non-blocking preload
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

  const refreshBills = useCallback(async () => {
    dispatch({ type: ACTIONS.SET_BILLS_LOADING, payload: true });
    try {
      const data = await api.listBills("all");
      dispatch({ type: ACTIONS.SET_BILLS, payload: data });
    } catch {
      dispatch({ type: ACTIONS.SET_BILLS_LOADING, payload: false });
    }
  }, []);

  const refreshProductSales = useCallback(async () => {
    dispatch({ type: ACTIONS.SET_PRODUCT_SALES_LOADING, payload: true });
    try {
      const data = await api.productSales();
      dispatch({ type: ACTIONS.SET_PRODUCT_SALES, payload: data });
    } catch {
      dispatch({ type: ACTIONS.SET_PRODUCT_SALES_LOADING, payload: false });
    }
  }, []);

  const refreshAnalytics = useCallback(async () => {
    dispatch({ type: ACTIONS.SET_ANALYTICS_LOADING, payload: true });
    try {
      const data = await api.salesAnalytics(7);
      dispatch({ type: ACTIONS.SET_ANALYTICS, payload: data });
    } catch {
      dispatch({ type: ACTIONS.SET_ANALYTICS_LOADING, payload: false });
    }
  }, []);

  const openCustomerLedger = useCallback(async (customerId) => {
    dispatch({ type: ACTIONS.SET_LEDGER_LOADING, payload: true });
    try {
      const [ledgerData, custProds] = await Promise.all([
        api.ledger(customerId),
        api.customerProducts(customerId).catch(() => []),
      ]);
      dispatch({ type: ACTIONS.SET_CUSTOMER_PRODUCTS, payload: custProds });
      dispatch({ type: ACTIONS.SET_LEDGER, payload: ledgerData });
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
    refreshBills();
    refreshProductSales();
    refreshAnalytics();
    refreshCatalog();
    if (state.ledger?.customer?.id) {
      openCustomerLedger(state.ledger.customer.id);
    }
  }, [
    openCustomerLedger,
    refreshAnalytics,
    refreshBills,
    refreshCatalog,
    refreshCustomers,
    refreshProductSales,
    refreshSummary,
    state.ledger,
  ]);

  const {
    voiceSupported,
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
  } = useVoiceFlow(state, dispatch, {
    onConfirmed: handleConfirmedSideEffects,
    onCustomersRefresh: refreshCustomers,
    onCatalogRefresh: refreshCatalog,
  });

  useEffect(() => {
    checkHealth();
    refreshCatalog();
    api
      .customers()
      .then((data) => dispatch({ type: ACTIONS.SET_CUSTOMERS, payload: data }))
      .catch(() => {});
    const interval = setInterval(checkHealth, 60000);
    return () => clearInterval(interval);
  }, [checkHealth, refreshCatalog]);

  const ledgerCustomerIdRef = useRef(null);
  ledgerCustomerIdRef.current = state.ledger?.customer?.id || null;

  useEffect(() => {
    if (state.tab === "ledger") {
      refreshCustomers();
      if (ledgerCustomerIdRef.current) {
        openCustomerLedger(ledgerCustomerIdRef.current);
      }
    } else if (state.tab === "summary") {
      refreshSummary();
    } else if (state.tab === "bills") {
      refreshBills();
      refreshCatalog();
      refreshCustomers();
    } else if (state.tab === "products") {
      refreshProductSales();
    } else if (state.tab === "analytics") {
      refreshAnalytics();
    }
  }, [
    state.tab,
    openCustomerLedger,
    refreshAnalytics,
    refreshBills,
    refreshCatalog,
    refreshCustomers,
    refreshProductSales,
    refreshSummary,
  ]);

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

  // Space key toggles mic when focus is not in a text input or modal
  useEffect(() => {
    const onKeyDown = (e) => {
      if (
        e.code !== "Space" ||
        state.tab !== "bill" ||
        state.settingsOpen ||
        state.editingBill
      ) {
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
  }, [state.editingBill, state.settingsOpen, state.tab, toggleMic]);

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
          className="grid grid-cols-3 sm:grid-cols-6 bg-white border-b border-slate-200"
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
                className={`min-h-[48px] px-1 text-xs sm:text-sm font-semibold border-b-2 transition-colors ${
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
              {!state.activeBill && (
                <div className="flex justify-end">
                  <button
                    type="button"
                    disabled={state.inFlight}
                    onClick={openNewBill}
                    className="w-full min-h-[48px] rounded-xl bg-indigo-600 px-4 text-sm font-bold text-white shadow-sm hover:bg-indigo-700 active:bg-indigo-800 disabled:opacity-50"
                  >
                    + Create New Bill (Speak multiple items & save total)
                  </button>
                </div>
              )}

              <MicButton
                phase={state.phase}
                supported={voiceSupported}
                disabled={state.inFlight}
                micLang={state.settings.micLang}
                onChangeMicLang={(micLang) =>
                  dispatch({ type: ACTIONS.SET_SETTINGS, payload: { micLang } })
                }
                onClick={toggleMic}
              />

              <TranscriptBox
                interim={state.interim}
                lastTranscript={state.lastTranscript}
                lastSpeak={state.lastSpeak}
              />

              <OpenBillCard
                bill={state.activeBill}
                customers={state.customers}
                catalog={state.catalog}
                disabled={state.inFlight}
                onUpdateMeta={updateActiveBillMeta}
                onAddManualItem={addManualItemToActiveBill}
                onCloseBill={closeActiveBill}
                onDiscardBill={discardActiveBill}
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
                value={state.typedText}
                onChange={(val) =>
                  dispatch({ type: ACTIONS.SET_TYPED_TEXT, payload: val })
                }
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

          {state.tab === "bills" && (
            <BillsTab
              bills={state.bills}
              loading={state.billsLoading}
              onRefresh={refreshBills}
              onEditBill={(bill) =>
                dispatch({ type: ACTIONS.SET_EDITING_BILL, payload: bill })
              }
              onResumeBill={(bill) => {
                dispatch({ type: ACTIONS.CLEAR_PENDING });
                dispatch({ type: ACTIONS.SET_ACTIVE_BILL, payload: bill });
                dispatch({ type: ACTIONS.SET_TAB, payload: "bill" });
              }}
              onNewBill={() => {
                dispatch({ type: ACTIONS.SET_TAB, payload: "bill" });
                openNewBill();
              }}
            />
          )}

          {state.tab === "products" && (
            <ProductsTab
              productSales={state.productSales}
              loading={state.productSalesLoading}
              onRefresh={refreshProductSales}
            />
          )}

          {state.tab === "analytics" && (
            <AnalyticsTab
              analytics={state.analytics}
              loading={state.analyticsLoading}
              onRefresh={refreshAnalytics}
            />
          )}

          {state.tab === "ledger" && (
            <LedgerTab
              customers={state.customers}
              customersLoading={state.customersLoading}
              ledger={state.ledger}
              customerProducts={state.customerProducts}
              ledgerLoading={state.ledgerLoading}
              onSelectCustomer={openCustomerLedger}
              onBack={() => {
                dispatch({ type: ACTIONS.SET_LEDGER, payload: null });
                dispatch({ type: ACTIONS.SET_CUSTOMER_PRODUCTS, payload: [] });
              }}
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

      <BillEditorModal
        bill={state.editingBill}
        customers={state.customers}
        catalog={state.catalog}
        onSaved={(updatedBill) => {
          dispatch({ type: ACTIONS.SET_EDITING_BILL, payload: updatedBill });
          if (state.activeBill && state.activeBill.id === updatedBill.id) {
            dispatch({ type: ACTIONS.SET_ACTIVE_BILL, payload: updatedBill });
          }
          handleConfirmedSideEffects();
        }}
        onClose={() => dispatch({ type: ACTIONS.SET_EDITING_BILL, payload: null })}
        onError={(msg) =>
          dispatch({
            type: ACTIONS.SET_BANNER,
            payload: { type: "error", text: msg },
          })
        }
      />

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
