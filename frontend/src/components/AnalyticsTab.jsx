import React, { useState } from "react";
import { formatQty, formatRupees } from "../utils/format";

function DailySalesChart({ series }) {
  const [activeIdx, setActiveIdx] = useState(null);

  if (!Array.isArray(series) || series.length === 0) return null;

  const maxTotal = Math.max(
    1,
    ...series.map((d) => Number(d.total || 0))
  );
  const chartHeight = 140;
  const barWidth = 28;
  const gap = 16;
  const svgWidth = series.length * (barWidth + gap) + 20;
  const activePoint =
    activeIdx !== null && series[activeIdx] ? series[activeIdx] : null;
  const activeX =
    activeIdx !== null ? 14 + activeIdx * (barWidth + gap) : 0;
  const tooltipLeftPct =
    activeIdx !== null ? ((activeX + barWidth / 2) / svgWidth) * 100 : 50;
  const tooltipTransform =
    activeIdx !== null && activeIdx <= 1
      ? "translateX(-15%)"
      : activeIdx !== null && activeIdx >= series.length - 2
      ? "translateX(-85%)"
      : "translateX(-50%)";

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-2">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <h3 className="text-sm font-bold text-slate-900">
          Daily Sales Trend (Last 7 Days)
        </h3>
        <div className="flex items-center gap-3 text-xs font-semibold">
          <span className="inline-flex items-center gap-1 text-emerald-700">
            <span className="h-2.5 w-2.5 rounded-sm bg-emerald-500" />
            Cash
          </span>
          <span className="inline-flex items-center gap-1 text-amber-800">
            <span className="h-2.5 w-2.5 rounded-sm bg-amber-500" />
            Udhaar
          </span>
        </div>
      </div>

      <div className="relative">
        {activePoint && (
          <div
            role="tooltip"
            className="pointer-events-none absolute bottom-full mb-1.5 z-20 min-w-[156px] rounded-xl bg-slate-900 px-3 py-2 text-xs text-white shadow-lg"
            style={{
              left: `${Math.min(92, Math.max(8, tooltipLeftPct))}%`,
              transform: tooltipTransform,
            }}
          >
            <div className="font-bold text-slate-100 border-b border-slate-700 pb-1 mb-1 flex items-center justify-between gap-2">
              <span>{activePoint.label}</span>
              <span className="text-[11px] font-medium text-slate-300">
                {activePoint.bills}{" "}
                {activePoint.bills === 1 ? "bill" : "bills"}
              </span>
            </div>
            <div className="flex items-center justify-between gap-3">
              <span className="inline-flex items-center gap-1 text-emerald-300">
                <span className="h-2 w-2 rounded-full bg-emerald-400" />
                Cash
              </span>
              <span className="font-semibold">
                {formatRupees(activePoint.cash)}
              </span>
            </div>
            <div className="flex items-center justify-between gap-3">
              <span className="inline-flex items-center gap-1 text-amber-300">
                <span className="h-2 w-2 rounded-full bg-amber-400" />
                Udhaar
              </span>
              <span className="font-semibold">
                {formatRupees(activePoint.credit)}
              </span>
            </div>
            <div className="mt-1 pt-1 border-t border-slate-700 flex items-center justify-between gap-3 font-bold text-white">
              <span>Total</span>
              <span>{formatRupees(activePoint.total)}</span>
            </div>
          </div>
        )}

        <div className="overflow-x-auto">
          <svg
            viewBox={`0 0 ${svgWidth} ${chartHeight + 40}`}
            className="w-full min-w-[300px] h-48"
            role="img"
            aria-label="Daily sales bar chart"
            onMouseLeave={() => setActiveIdx(null)}
          >
            {series.map((point, idx) => {
              const x = 14 + idx * (barWidth + gap);
              const cashVal = Number(point.cash || 0);
              const creditVal = Number(point.credit || 0);
              const totalVal = Number(point.total || 0);

              const cashH = Math.round((cashVal / maxTotal) * chartHeight);
              const creditH = Math.round((creditVal / maxTotal) * chartHeight);
              const cashY = chartHeight + 14 - cashH;
              const creditY = cashY - creditH;
              const isActive = activeIdx === idx;

              return (
                <g
                  key={point.date}
                  tabIndex={0}
                  role="button"
                  aria-label={`${point.label}: Total ${formatRupees(
                    totalVal
                  )}, Cash ${formatRupees(cashVal)}, Udhaar ${formatRupees(
                    creditVal
                  )}, ${point.bills || 0} bills`}
                  className="cursor-pointer focus:outline-none"
                  onMouseEnter={() => setActiveIdx(idx)}
                  onMouseLeave={() =>
                    setActiveIdx((prev) => (prev === idx ? null : prev))
                  }
                  onFocus={() => setActiveIdx(idx)}
                  onBlur={() =>
                    setActiveIdx((prev) => (prev === idx ? null : prev))
                  }
                  onClick={() =>
                    setActiveIdx((prev) => (prev === idx ? null : idx))
                  }
                >
                  <title>
                    {`${point.label} (${point.bills || 0} ${
                      point.bills === 1 ? "bill" : "bills"
                    }): Total ${formatRupees(totalVal)} | Cash ${formatRupees(
                      cashVal
                    )} | Udhaar ${formatRupees(creditVal)}`}
                  </title>
                  <rect
                    x={x}
                    y={14}
                    width={barWidth}
                    height={chartHeight}
                    rx={6}
                    fill={isActive ? "#e2e8f0" : "#f1f5f9"}
                    stroke={isActive ? "#6366f1" : "none"}
                    strokeWidth={isActive ? 1.5 : 0}
                  />
                  {cashH > 0 && (
                    <rect
                      x={x}
                      y={cashY}
                      width={barWidth}
                      height={cashH}
                      rx={creditH > 0 ? 0 : 4}
                      fill="#10b981"
                    />
                  )}
                  {creditH > 0 && (
                    <rect
                      x={x}
                      y={creditY}
                      width={barWidth}
                      height={creditH}
                      rx={4}
                      fill="#f59e0b"
                    />
                  )}
                  {totalVal > 0 && (
                    <text
                      x={x + barWidth / 2}
                      y={Math.max(10, creditY - 4)}
                      textAnchor="middle"
                      fontSize="9"
                      fontWeight="700"
                      fill="#334155"
                    >
                      ₹{totalVal}
                    </text>
                  )}
                  <text
                    x={x + barWidth / 2}
                    y={chartHeight + 30}
                    textAnchor="middle"
                    fontSize="10"
                    fontWeight="600"
                    fill={isActive ? "#0f172a" : "#64748b"}
                  >
                    {point.label}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      </div>
    </div>
  );
}

function PaymentMixChart({ mix }) {
  if (!mix) return null;
  const cashPct = Number(mix.cash_pct || 0);
  const creditPct = Number(mix.credit_pct || 0);
  const radius = 42;
  const circumference = 2 * Math.PI * radius;
  const cashLen = (cashPct / 100) * circumference;
  const creditLen = (creditPct / 100) * circumference;

  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3">
      <h3 className="text-sm font-bold text-slate-900">Cash vs Udhaar Split</h3>
      <div className="flex items-center gap-4 flex-wrap">
        <svg
          width="110"
          height="110"
          viewBox="0 0 110 110"
          role="img"
          aria-label="Cash vs Udhaar donut chart"
        >
          <circle
            cx="55"
            cy="55"
            r={radius}
            fill="none"
            stroke="#e2e8f0"
            strokeWidth="14"
          />
          {cashLen > 0 && (
            <circle
              cx="55"
              cy="55"
              r={radius}
              fill="none"
              stroke="#10b981"
              strokeWidth="14"
              strokeDasharray={`${cashLen} ${circumference}`}
              transform="rotate(-90 55 55)"
            />
          )}
          {creditLen > 0 && (
            <circle
              cx="55"
              cy="55"
              r={radius}
              fill="none"
              stroke="#f59e0b"
              strokeWidth="14"
              strokeDasharray={`${creditLen} ${circumference}`}
              strokeDashoffset={-cashLen}
              transform="rotate(-90 55 55)"
            />
          )}
          <text
            x="55"
            y="53"
            textAnchor="middle"
            fontSize="12"
            fontWeight="800"
            fill="#0f172a"
          >
            {cashPct}%
          </text>
          <text
            x="55"
            y="66"
            textAnchor="middle"
            fontSize="9"
            fontWeight="600"
            fill="#64748b"
          >
            Cash
          </text>
        </svg>

        <div className="flex-1 min-w-[160px] space-y-2 text-sm">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-2 font-semibold text-emerald-800">
              <span className="h-3 w-3 rounded-full bg-emerald-500" />
              Cash Sales ({cashPct}%)
            </span>
            <span className="font-bold text-slate-900">
              {formatRupees(mix.cash)}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-2 font-semibold text-amber-800">
              <span className="h-3 w-3 rounded-full bg-amber-500" />
              Udhaar ({creditPct}%)
            </span>
            <span className="font-bold text-slate-900">
              {formatRupees(mix.credit)}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function AnalyticsTab({ analytics, loading, onRefresh }) {
  if (loading && !analytics) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center text-sm text-slate-600">
        Sales charts load ho rahe hain...
      </div>
    );
  }

  if (!analytics) {
    return (
      <div className="rounded-2xl border border-slate-200 bg-white p-6 text-center space-y-3">
        <div className="text-sm text-slate-600">Analytics data unavailable</div>
        <button
          type="button"
          onClick={onRefresh}
          className="min-h-[48px] px-4 rounded-xl border border-slate-300 bg-white text-sm font-semibold text-slate-800"
        >
          Retry
        </button>
      </div>
    );
  }

  const { kpis, daily_series, top_products, payment_mix, top_customers } =
    analytics;
  const maxCustSpent = Math.max(
    1,
    ...(top_customers || []).map((c) => Number(c.total_spent || 0))
  );

  return (
    <section aria-label="Sales analytics" className="space-y-4">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-base font-bold text-slate-900">
          Sales Visualization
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

      <div className="grid grid-cols-2 gap-3">
        <div className="rounded-2xl border border-indigo-200 bg-indigo-50 p-3.5">
          <div className="text-xs font-semibold uppercase text-indigo-700">
            Total Revenue
          </div>
          <div className="mt-1 text-xl font-extrabold text-indigo-950">
            {formatRupees(kpis.total_revenue)}
          </div>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-3.5">
          <div className="text-xs font-semibold uppercase text-slate-500">
            Total Bills
          </div>
          <div className="mt-1 text-xl font-extrabold text-slate-900">
            {kpis.bill_count}
          </div>
        </div>
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-3.5">
          <div className="text-xs font-semibold uppercase text-emerald-700">
            Payments Received
          </div>
          <div className="mt-1 text-xl font-extrabold text-emerald-950">
            {formatRupees(kpis.payments_received)}
          </div>
        </div>
        <div className="rounded-2xl border border-slate-200 bg-white p-3.5">
          <div className="text-xs font-semibold uppercase text-slate-500">
            Avg Bill Value
          </div>
          <div className="mt-1 text-xl font-extrabold text-slate-900">
            {formatRupees(kpis.avg_bill_value)}
          </div>
        </div>
      </div>

      <DailySalesChart series={daily_series} />

      <PaymentMixChart mix={payment_mix} />

      <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3">
        <h3 className="text-sm font-bold text-slate-900">
          Top Products by Revenue
        </h3>
        {!top_products || top_products.length === 0 ? (
          <p className="text-sm text-slate-500">Abhi koi product sale nahi hai.</p>
        ) : (
          <div className="space-y-2.5">
            {top_products.map((p) => (
              <div key={`${p.item_name}-${p.unit}`} className="space-y-1">
                <div className="flex items-center justify-between text-xs font-semibold">
                  <span className="text-slate-800">
                    {p.item_name} ({formatQty(p.qty, p.unit)})
                  </span>
                  <span className="text-slate-900 font-bold">
                    {formatRupees(p.revenue)} ({p.share_pct}%)
                  </span>
                </div>
                <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
                  <div
                    className="h-full rounded-full bg-indigo-600"
                    style={{ width: `${Math.min(100, Math.max(4, p.share_pct))}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="rounded-2xl border border-slate-200 bg-white p-4 space-y-3">
        <h3 className="text-sm font-bold text-slate-900">
          Top Customers (Customer-wise Sales)
        </h3>
        {!top_customers || top_customers.length === 0 ? (
          <p className="text-sm text-slate-500">Abhi koi customer sale nahi hai.</p>
        ) : (
          <div className="space-y-2.5">
            {top_customers.map((c, idx) => {
              const pct = Math.round(
                (Number(c.total_spent || 0) / maxCustSpent) * 100
              );
              return (
                <div key={`${c.customer_name}-${idx}`} className="space-y-1">
                  <div className="flex items-center justify-between text-xs font-semibold">
                    <span className="text-slate-800">
                      {c.customer_name} ({c.bill_count}{" "}
                      {c.bill_count === 1 ? "bill" : "bills"})
                    </span>
                    <span className="text-slate-900 font-bold">
                      {formatRupees(c.total_spent)}
                    </span>
                  </div>
                  <div className="h-2.5 w-full rounded-full bg-slate-100 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-amber-500"
                      style={{ width: `${Math.min(100, Math.max(4, pct))}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
