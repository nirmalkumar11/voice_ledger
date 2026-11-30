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

export function customers() {
  return request(() => client.get("/api/customers"));
}

export function ledger(id) {
  return request(() => client.get(`/api/ledger/${id}`));
}

export function summaryToday() {
  return request(() => client.get("/api/summary/today"));
}
