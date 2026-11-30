import React, { useState } from "react";
import { formatDateIST, formatQty, formatRupees } from "../utils/format";

export default function ProductsTab({ productSales, loading, onRefresh }) {
  const [query, setQuery] = useState("");
  const [expandedKey, setExpandedKey] = useState(null);

  const list = Array.isArray(productSales) ? productSales : [];
  const filtered = list.filter((p) =>
    p.item_name.toLowerCase().includes(query.trim().toLowerCase())
  );

  return (
    <section aria-label="Product-wise sales" className="space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-base font-bold text-slate-900">
          Product-wise Sales ({list.length})
        </h2>
        <button
          type="button"
          onClick={onRefresh}
          disabled={loading}
          className="min-h-[48px] px-4 rounded-xl border border-slate-300 bg-white text-sm font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50"
        >
          Refresh
        </button>
      </div>

      <input
        type="search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Search product (e.g. Chawal, Tel)..."
        aria-label="Search product sales"
        className="w-full min-h-[48px] rounded-xl border border-slate-300 bg-white px-3 text-sm text-slate-900 placeholder:text-slate-400"
      />

      {loading && list.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-600">
          Product sales load ho rahe hain...
        </div>
      ) : filtered.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-600">
          Abhi koi product sale record nahi hai
        </div>
      ) : (
        <div className="space-y-2.5">
          {filtered.map((prod) => {
            const key = `${prod.item_name}-${prod.unit}`;
            const isOpen = expandedKey === key;
            const customers = Array.isArray(prod.customers)
              ? prod.customers
              : [];
            const bills = Array.isArray(prod.bills) ? prod.bills : [];

            return (
              <div
                key={key}
                className="rounded-2xl border border-slate-200 bg-white overflow-hidden shadow-sm"
              >
                <button
                  type="button"
                  onClick={() => setExpandedKey(isOpen ? null : key)}
                  className="w-full min-h-[64px] px-4 py-3 flex items-center justify-between gap-3 text-left hover:bg-slate-50"
                >
                  <div className="min-w-0">
                    <div className="font-bold text-slate-900 truncate">
                      {prod.item_name}
                    </div>
                    <div className="text-xs text-slate-500">
                      {formatQty(prod.total_qty, prod.unit)} sold across{" "}
                      {prod.bill_count} {prod.bill_count === 1 ? "bill" : "bills"}{" "}
                      • {formatRupees(prod.unit_price)}/{prod.unit}
                    </div>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="text-base font-extrabold text-indigo-700">
                      {formatRupees(prod.total_revenue)}
                    </div>
                    <div className="text-xs text-slate-500">
                      {isOpen ? "Hide details" : "Details ▾"}
                    </div>
                  </div>
                </button>

                {isOpen && (
                  <div className="border-t border-slate-200 bg-slate-50 p-3 space-y-3">
                    <div>
                      <div className="text-xs font-bold uppercase tracking-wide text-slate-600 mb-1.5">
                        Customer-wise Breakdown
                      </div>
                      <div className="space-y-1">
                        {customers.map((c, idx) => (
                          <div
                            key={`${c.customer_name}-${idx}`}
                            className="flex items-center justify-between rounded-lg bg-white px-3 py-2 text-xs border border-slate-200"
                          >
                            <span className="font-semibold text-slate-800">
                              {c.customer_name} ({c.bill_count}{" "}
                              {c.bill_count === 1 ? "bill" : "bills"})
                            </span>
                            <span className="font-bold text-slate-900">
                              {formatQty(c.qty, prod.unit)} •{" "}
                              {formatRupees(c.revenue)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div>
                      <div className="text-xs font-bold uppercase tracking-wide text-slate-600 mb-1.5">
                        Bill-wise Entries
                      </div>
                      <div className="space-y-1">
                        {bills.map((b, idx) => (
                          <div
                            key={`${b.bill_id}-${idx}`}
                            className="flex items-center justify-between rounded-lg bg-white px-3 py-2 text-xs border border-slate-200"
                          >
                            <span className="text-slate-700">
                              <span className="font-bold text-slate-900">
                                Bill #{b.bill_id}
                              </span>{" "}
                              • {b.customer_name} • {formatDateIST(b.date)}
                            </span>
                            <span className="font-bold text-slate-900 whitespace-nowrap">
                              {formatQty(b.qty, prod.unit)} •{" "}
                              {formatRupees(b.line_total)}
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
