import React from "react";
import { formatQty, formatRupees } from "../utils/format";

const TITLES = {
  bill: "Bill",
  credit: "Udhaar entry",
  payment: "Payment received",
};

function formatWarning(code, lines) {
  if (code === "unit_mismatch") {
    const unit = lines?.length === 1 && lines[0]?.unit ? lines[0].unit : "catalog unit";
    return `Unit mismatch: counted in ${unit}`;
  }
  return code;
}

export default function PreviewCard({
  preview,
  disabled,
  onConfirm,
  onCancel,
}) {
  if (!preview) return null;

  const title = TITLES[preview.type] || "Bill";
  const isCredit = preview.payment_type === "credit";
  const lines = Array.isArray(preview.lines) ? preview.lines : [];
  const warnings = Array.isArray(preview.warnings) ? preview.warnings : [];

  return (
    <section
      aria-label="Entry preview"
      className="rounded-2xl border-2 border-indigo-300 bg-white p-4 shadow-sm space-y-3"
    >
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-bold text-slate-900">{title}</h2>
        <span
          className={`px-2.5 py-1 rounded-full text-xs font-bold uppercase tracking-wide ${
            isCredit
              ? "bg-amber-100 text-amber-900 border border-amber-300"
              : "bg-emerald-100 text-emerald-900 border border-emerald-300"
          }`}
        >
          {isCredit ? "Udhaar" : "Cash"}
        </span>
      </div>

      <div className="flex flex-wrap items-center gap-2 text-sm">
        <span className="text-slate-600">Customer:</span>
        {preview.customer ? (
          <>
            <span className="font-semibold text-slate-900">
              {preview.customer.name}
            </span>
            {preview.customer.is_new && (
              <span className="px-2 py-0.5 rounded-full text-xs font-semibold bg-sky-100 text-sky-900 border border-sky-300">
                New customer
              </span>
            )}
          </>
        ) : (
          <span className="font-medium text-slate-700">Walk-in (cash)</span>
        )}
      </div>

      {preview.replaces_transaction_id && (
        <div className="rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-xs font-medium text-sky-900">
          This replaces the previous entry
        </div>
      )}

      {lines.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr className="border-b border-slate-200 text-left text-xs font-semibold uppercase text-slate-500">
                <th className="py-1.5 pr-2">Item</th>
                <th className="py-1.5 px-2">Qty</th>
                <th className="py-1.5 px-2 text-right">Rate</th>
                <th className="py-1.5 pl-2 text-right">Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {lines.map((line, idx) => (
                <tr key={`${line.item_id || line.item}-${idx}`}>
                  <td className="py-2 pr-2 font-medium text-slate-900">
                    {line.item}
                  </td>
                  <td className="py-2 px-2 text-slate-700 whitespace-nowrap">
                    {formatQty(line.qty, line.unit)}
                  </td>
                  <td className="py-2 px-2 text-right text-slate-700 whitespace-nowrap">
                    {formatRupees(line.unit_price)}
                  </td>
                  <td className="py-2 pl-2 text-right font-semibold text-slate-900 whitespace-nowrap">
                    {formatRupees(line.line_total)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {warnings.length > 0 && (
        <div className="space-y-1">
          {warnings.map((w, idx) => (
            <div
              key={`${w}-${idx}`}
              className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs font-semibold text-amber-900"
            >
              {formatWarning(w, lines)}
            </div>
          ))}
        </div>
      )}

      <div className="flex items-center justify-between border-t border-slate-200 pt-3">
        <span className="text-base font-semibold text-slate-700">Total</span>
        <span className="text-2xl font-extrabold text-slate-900">
          {formatRupees(preview.total)}
        </span>
      </div>

      <p className="text-xs text-slate-600">
        Bolo &apos;haan&apos; save karne ke liye, ya &apos;nahi, 3 kilo&apos; se sudhaar karo.
      </p>

      <div className="grid grid-cols-2 gap-2.5 pt-1">
        <button
          type="button"
          onClick={onCancel}
          disabled={disabled}
          className="min-h-[48px] rounded-xl border border-slate-300 bg-slate-100 px-4 text-base font-semibold text-slate-800 hover:bg-slate-200 active:bg-slate-300 disabled:opacity-50"
        >
          Cancel
        </button>
        <button
          type="button"
          onClick={onConfirm}
          disabled={disabled}
          className="min-h-[48px] rounded-xl bg-emerald-600 px-4 text-base font-semibold text-white hover:bg-emerald-700 active:bg-emerald-800 disabled:opacity-50"
        >
          Confirm
        </button>
      </div>
    </section>
  );
}
