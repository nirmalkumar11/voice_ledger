import React, { useState } from "react";
import { formatQty, formatRupees } from "../utils/format";

export default function OpenBillCard({
  bill,
  customers,
  catalog,
  disabled,
  onUpdateMeta,
  onAddManualItem,
  onCloseBill,
  onDiscardBill,
}) {
  const [selectedItemId, setSelectedItemId] = useState("");
  const [qtyInput, setQtyInput] = useState("1");

  if (!bill) return null;

  const items = Array.isArray(bill.items) ? bill.items : [];
  const transcripts = Array.isArray(bill.transcript_log)
    ? bill.transcript_log
    : [];

  function handleQuickAdd(e) {
    e.preventDefault();
    if (!selectedItemId || disabled) return;
    const parsedQty = Number(qtyInput);
    if (!parsedQty || parsedQty <= 0) return;
    const catItem = catalog.find((c) => String(c.id) === String(selectedItemId));
    onAddManualItem({
      catalog_item_id: Number(selectedItemId),
      qty: parsedQty,
      unit: catItem?.unit,
    });
    setSelectedItemId("");
    setQtyInput("1");
  }

  return (
    <section
      aria-label="Open bill session"
      className="rounded-2xl border-2 border-indigo-400 bg-white p-4 shadow-sm space-y-3"
    >
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2">
          <span className="inline-block h-2.5 w-2.5 rounded-full bg-emerald-500 animate-pulse" />
          <h2 className="text-base font-bold text-slate-900">
            Open Bill #{bill.id}
          </h2>
          <span className="rounded-full bg-indigo-100 px-2.5 py-0.5 text-xs font-semibold text-indigo-800">
            Speaking stores items here
          </span>
        </div>

        <button
          type="button"
          disabled={disabled}
          onClick={onDiscardBill}
          className="min-h-[48px] px-3 rounded-xl border border-slate-300 bg-slate-50 text-xs font-semibold text-slate-700 hover:bg-slate-100 disabled:opacity-50"
        >
          Discard
        </button>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
        <div>
          <label
            htmlFor="open-bill-customer"
            className="block text-xs font-semibold text-slate-600 mb-1"
          >
            Customer
          </label>
          <select
            id="open-bill-customer"
            disabled={disabled}
            value={bill.customer_id ? String(bill.customer_id) : ""}
            onChange={(e) => {
              const val = e.target.value;
              if (!val) {
                onUpdateMeta({ clear_customer: true });
              } else {
                onUpdateMeta({ customer_id: Number(val) });
              }
            }}
            className="w-full min-h-[48px] rounded-xl border border-slate-300 bg-white px-3 text-sm font-medium text-slate-900"
          >
            <option value="">Walk-in (cash)</option>
            {bill.customer_id &&
              !customers.some((c) => String(c.id) === String(bill.customer_id)) && (
                <option value={String(bill.customer_id)}>
                  {bill.customer_name || `Customer #${bill.customer_id}`}
                </option>
              )}
            {customers.map((c) => (
              <option key={c.id} value={String(c.id)}>
                {c.name}
              </option>
            ))}
          </select>
        </div>

        <div>
          <div className="block text-xs font-semibold text-slate-600 mb-1">
            Payment type
          </div>
          <div className="grid grid-cols-2 gap-2">
            <button
              type="button"
              disabled={disabled}
              onClick={() => onUpdateMeta({ payment_type: "cash" })}
              className={`min-h-[48px] rounded-xl text-sm font-bold border ${
                bill.payment_type === "cash"
                  ? "bg-emerald-600 text-white border-emerald-600"
                  : "bg-white text-slate-700 border-slate-300"
              }`}
            >
              Cash
            </button>
            <button
              type="button"
              disabled={disabled}
              onClick={() => onUpdateMeta({ payment_type: "credit" })}
              className={`min-h-[48px] rounded-xl text-sm font-bold border ${
                bill.payment_type === "credit"
                  ? "bg-amber-600 text-white border-amber-600"
                  : "bg-white text-slate-700 border-slate-300"
              }`}
            >
              Udhaar
            </button>
          </div>
        </div>
      </div>

      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-3 py-4 text-center text-sm text-slate-600">
          Abhi koi product nahi. Mic dabakar products boliye (e.g. "2 kilo chawal", "1 litre tel").
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm border-collapse">
            <thead>
              <tr className="border-b border-slate-200 text-left text-xs font-semibold uppercase text-slate-500">
                <th className="py-1.5 pr-2">Item</th>
                <th className="py-1.5 px-2 text-right">Qty</th>
                <th className="py-1.5 px-2 text-right">Rate</th>
                <th className="py-1.5 pl-2 text-right">Total</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {items.map((line, idx) => (
                <tr key={`${line.item}-${idx}`}>
                  <td className="py-2 pr-2 font-medium text-slate-900">
                    {line.item}
                  </td>
                  <td className="py-2 px-2 text-right text-slate-700 whitespace-nowrap">
                    {formatQty(line.qty, line.unit)}
                  </td>
                  <td className="py-2 px-2 text-right text-slate-600 whitespace-nowrap">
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

      {catalog.length > 0 && (
        <form onSubmit={handleQuickAdd} className="flex flex-wrap gap-2 pt-1">
          <select
            aria-label="Select product to add"
            disabled={disabled}
            value={selectedItemId}
            onChange={(e) => setSelectedItemId(e.target.value)}
            className="flex-1 min-w-[140px] min-h-[48px] rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-900"
          >
            <option value="">+ Quick add product...</option>
            {catalog.map((c) => (
              <option key={c.id} value={String(c.id)}>
                {c.name} ({formatRupees(c.price)}/{c.unit})
              </option>
            ))}
          </select>
          <input
            aria-label="Quantity"
            type="number"
            step="0.25"
            min="0.1"
            disabled={disabled}
            value={qtyInput}
            onChange={(e) => setQtyInput(e.target.value)}
            className="w-20 min-h-[48px] rounded-xl border border-slate-300 bg-white px-2.5 text-sm text-slate-900"
          />
          <button
            type="submit"
            disabled={disabled || !selectedItemId}
            className="min-h-[48px] px-4 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 disabled:bg-slate-300"
          >
            Add
          </button>
        </form>
      )}

      {transcripts.length > 0 && (
        <div className="rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-600">
          <span className="font-semibold text-slate-700">Voice log: </span>
          {transcripts.join(" • ")}
        </div>
      )}

      <div className="flex items-center justify-between pt-2 border-t border-slate-200">
        <span className="text-sm font-semibold text-slate-700">
          Running Total ({items.length} items)
        </span>
        <span className="text-2xl font-extrabold text-slate-900">
          {formatRupees(bill.total)}
        </span>
      </div>

      <button
        type="button"
        disabled={disabled || items.length === 0}
        onClick={onCloseBill}
        className="w-full min-h-[48px] rounded-xl bg-emerald-600 text-white font-bold text-base hover:bg-emerald-700 active:bg-emerald-800 disabled:bg-slate-300 disabled:text-slate-500"
      >
        Close & Save Bill ({formatRupees(bill.total)})
      </button>
    </section>
  );
}
