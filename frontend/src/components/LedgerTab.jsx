import React from "react";
import { formatDateIST, formatQty, formatRupees } from "../utils/format";

function formatCustomerBalance(balance, totalSales = 0) {
  const num = Number(balance || 0);
  if (num > 0) {
    return {
      text: `${formatRupees(num)} baaki`,
      cls: "text-amber-800 font-bold",
    };
  }
  if (num < 0) {
    return {
      text: `${formatRupees(Math.abs(num))} advance`,
      cls: "text-emerald-700 font-bold",
    };
  }
  if (Number(totalSales || 0) > 0) {
    return {
      text: "₹0 baaki (Paid)",
      cls: "text-emerald-700 font-semibold",
    };
  }
  return {
    text: "₹0",
    cls: "text-slate-500 font-medium",
  };
}

export default function LedgerTab({
  customers,
  customersLoading,
  ledger,
  customerProducts,
  ledgerLoading,
  onSelectCustomer,
  onBack,
  onRefresh,
}) {
  if (ledgerLoading) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-600">
        Khata load ho raha hai...
      </div>
    );
  }

  if (ledger) {
    const entries = Array.isArray(ledger.entries) ? ledger.entries : [];
    const products = Array.isArray(customerProducts) ? customerProducts : [];
    const balInfo = formatCustomerBalance(ledger.balance, ledger.total_sales);

    return (
      <section aria-label="Customer ledger" className="space-y-3">
        <div className="flex items-center justify-between gap-2">
          <button
            type="button"
            onClick={onBack}
            className="min-h-[48px] px-4 rounded-xl border border-slate-300 bg-white text-sm font-semibold text-slate-800 hover:bg-slate-50 active:bg-slate-100"
          >
            ← Back
          </button>
          <button
            type="button"
            onClick={() => {
              onRefresh?.();
              onSelectCustomer(ledger.customer.id);
            }}
            className="min-h-[48px] px-4 rounded-xl border border-slate-300 bg-white text-sm font-semibold text-slate-800 hover:bg-slate-50"
          >
            Refresh
          </button>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-4 flex items-center justify-between gap-3 flex-wrap">
          <div>
            <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              Customer
            </div>
            <h2 className="text-lg font-bold text-slate-900">
              {ledger.customer?.name}
            </h2>
            {Number(ledger.total_sales || 0) > 0 && (
              <div className="mt-0.5 text-xs font-semibold text-slate-600">
                Total Sales:{" "}
                <span className="text-indigo-700 font-bold">
                  {formatRupees(ledger.total_sales)}
                </span>
                {Number(ledger.cash_sales || 0) > 0 && (
                  <span className="text-slate-500">
                    {" "}
                    (Cash: {formatRupees(ledger.cash_sales)})
                  </span>
                )}
              </div>
            )}
          </div>
          <div className="text-right">
            <div className="text-xs text-slate-500">Udhaar Balance</div>
            <div className={`text-xl ${balInfo.cls}`}>{balInfo.text}</div>
          </div>
        </div>

        {products.length > 0 && (
          <div className="rounded-2xl border border-slate-200 bg-white p-3.5 space-y-2">
            <h3 className="text-xs font-bold uppercase tracking-wide text-slate-500">
              Products Bought (Customer-wise)
            </h3>
            <div className="flex flex-wrap gap-2">
              {products.map((p) => (
                <div
                  key={`${p.item_name}-${p.unit}`}
                  className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs"
                >
                  <span className="font-bold text-slate-900">
                    {p.item_name}
                  </span>{" "}
                  <span className="text-slate-600">
                    {formatQty(p.total_qty, p.unit)}
                  </span>{" "}
                  <span className="font-semibold text-indigo-700">
                    ({formatRupees(p.total_revenue)})
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        {entries.length === 0 ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-600">
            Abhi koi entry nahi
          </div>
        ) : (
          <div className="rounded-2xl border border-slate-200 bg-white overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-left text-xs font-semibold uppercase text-slate-600">
                  <th className="py-2.5 px-3">Date</th>
                  <th className="py-2.5 px-2">Details</th>
                  <th className="py-2.5 px-2 text-right">Cash</th>
                  <th className="py-2.5 px-2 text-right">Udhaar</th>
                  <th className="py-2.5 px-2 text-right">Jama</th>
                  <th className="py-2.5 px-3 text-right">Balance</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {entries.map((entry) => (
                  <tr key={entry.id}>
                    <td className="py-2.5 px-3 text-xs text-slate-600 whitespace-nowrap">
                      {formatDateIST(entry.date)}
                    </td>
                    <td className="py-2.5 px-2 text-slate-900 font-medium">
                      {entry.description}
                    </td>
                    <td className="py-2.5 px-2 text-right font-semibold text-emerald-700 whitespace-nowrap">
                      {Number(entry.cash_paid) > 0
                        ? formatRupees(entry.cash_paid)
                        : "—"}
                    </td>
                    <td className="py-2.5 px-2 text-right font-semibold text-amber-800 whitespace-nowrap">
                      {Number(entry.credit_added) > 0
                        ? `+${formatRupees(entry.credit_added)}`
                        : "—"}
                    </td>
                    <td className="py-2.5 px-2 text-right font-semibold text-emerald-700 whitespace-nowrap">
                      {Number(entry.payment_received) > 0
                        ? `−${formatRupees(entry.payment_received)}`
                        : "—"}
                    </td>
                    <td className="py-2.5 px-3 text-right font-bold text-slate-900 whitespace-nowrap">
                      {formatRupees(entry.running_balance)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    );
  }

  return (
    <section aria-label="Customers list" className="space-y-3">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-bold text-slate-900">Customers</h2>
        <button
          type="button"
          onClick={onRefresh}
          disabled={customersLoading}
          className="min-h-[48px] px-4 rounded-xl border border-slate-300 bg-white text-sm font-semibold text-slate-800 hover:bg-slate-50 disabled:opacity-50"
        >
          Refresh
        </button>
      </div>

      {customersLoading && customers.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-600">
          Customers load ho rahe hain...
        </div>
      ) : customers.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-600">
          Abhi koi customer nahi
        </div>
      ) : (
        <div className="space-y-2">
          {customers.map((cust) => {
            const bal = formatCustomerBalance(cust.balance, cust.total_sales);
            const hasSales =
              Number(cust.total_sales || 0) > 0 || Number(cust.bill_count || 0) > 0;
            return (
              <button
                key={cust.id}
                type="button"
                onClick={() => onSelectCustomer(cust.id)}
                className="w-full min-h-[56px] rounded-2xl border border-slate-200 bg-white px-4 py-3 flex items-center justify-between gap-2 text-left hover:border-indigo-300 hover:bg-indigo-50/30 active:bg-indigo-50"
              >
                <div className="min-w-0">
                  <div className="font-bold text-slate-900 truncate">
                    {cust.name}
                  </div>
                  {cust.phone && (
                    <div className="text-xs text-slate-500">{cust.phone}</div>
                  )}
                  {hasSales && (
                    <div className="text-xs font-medium text-indigo-700 mt-0.5">
                      Sales: {formatRupees(cust.total_sales)}
                      {Number(cust.bill_count || 0) > 0
                        ? ` • ${cust.bill_count} ${
                            cust.bill_count === 1 ? "bill" : "bills"
                          }`
                        : ""}
                    </div>
                  )}
                </div>
                <div className="text-right whitespace-nowrap">
                  {hasSales && (
                    <div className="text-sm font-extrabold text-slate-900">
                      {formatRupees(cust.total_sales)}
                    </div>
                  )}
                  <div className={`text-xs whitespace-nowrap ${bal.cls}`}>
                    {bal.text}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      )}
    </section>
  );
}
