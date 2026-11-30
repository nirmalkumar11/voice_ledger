import React, { useState } from "react";

const DEMO_PHRASES = [
  "Ramesh Sharma ko 2 kilo chawal aur 1 litre tel udhaar",
  "2 kilo chawal aur ek Parle-G",
  "Sunita ke khate mein 340 likh do",
  "Sunita ne 200 diye",
  "Sunita ka kitna baaki hai",
  "Ramesh ko 1 kilo atta udhaar",
  "Aaj ka hisaab",
];

const QUICK_REPLIES = ["haan", "nahi", "nahi, 3 kilo"];

export default function DemoChips({ hasPreview, disabled, onSelect }) {
  const [open, setOpen] = useState(true);

  return (
    <div className="space-y-2">
      {hasPreview && (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50/60 p-2.5">
          <div className="text-xs font-semibold text-emerald-900 mb-1.5">
            Quick replies
          </div>
          <div className="flex flex-wrap gap-2">
            {QUICK_REPLIES.map((phrase) => (
              <button
                key={phrase}
                type="button"
                disabled={disabled}
                onClick={() => onSelect(phrase)}
                className="min-h-[48px] px-3.5 rounded-xl border border-emerald-300 bg-white text-sm font-semibold text-emerald-900 hover:bg-emerald-100 active:bg-emerald-200 disabled:opacity-50"
              >
                {phrase}
              </button>
            ))}
          </div>
        </div>
      )}

      <div className="rounded-xl border border-slate-200 bg-white">
        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          aria-expanded={open}
          className="w-full min-h-[48px] px-3 flex items-center justify-between text-sm font-semibold text-slate-800 hover:bg-slate-50 rounded-xl"
        >
          <span>Try these</span>
          <span className="text-xs text-slate-500">{open ? "Hide" : "Show"}</span>
        </button>

        {open && (
          <div className="px-3 pb-3 flex flex-wrap gap-2">
            {DEMO_PHRASES.map((phrase) => (
              <button
                key={phrase}
                type="button"
                disabled={disabled}
                onClick={() => onSelect(phrase)}
                className="min-h-[48px] px-3 py-2 rounded-xl border border-slate-300 bg-slate-50 text-left text-sm font-medium text-slate-800 hover:bg-indigo-50 hover:border-indigo-300 active:bg-indigo-100 disabled:opacity-50"
              >
                {phrase}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
