import React from "react";

export default function Header({
  online,
  health,
  voiceSupported,
  onToggleSettings,
}) {
  let connectionLabel = "Online";
  let connectionClass = "bg-emerald-100 text-emerald-800 border-emerald-300";

  if (!online) {
    connectionLabel = "Offline";
    connectionClass = "bg-rose-100 text-rose-800 border-rose-300";
  } else if (health.checked && !health.ok) {
    connectionLabel = "Backend unreachable";
    connectionClass = "bg-rose-100 text-rose-800 border-rose-300";
  }

  const aiLabel = health.llmEnabled
    ? "AI parser: on"
    : "AI parser: key not set (rule mode)";
  const aiClass = health.llmEnabled
    ? "bg-indigo-100 text-indigo-800 border-indigo-300"
    : "bg-amber-100 text-amber-900 border-amber-300";

  const voiceLabel = voiceSupported
    ? "Voice: ready"
    : "Voice: not supported, use typed input";
  const voiceClass = voiceSupported
    ? "bg-sky-100 text-sky-900 border-sky-300"
    : "bg-slate-200 text-slate-800 border-slate-300";

  return (
    <header className="bg-white border-b border-slate-200 px-3 py-3">
      <div className="flex items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold tracking-tight text-slate-900">
            Awaaz Khata
          </h1>
          <p className="text-xs text-slate-600">Bolkar bill aur udhaar likhein</p>
        </div>
        <button
          type="button"
          onClick={onToggleSettings}
          aria-label="Settings"
          className="min-h-[48px] min-w-[48px] inline-flex items-center justify-center rounded-xl border border-slate-300 bg-slate-50 text-slate-800 hover:bg-slate-100 active:bg-slate-200"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            className="w-6 h-6"
            aria-hidden="true"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z"
            />
            <circle cx="12" cy="12" r="3" />
          </svg>
        </button>
      </div>

      <div className="mt-2.5 flex flex-wrap gap-1.5">
        <span
          className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${connectionClass}`}
        >
          {connectionLabel}
        </span>
        <span
          className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${aiClass}`}
        >
          {aiLabel}
        </span>
        <span
          className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium border ${voiceClass}`}
        >
          {voiceLabel}
        </span>
      </div>
    </header>
  );
}
