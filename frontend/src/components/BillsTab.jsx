import React, { useState } from "react";
import { formatDateIST, formatQty, formatRupees } from "../utils/format";

export default function BillsTab({
  bills,
  loading,
  onRefresh,
  onEditBill,
  onResumeBill,
  onNewBill,
}) {
  const [filter, setFilter] = useState("all"); // all | open | cash | credit

  const list = Array.isArray(bills) ? bills : [];
  const filtered = list.filter((b) => {
    if (filter === "open") return b.status === "open";
    if (filter === "cash") return b.payment_type === "cash";
    if (filter === "credit") return b.payment_type === "credit";
    return true;
  });

  return (
    <section aria-label="All bills" className="space-y-3">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <h2 className="text-base font-bold text-slate-900">
          All Bills ({list.length})
        </h2>
        <div className="flex gap-2">
          <button
            type="button"
            onClick={onNewBill}
            className="min-h-[48px] px-4 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700"
          >
            + New Bill
          </button>
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            className="min-h-[48px] px-4 rounded-xl border border-slate-300 bg-white text-sm font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50"
          >
            Refresh
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2">
        {[
          { id: "all", label: "All" },
          { id: "open", label: "Open" },
          { id: "cash", label: "Cash" },
          { id: "credit", label: "Udhaar" },
        ].map((f) => (
          <button
            key={f.id}
            type="button"
            onClick={() => setFilter(f.id)}
            className={`min-h-[48px] px-3.5 rounded-xl text-sm font-semibold border ${
              filter === f.id
                ? "bg-slate-900 text-white border-slate-900"
                : "bg-white text-slate-700 border-slate-300 hover:bg-slate-50"
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      {loading && list.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-600">
          Bills load ho rahe hain...
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-600">
          Abhi koi bill nahi hai
        </div>
      ) : (
        <div className="space-y-2.5">
          {filtered.map((bill) => {
            const items = Array.isArray(bill.items) ? bill.items : [];
            return (
              <div
                key={bill.id}
                className="rounded-2xl border border-slate-200 bg-white p-3.5 shadow-sm space-y-2"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-bold text-slate-900">
                        Bill #{bill.id}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                          bill.status === "open"
                            ? "bg-indigo-100 text-indigo-800"
                            : "bg-slate-100 text-slate-700"
                        }`}
                      >
                        {bill.status === "open" ? "Open" : "Saved"}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-xs font-semibold ${
                          bill.payment_type === "credit"
                            ? "bg-amber-100 text-amber-800"
                            : "bg-emerald-100 text-emerald-800"
                        }`}
                      >
                        {bill.payment_type === "credit" ? "Udhaar" : "Cash"}
                      </span>
                    </div>
                    <div className="text-sm font-medium text-slate-800 mt-0.5">
                      {bill.customer_name || "Walk-in (cash)"}
                    </div>
                    <div className="text-xs text-slate-500">
                      {formatDateIST(bill.created_at)}
                    </div>
                  </div>

                  <div className="text-right shrink-0">
                    <div className="text-lg font-extrabold text-slate-900">
                      {formatRupees(bill.total)}
                    </div>
                    <div className="text-xs text-slate-500">
                      {items.length} {items.length === 1 ? "item" : "items"}
                    </div>
                  </div>
                </div>

                {items.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {items.map((it, idx) => (
                      <span
                        key={`${it.item}-${idx}`}
                        className="rounded-lg bg-slate-100 px-2 py-1 text-xs font-medium text-slate-700"
                      >
                        {it.item}: {formatQty(it.qty, it.unit)} (
                        {formatRupees(it.line_total)})
                      </span>
                    ))}
                  </div>
                )}

                <div className="flex gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => onEditBill(bill)}
                    className="flex-1 min-h-[48px] rounded-xl border border-slate-300 bg-slate-50 text-sm font-semibold text-slate-800 hover:bg-slate-100"
                  >
                    Open & Edit
                  </button>
                  {bill.status === "open" && onResumeBill && (
                    <button
                      type="button"
                      onClick={() => onResumeBill(bill)}
                      className="flex-1 min-h-[48px] rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700"
                    >
                      Resume Voice
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
