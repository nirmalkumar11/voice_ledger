import axios from "axios";

const client = axios.create({
  baseURL: import.meta.env.VITE_API_BASE || "",
  timeout: 15000,
  headers: {
    "Content-Type": "application/json",
  },
});

/**
 * Unwrap axios requests consistently:
 * - HTTP 200 (even with { status: "error" }) returns body normally.
 * - Network failures/timeouts throw { network: true, message }.
 * - HTTP 4xx/5xx throw { httpStatus, body, message }.
 */
async function request(fn) {
  try {
    const response = await fn();
    return response.data;
  } catch (err) {
    if (!err.response) {
      const error = new Error(err.message || "Network error");
      error.network = true;
      throw error;
    }
    const error = new Error(
      err.response.data?.message || `HTTP ${err.response.status}`
    );
    error.httpStatus = err.response.status;
    error.body = err.response.data;
    throw error;
  }
}

export function health() {
  return request(() => client.get("/health"));
}

export function parse(transcript, pendingId = null, replyLang = "hinglish") {
  return request(() =>
    client.post("/api/parse", {
      transcript,
      pending_id: pendingId,
      reply_lang: replyLang,
    })
  );
}

export function confirm(pendingId) {
  return request(() =>
    client.post("/api/confirm", {
      pending_id: pendingId,
    })
  );
}

export function cancel(pendingId) {
  return request(() =>
    client.post("/api/cancel", {
      pending_id: pendingId,
    })
  );
}

export function catalog() {
  return request(() => client.get("/api/catalog"));
}

export function customers() {
  return request(() => client.get("/api/customers"));
}

export function ledger(id) {
  return request(() => client.get(`/api/ledger/${id}`));
}

export function summaryToday() {
  return request(() => client.get("/api/summary/today"));
}

export function openBill(payload = {}) {
  return request(() => client.post("/api/bills/open", payload));
}

export function listBills(status = "all") {
  return request(() => client.get(`/api/bills?status=${encodeURIComponent(status)}`));
}

export function getBill(billId) {
  return request(() => client.get(`/api/bills/${billId}`));
}

export function speakIntoBill(
  billId,
  transcript,
  pendingId = null,
  replyLang = "hinglish"
) {
  return request(() =>
    client.post(`/api/bills/${billId}/speak`, {
      transcript,
      pending_id: pendingId,
      reply_lang: replyLang,
    })
  );
}

export function addBillItem(billId, item) {
  return request(() => client.post(`/api/bills/${billId}/items`, item));
}

export function updateBill(billId, payload) {
  return request(() => client.put(`/api/bills/${billId}`, payload));
}

export function closeBill(billId, replyLang = "hinglish") {
  return request(() =>
    client.post(`/api/bills/${billId}/close?reply_lang=${encodeURIComponent(replyLang)}`)
  );
}

export function discardBill(billId) {
  return request(() => client.delete(`/api/bills/${billId}`));
}

export function productSales() {
  return request(() => client.get("/api/sales/products"));
}

export function customerProducts(customerId) {
  return request(() => client.get(`/api/sales/customers/${customerId}/products`));
}

export function salesAnalytics(days = 7) {
  return request(() => client.get(`/api/sales/analytics?days=${days}`));
}
