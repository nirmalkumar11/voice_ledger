import React from "react";

export default function ClarificationCard({
  clarification,
  disabled,
  onSelectOption,
  onCancel,
}) {
  if (!clarification) return null;

  const options = Array.isArray(clarification.options)
    ? clarification.options
    : [];

  return (
    <section
      aria-label="Clarification needed"
      className="rounded-2xl border-2 border-amber-400 bg-amber-50/50 p-4 shadow-sm space-y-3"
    >
      <div className="text-xs font-bold uppercase tracking-wide text-amber-800">
        Jawab chahiye
      </div>

      <h2 className="text-lg font-bold text-slate-900 break-words">
        {clarification.question}
      </h2>

      {options.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {options.map((opt) => (
            <button
              key={opt}
              type="button"
              disabled={disabled}
              onClick={() => onSelectOption(opt)}
              className="min-h-[48px] flex-1 min-w-[140px] rounded-xl border border-amber-400 bg-white px-4 py-2 text-base font-semibold text-slate-900 hover:bg-amber-100 active:bg-amber-200 disabled:opacity-50"
            >
              {opt}
            </button>
          ))}
        </div>
      )}

      <p className="text-xs text-slate-700">
        Bolkar bhi jawab de sakte hain.
      </p>

      <div className="pt-1">
        <button
          type="button"
          onClick={onCancel}
          disabled={disabled}
          className="min-h-[48px] w-full rounded-xl border border-slate-300 bg-white px-4 text-sm font-semibold text-slate-800 hover:bg-slate-100 active:bg-slate-200 disabled:opacity-50"
        >
          Cancel
        </button>
      </div>
    </section>
  );
}
