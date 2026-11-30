import React from "react";
import { formatQty, formatRupees } from "../utils/format";

export default function SummaryTab({
  summary,
  loading,
  onRefresh,
  onReadAloud,
}) {
  if (loading && !summary) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-600">
        Summary load ho rahi hai...
      </div>
    );
  }

  const data = summary || {
    total_sales: 0,
    cash_sales: 0,
    credit_given: 0,
    payments_received: 0,
    bill_count: 0,
    top_items: [],
    speak_text: "",
  };
  const topItems = Array.isArray(data.top_items) ? data.top_items : [];

  return (
    <section aria-label="Daily summary" className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h2 className="text-base font-bold text-slate-900">Aaj ka hisaab</h2>
          <p className="text-xs font-medium text-slate-600">
            Bills: {data.bill_count ?? 0}
          </p>
        </div>

        <div className="flex gap-2">
          <button
            type="button"
            onClick={onRefresh}
            disabled={loading}
            className="min-h-[48px] px-3.5 rounded-xl border border-slate-300 bg-white text-sm font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50"
          >
            Refresh
          </button>
          <button
            type="button"
            onClick={() => onReadAloud(data.speak_text)}
            disabled={!data.speak_text}
            className="min-h-[48px] px-3.5 rounded-xl bg-indigo-600 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
          >
            Read aloud
          </button>
        </div>
      </div>

      <div className="grid grid-cols-2 gap-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-3.5">
          <div className="text-xs font-semibold text-slate-600">Total sales</div>
          <div className="mt-1 text-2xl font-extrabold text-slate-900">
            {formatRupees(data.total_sales)}
          </div>
        </div>
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50/50 p-3.5">
          <div className="text-xs font-semibold text-emerald-900">Cash sales</div>
          <div className="mt-1 text-2xl font-extrabold text-emerald-800">
            {formatRupees(data.cash_sales)}
          </div>
        </div>
        <div className="rounded-2xl border border-amber-200 bg-amber-50/50 p-3.5">
          <div className="text-xs font-semibold text-amber-900">Credit given</div>
          <div className="mt-1 text-2xl font-extrabold text-amber-800">
            {formatRupees(data.credit_given)}
          </div>
        </div>
        <div className="rounded-2xl border border-indigo-200 bg-indigo-50/50 p-3.5">
          <div className="text-xs font-semibold text-indigo-900">
            Payments received
          </div>
          <div className="mt-1 text-2xl font-extrabold text-indigo-800">
            {formatRupees(data.payments_received)}
          </div>
        </div>
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-2">
        <h3 className="text-sm font-bold text-slate-900">Top items</h3>
        {topItems.length === 0 ? (
          <p className="text-sm text-slate-500">Aaj abhi koi item nahi bika.</p>
        ) : (
          <ul className="divide-y divide-slate-100">
            {topItems.slice(0, 3).map((item, idx) => (
              <li
                key={`${item.item}-${idx}`}
                className="py-2 flex items-center justify-between gap-2 text-sm"
              >
                <div>
                  <span className="font-semibold text-slate-900">
                    {item.item}
                  </span>{" "}
                  <span className="text-slate-600">
                    ({formatQty(item.qty, item.unit)})
                  </span>
                </div>
                <span className="font-bold text-slate-900">
                  {formatRupees(item.revenue)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
