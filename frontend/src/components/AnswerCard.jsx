import React from "react";
import { formatQty, formatRupees } from "../utils/format";

export default function AnswerCard({ answer }) {
  if (!answer || !answer.data) return null;

  if (answer.intent === "query_balance") {
    const { customer, balance } = answer.data;
    const numBal = Number(balance || 0);

    let balanceText = "Kuch baaki nahi";
    let balanceColor = "text-slate-700";

    if (numBal > 0) {
      balanceText = `${formatRupees(numBal)} baaki hai`;
      balanceColor = "text-amber-800";
    } else if (numBal < 0) {
      balanceText = `${formatRupees(Math.abs(numBal))} advance`;
      balanceColor = "text-emerald-700";
    }

    return (
      <section
        aria-label="Balance answer"
        className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm space-y-1.5"
      >
        <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
          Khata Balance
        </div>
        <div className="flex items-baseline justify-between gap-2 flex-wrap">
          <h2 className="text-lg font-bold text-slate-900">
            {customer?.name}
          </h2>
          <span className={`text-xl font-extrabold ${balanceColor}`}>
            {balanceText}
          </span>
        </div>
      </section>
    );
  }

  if (answer.intent === "daily_summary") {
    const summary = answer.data;
    const topItems = Array.isArray(summary.top_items) ? summary.top_items : [];

    return (
      <section
        aria-label="Daily summary answer"
        className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm space-y-3"
      >
        <div className="flex items-center justify-between">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Aaj ka hisaab
          </div>
          <span className="text-xs font-semibold text-slate-600">
            Bills: {summary.bill_count ?? 0}
          </span>
        </div>

        <div className="grid grid-cols-2 gap-2 text-sm">
          <div className="rounded-xl bg-slate-50 p-2.5 border border-slate-200">
            <div className="text-xs text-slate-600">Total sales</div>
            <div className="text-base font-bold text-slate-900">
              {formatRupees(summary.total_sales)}
            </div>
          </div>
          <div className="rounded-xl bg-slate-50 p-2.5 border border-slate-200">
            <div className="text-xs text-slate-600">Cash sales</div>
            <div className="text-base font-bold text-emerald-800">
              {formatRupees(summary.cash_sales)}
            </div>
          </div>
          <div className="rounded-xl bg-slate-50 p-2.5 border border-slate-200">
            <div className="text-xs text-slate-600">Credit given</div>
            <div className="text-base font-bold text-amber-800">
              {formatRupees(summary.credit_given)}
            </div>
          </div>
          <div className="rounded-xl bg-slate-50 p-2.5 border border-slate-200">
            <div className="text-xs text-slate-600">Payments received</div>
            <div className="text-base font-bold text-indigo-800">
              {formatRupees(summary.payments_received)}
            </div>
          </div>
        </div>

        {topItems.length > 0 && (
          <div className="pt-1 border-t border-slate-100">
            <div className="text-xs font-semibold text-slate-600 mb-1">
              Top items
            </div>
            <ul className="space-y-1 text-sm">
              {topItems.slice(0, 3).map((item, idx) => (
                <li
                  key={`${item.item}-${idx}`}
                  className="flex items-center justify-between text-slate-800"
                >
                  <span>
                    {item.item}{" "}
                    <span className="text-slate-500">
                      ({formatQty(item.qty, item.unit)})
                    </span>
                  </span>
                  <span className="font-semibold">
                    {formatRupees(item.revenue)}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
    );
  }

  return null;
}
