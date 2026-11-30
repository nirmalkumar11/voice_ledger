/**
 * Central application reducer and initial state.
 */

export const SETTINGS_STORAGE_KEY = "awaaz_settings";

export const DEFAULT_SETTINGS = {
  micLang: "hi-IN",
  replyLang: "hinglish",
  voiceReplies: true,
  autoListen: true,
};

export function loadSettings() {
  try {
    const raw = localStorage.getItem(SETTINGS_STORAGE_KEY);
    if (!raw) return { ...DEFAULT_SETTINGS };
    const parsed = JSON.parse(raw);
    const merged = { ...DEFAULT_SETTINGS, ...parsed };
    if (merged.micLang !== "hi-IN" && merged.micLang !== "en-IN") {
      merged.micLang = DEFAULT_SETTINGS.micLang;
    }
    if (merged.replyLang !== "hinglish" && merged.replyLang !== "en") {
      merged.replyLang = DEFAULT_SETTINGS.replyLang;
    }
    return merged;
  } catch {
    return { ...DEFAULT_SETTINGS };
  }
}

export function saveSettings(settings) {
  try {
    localStorage.setItem(SETTINGS_STORAGE_KEY, JSON.stringify(settings));
  } catch {
    // Ignore storage quota errors
  }
}

export const initialState = {
  tab: "bill", // "bill" | "bills" | "products" | "analytics" | "ledger" | "summary"
  phase: "idle", // "idle" | "listening" | "thinking" | "speaking"
  interim: "",
  lastTranscript: "",
  typedText: "",
  pendingId: null,
  preview: null,
  clarification: null, // { question, options }
  answer: null, // { intent, data }
  lastSpeak: "",
  banner: null, // { type: "info"|"success"|"error", text }
  settings: loadSettings(),
  online: typeof navigator !== "undefined" ? navigator.onLine : true,
  health: { ok: false, llmEnabled: false, checked: false },
  catalog: [],
  customers: [],
  customersLoading: false,
  summary: null,
  summaryLoading: false,
  ledger: null,
  customerProducts: [],
  ledgerLoading: false,
  activeBill: null,
  activeBillPendingId: null,
  bills: [],
  billsLoading: false,
  editingBill: null,
  productSales: [],
  productSalesLoading: false,
  analytics: null,
  analyticsLoading: false,
  inFlight: false,
  settingsOpen: false,
  usedMicInSession: false,
  sessionAutoListenDisabled: false,
};

export const ACTIONS = {
  SET_TAB: "SET_TAB",
  SET_PHASE: "SET_PHASE",
  SET_INTERIM: "SET_INTERIM",
  SET_LAST_TRANSCRIPT: "SET_LAST_TRANSCRIPT",
  SET_TYPED_TEXT: "SET_TYPED_TEXT",
  SET_IN_FLIGHT: "SET_IN_FLIGHT",
  SET_PREVIEW: "SET_PREVIEW",
  SET_CLARIFICATION: "SET_CLARIFICATION",
  SET_ANSWER: "SET_ANSWER",
  CLEAR_PENDING: "CLEAR_PENDING",
  SET_LAST_SPEAK: "SET_LAST_SPEAK",
  SET_BANNER: "SET_BANNER",
  CLEAR_BANNER: "CLEAR_BANNER",
  SET_SETTINGS: "SET_SETTINGS",
  TOGGLE_SETTINGS: "TOGGLE_SETTINGS",
  SET_ONLINE: "SET_ONLINE",
  SET_HEALTH: "SET_HEALTH",
  SET_CATALOG: "SET_CATALOG",
  SET_CUSTOMERS: "SET_CUSTOMERS",
  SET_CUSTOMERS_LOADING: "SET_CUSTOMERS_LOADING",
  SET_SUMMARY: "SET_SUMMARY",
  SET_SUMMARY_LOADING: "SET_SUMMARY_LOADING",
  SET_LEDGER: "SET_LEDGER",
  SET_CUSTOMER_PRODUCTS: "SET_CUSTOMER_PRODUCTS",
  SET_LEDGER_LOADING: "SET_LEDGER_LOADING",
  SET_ACTIVE_BILL: "SET_ACTIVE_BILL",
  SET_ACTIVE_BILL_PENDING: "SET_ACTIVE_BILL_PENDING",
  SET_BILLS: "SET_BILLS",
  SET_BILLS_LOADING: "SET_BILLS_LOADING",
  SET_EDITING_BILL: "SET_EDITING_BILL",
  SET_PRODUCT_SALES: "SET_PRODUCT_SALES",
  SET_PRODUCT_SALES_LOADING: "SET_PRODUCT_SALES_LOADING",
  SET_ANALYTICS: "SET_ANALYTICS",
  SET_ANALYTICS_LOADING: "SET_ANALYTICS_LOADING",
  SET_USED_MIC: "SET_USED_MIC",
  DISABLE_SESSION_AUTO_LISTEN: "DISABLE_SESSION_AUTO_LISTEN",
};

export function reducer(state, action) {
  switch (action.type) {
    case ACTIONS.SET_TAB:
      return { ...state, tab: action.payload };
    case ACTIONS.SET_PHASE:
      return { ...state, phase: action.payload };
    case ACTIONS.SET_INTERIM:
      return { ...state, interim: action.payload };
    case ACTIONS.SET_LAST_TRANSCRIPT:
      return { ...state, lastTranscript: action.payload, interim: "" };
    case ACTIONS.SET_TYPED_TEXT:
      return { ...state, typedText: action.payload };
    case ACTIONS.SET_IN_FLIGHT:
      return { ...state, inFlight: action.payload };
    case ACTIONS.SET_PREVIEW:
      return {
        ...state,
        pendingId: action.payload.pendingId,
        preview: action.payload.preview,
        clarification: null,
      };
    case ACTIONS.SET_CLARIFICATION:
      return {
        ...state,
        pendingId: action.payload.pendingId,
        clarification: action.payload.clarification,
        preview: null,
      };
    case ACTIONS.SET_ANSWER:
      return {
        ...state,
        answer: action.payload,
      };
    case ACTIONS.CLEAR_PENDING:
      return {
        ...state,
        pendingId: null,
        preview: null,
        clarification: null,
        activeBillPendingId: null,
      };
    case ACTIONS.SET_LAST_SPEAK:
      return { ...state, lastSpeak: action.payload };
    case ACTIONS.SET_BANNER:
      return { ...state, banner: action.payload };
    case ACTIONS.CLEAR_BANNER:
      return { ...state, banner: null };
    case ACTIONS.SET_SETTINGS: {
      const next = { ...state.settings, ...action.payload };
      saveSettings(next);
      return { ...state, settings: next };
    }
    case ACTIONS.TOGGLE_SETTINGS:
      return {
        ...state,
        settingsOpen:
          action.payload !== undefined ? action.payload : !state.settingsOpen,
      };
    case ACTIONS.SET_ONLINE:
      return { ...state, online: action.payload };
    case ACTIONS.SET_HEALTH:
      return { ...state, health: { ...action.payload, checked: true } };
    case ACTIONS.SET_CATALOG:
      return { ...state, catalog: action.payload };
    case ACTIONS.SET_CUSTOMERS:
      return { ...state, customers: action.payload, customersLoading: false };
    case ACTIONS.SET_CUSTOMERS_LOADING:
      return { ...state, customersLoading: action.payload };
    case ACTIONS.SET_SUMMARY:
      return { ...state, summary: action.payload, summaryLoading: false };
    case ACTIONS.SET_SUMMARY_LOADING:
      return { ...state, summaryLoading: action.payload };
    case ACTIONS.SET_LEDGER:
      return { ...state, ledger: action.payload, ledgerLoading: false };
    case ACTIONS.SET_CUSTOMER_PRODUCTS:
      return { ...state, customerProducts: action.payload };
    case ACTIONS.SET_LEDGER_LOADING:
      return { ...state, ledgerLoading: action.payload };
    case ACTIONS.SET_ACTIVE_BILL:
      return { ...state, activeBill: action.payload };
    case ACTIONS.SET_ACTIVE_BILL_PENDING:
      return {
        ...state,
        activeBillPendingId: action.payload.pendingId,
        clarification: action.payload.clarification || null,
      };
    case ACTIONS.SET_BILLS:
      return { ...state, bills: action.payload, billsLoading: false };
    case ACTIONS.SET_BILLS_LOADING:
      return { ...state, billsLoading: action.payload };
    case ACTIONS.SET_EDITING_BILL:
      return { ...state, editingBill: action.payload };
    case ACTIONS.SET_PRODUCT_SALES:
      return {
        ...state,
        productSales: action.payload,
        productSalesLoading: false,
      };
    case ACTIONS.SET_PRODUCT_SALES_LOADING:
      return { ...state, productSalesLoading: action.payload };
    case ACTIONS.SET_ANALYTICS:
      return { ...state, analytics: action.payload, analyticsLoading: false };
    case ACTIONS.SET_ANALYTICS_LOADING:
      return { ...state, analyticsLoading: action.payload };
    case ACTIONS.SET_USED_MIC:
      return { ...state, usedMicInSession: action.payload };
    case ACTIONS.DISABLE_SESSION_AUTO_LISTEN:
      return { ...state, sessionAutoListenDisabled: true };
    default:
      return state;
  }
}
