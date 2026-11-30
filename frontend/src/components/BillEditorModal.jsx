import React, { useEffect, useState } from "react";
import * as api from "../api";
import { formatDateIST, formatQty, formatRupees } from "../utils/format";

export default function BillEditorModal({
  bill,
  customers,
  catalog,
  onSaved,
  onClose,
  onError,
}) {
  const [draft, setDraft] = useState(bill);
  const [saving, setSaving] = useState(false);
  const [speakText, setSpeakText] = useState("");
  const [selectedCatalogId, setSelectedCatalogId] = useState("");
  const [addQty, setAddQty] = useState("1");

  useEffect(() => {
    setDraft(bill);
  }, [bill]);

  if (!draft) return null;

  const items = Array.isArray(draft.items) ? draft.items : [];

  async function syncItemsUpdate(nextItems, metaPatch = {}) {
    setSaving(true);
    try {
      const payload = {
        ...metaPatch,
        items: nextItems.map((line) => ({
          catalog_item_id: line.catalog_item_id || undefined,
          item_name: line.item,
          qty: Number(line.qty),
          unit: line.unit,
        })),
      };
      const updated = await api.updateBill(draft.id, payload);
      setDraft(updated);
      onSaved?.(updated);
    } catch (err) {
      onError?.(err.body?.message || err.message || "Update failed");
    } finally {
      setSaving(false);
    }
  }

  async function handleMetaChange(patch) {
    setSaving(true);
    try {
      const updated = await api.updateBill(draft.id, patch);
      setDraft(updated);
      onSaved?.(updated);
    } catch (err) {
      onError?.(err.body?.message || err.message || "Update failed");
    } finally {
      setSaving(false);
    }
  }

  async function handleAddCatalogItem(e) {
    e.preventDefault();
    if (!selectedCatalogId || saving) return;
    const q = Number(addQty);
    if (!q || q <= 0) return;

    const catItem = catalog.find(
      (c) => String(c.id) === String(selectedCatalogId)
    );
    setSaving(true);
    try {
      const updated = await api.addBillItem(draft.id, {
        catalog_item_id: Number(selectedCatalogId),
        qty: q,
        unit: catItem?.unit,
      });
      setDraft(updated);
      setSelectedCatalogId("");
      setAddQty("1");
      onSaved?.(updated);
    } catch (err) {
      onError?.(err.body?.message || err.message || "Could not add product");
    } finally {
      setSaving(false);
    }
  }

  async function handleSpeakAdd(e) {
    e.preventDefault();
    const t = speakText.trim();
    if (!t || saving) return;
    setSaving(true);
    try {
      const res = await api.speakIntoBill(draft.id, t);
      if (res.bill) {
        setDraft(res.bill);
        setSpeakText("");
        onSaved?.(res.bill);
      } else if (res.status === "needs_clarification") {
        onError?.(res.question || "Needs clarification — please be specific.");
      } else if (res.status === "error") {
        onError?.(res.speak_text || res.message || "Could not understand.");
      }
    } catch (err) {
      onError?.(err.body?.message || err.message || "Could not add spoken item");
    } finally {
      setSaving(false);
    }
  }

  function adjustQty(idx, delta) {
    const current = Number(items[idx].qty || 1);
    const nextQty = Math.max(0.25, Number((current + delta).toFixed(3)));
    const nextItems = items.map((it, i) =>
      i === idx ? { ...it, qty: nextQty } : it
    );
    syncItemsUpdate(nextItems);
  }

  function removeLine(idx) {
    const nextItems = items.filter((_, i) => i !== idx);
    syncItemsUpdate(nextItems);
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`Edit Bill #${draft.id}`}
      className="fixed inset-0 z-50 bg-slate-900/50 flex items-start justify-center p-3 pt-8 overflow-y-auto"
      onClick={onClose}
    >
      <div
        className="w-full max-w-[560px] rounded-2xl bg-white border border-slate-200 shadow-xl p-4 space-y-4 my-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-bold text-slate-900">
              Edit Bill #{draft.id}
            </h2>
            <p className="text-xs text-slate-500">
              {formatDateIST(draft.created_at)} •{" "}
              {draft.status === "open" ? "Open draft" : "Saved bill"}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close bill editor"
            className="min-h-[48px] min-w-[48px] inline-flex items-center justify-center rounded-xl border border-slate-200 text-slate-700 hover:bg-slate-100"
          >
            ✕
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
          <div>
            <label
              htmlFor="edit-bill-customer"
              className="block text-xs font-semibold text-slate-600 mb-1"
            >
              Customer
            </label>
            <select
              id="edit-bill-customer"
              disabled={saving}
              value={draft.customer_id ? String(draft.customer_id) : ""}
              onChange={(e) => {
                const val = e.target.value;
                if (!val) handleMetaChange({ clear_customer: true });
                else handleMetaChange({ customer_id: Number(val) });
              }}
              className="w-full min-h-[48px] rounded-xl border border-slate-300 bg-white px-3 text-sm font-medium text-slate-900"
            >
              <option value="">Walk-in (cash)</option>
              {draft.customer_id &&
                !customers.some((c) => String(c.id) === String(draft.customer_id)) && (
                  <option value={String(draft.customer_id)}>
                    {draft.customer_name || `Customer #${draft.customer_id}`}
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
              Payment Type
            </div>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                disabled={saving}
                onClick={() => handleMetaChange({ payment_type: "cash" })}
                className={`min-h-[48px] rounded-xl text-sm font-bold border ${
                  draft.payment_type === "cash"
                    ? "bg-emerald-600 text-white border-emerald-600"
                    : "bg-white text-slate-700 border-slate-300"
                }`}
              >
                Cash
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => handleMetaChange({ payment_type: "credit" })}
                className={`min-h-[48px] rounded-xl text-sm font-bold border ${
                  draft.payment_type === "credit"
                    ? "bg-amber-600 text-white border-amber-600"
                    : "bg-white text-slate-700 border-slate-300"
                }`}
              >
                Udhaar
              </button>
            </div>
          </div>
        </div>

        <div className="space-y-2">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Products in Bill
          </div>

          {items.length === 0 ? (
            <div className="rounded-xl border border-dashed border-slate-300 p-4 text-center text-sm text-slate-500">
              No products in this bill yet. Add one below.
            </div>
          ) : (
            <div className="divide-y divide-slate-100 rounded-xl border border-slate-200">
              {items.map((line, idx) => (
                <div
                  key={`${line.item}-${idx}`}
                  className="p-2.5 flex items-center justify-between gap-2 flex-wrap"
                >
                  <div className="min-w-0">
                    <div className="font-semibold text-slate-900">
                      {line.item}
                    </div>
                    <div className="text-xs text-slate-500">
                      {formatQty(line.qty, line.unit)} ×{" "}
                      {formatRupees(line.unit_price)} ={" "}
                      <span className="font-bold text-slate-800">
                        {formatRupees(line.line_total)}
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => adjustQty(idx, -1)}
                      aria-label={`Decrease ${line.item}`}
                      className="min-h-[48px] min-w-[48px] rounded-xl border border-slate-300 bg-slate-50 font-bold text-slate-800 hover:bg-slate-100"
                    >
                      −
                    </button>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => adjustQty(idx, 1)}
                      aria-label={`Increase ${line.item}`}
                      className="min-h-[48px] min-w-[48px] rounded-xl border border-slate-300 bg-slate-50 font-bold text-slate-800 hover:bg-slate-100"
                    >
                      +
                    </button>
                    <button
                      type="button"
                      disabled={saving}
                      onClick={() => removeLine(idx)}
                      aria-label={`Remove ${line.item}`}
                      className="min-h-[48px] px-3 rounded-xl border border-rose-200 bg-rose-50 text-xs font-semibold text-rose-700 hover:bg-rose-100"
                    >
                      Remove
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-2 rounded-xl bg-slate-50 p-3 border border-slate-200">
          <div className="text-xs font-bold text-slate-700">
            Forgot a product? Add it to this bill
          </div>

          <form onSubmit={handleAddCatalogItem} className="flex flex-wrap gap-2">
            <select
              aria-label="Choose forgotten product"
              disabled={saving}
              value={selectedCatalogId}
              onChange={(e) => setSelectedCatalogId(e.target.value)}
              className="flex-1 min-w-[150px] min-h-[48px] rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-900"
            >
              <option value="">Select from catalog...</option>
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
              disabled={saving}
              value={addQty}
              onChange={(e) => setAddQty(e.target.value)}
              className="w-20 min-h-[48px] rounded-xl border border-slate-300 bg-white px-2.5 text-sm text-slate-900"
            />
            <button
              type="submit"
              disabled={saving || !selectedCatalogId}
              className="min-h-[48px] px-4 rounded-xl bg-indigo-600 text-white text-sm font-semibold hover:bg-indigo-700 disabled:bg-slate-300"
            >
              + Add
            </button>
          </form>

          <form onSubmit={handleSpeakAdd} className="flex gap-2">
            <input
              type="text"
              disabled={saving}
              value={speakText}
              onChange={(e) => setSpeakText(e.target.value)}
              placeholder='Or type command: "1 kilo atta"'
              className="flex-1 min-w-0 min-h-[48px] rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-900"
            />
            <button
              type="submit"
              disabled={saving || !speakText.trim()}
              className="min-h-[48px] px-4 rounded-xl bg-slate-900 text-white text-sm font-semibold hover:bg-slate-800 disabled:bg-slate-300"
            >
              Add
            </button>
          </form>
        </div>

        <div className="flex items-center justify-between pt-2 border-t border-slate-200">
          <span className="text-sm font-semibold text-slate-700">
            Recalculated Total
          </span>
          <span className="text-2xl font-extrabold text-slate-900">
            {formatRupees(draft.total)}
          </span>
        </div>

        <button
          type="button"
          onClick={onClose}
          className="w-full min-h-[48px] rounded-xl bg-emerald-600 text-white font-bold text-base hover:bg-emerald-700"
        >
          Done Editing
        </button>
      </div>
    </div>
  );
}
