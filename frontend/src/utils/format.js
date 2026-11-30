/**
 * Display formatting helpers for rupees, quantities, and IST timestamps.
 * Never performs business calculations; only formats API-returned numbers.
 */

export function formatRupees(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) {
    return "₹0";
  }
  const num = Number(value);
  const absFormatted = Math.abs(num).toLocaleString("en-IN", {
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  });
  return num < 0 ? `-₹${absFormatted}` : `₹${absFormatted}`;
}

export function formatQty(qty, unit) {
  if (qty === null || qty === undefined) {
    return unit || "";
  }
  const num = Number(qty);
  const clean = Number.isNaN(num) ? String(qty) : String(Number(num.toFixed(4)));
  return unit ? `${clean} ${unit}` : clean;
}

export function formatDateIST(isoString) {
  if (!isoString) return "";
  try {
    return new Date(isoString).toLocaleString("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "numeric",
      month: "short",
      hour: "numeric",
      minute: "2-digit",
      hour12: true,
    });
  } catch {
    return isoString;
  }
}
