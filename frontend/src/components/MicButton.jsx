import React from "react";

const STATUS_LINES = {
  listening: "Boliye...",
  thinking: "Soch raha hoon...",
  speaking: "Bol raha hoon...",
  idle: "Mic dabaiye aur boliye",
  unsupported: "Voice input ke liye Chrome ya Edge use karein",
};

export default function MicButton({
  phase,
  supported,
  disabled,
  micLang,
  onChangeMicLang,
  onClick,
}) {
  const effectiveState = !supported ? "unsupported" : phase;

  let buttonClass =
    "bg-indigo-600 text-white hover:bg-indigo-700 active:bg-indigo-800 shadow-lg";
  let ariaLabel = "Start listening";

  if (effectiveState === "listening") {
    buttonClass =
      "bg-rose-600 text-white ring-8 ring-rose-200 animate-pulse shadow-lg";
    ariaLabel = "Stop listening";
  } else if (effectiveState === "thinking") {
    buttonClass = "bg-amber-500 text-white cursor-wait opacity-90";
    ariaLabel = "Thinking";
  } else if (effectiveState === "speaking") {
    buttonClass =
      "bg-emerald-600 text-white ring-8 ring-emerald-200 shadow-lg";
    ariaLabel = "Stop speaking and start listening";
  } else if (effectiveState === "unsupported") {
    buttonClass = "bg-slate-300 text-slate-600 cursor-not-allowed";
    ariaLabel = "Voice needs Chrome or Edge";
  }

  return (
    <div className="flex flex-col items-center py-3">
      <button
        type="button"
        onClick={onClick}
        disabled={
          disabled ||
          effectiveState === "thinking" ||
          effectiveState === "unsupported"
        }
        title={
          effectiveState === "unsupported"
            ? "Voice needs Chrome or Edge"
            : ariaLabel
        }
        aria-label={ariaLabel}
        className={`w-24 h-24 rounded-full inline-flex items-center justify-center transition-all focus:outline-none focus:ring-4 focus:ring-indigo-300 ${buttonClass}`}
      >
        {effectiveState === "listening" && (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="currentColor"
            className="w-10 h-10"
            aria-hidden="true"
          >
            <rect x="6" y="6" width="12" height="12" rx="2" />
          </svg>
        )}

        {effectiveState === "thinking" && (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            className="w-10 h-10 animate-spin"
            aria-hidden="true"
          >
            <circle
              cx="12"
              cy="12"
              r="9"
              stroke="currentColor"
              strokeWidth="3"
              className="opacity-30"
            />
            <path
              d="M21 12a9 9 0 00-9-9"
              stroke="currentColor"
              strokeWidth="3"
              strokeLinecap="round"
            />
          </svg>
        )}

        {effectiveState === "speaking" && (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            className="w-10 h-10"
            aria-hidden="true"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M11 5L6 9H2v6h4l5 4V5z"
            />
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M15.54 8.46a5 5 0 010 7.07M19.07 4.93a10 10 0 010 14.14"
            />
          </svg>
        )}

        {(effectiveState === "idle" || effectiveState === "unsupported") && (
          <svg
            xmlns="http://www.w3.org/2000/svg"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="2"
            className="w-10 h-10"
            aria-hidden="true"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M12 1a3 3 0 00-3 3v8a3 3 0 006 0V4a3 3 0 00-3-3z"
            />
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              d="M19 10v2a7 7 0 01-14 0v-2M12 19v4M8 23h8"
            />
          </svg>
        )}
      </button>

      <p className="mt-2 text-sm font-semibold text-slate-700 text-center">
        {STATUS_LINES[effectiveState] || STATUS_LINES.idle}
      </p>

      {supported && onChangeMicLang && (
        <div
          role="group"
          aria-label="Mic language"
          className="mt-2 inline-flex rounded-full border border-slate-200 bg-white p-0.5 shadow-sm"
        >
          <button
            type="button"
            disabled={disabled || effectiveState === "listening"}
            onClick={() => onChangeMicLang("hi-IN")}
            className={`min-h-[48px] px-3.5 rounded-full text-xs font-semibold transition-colors disabled:opacity-60 ${
              micLang === "hi-IN"
                ? "bg-indigo-600 text-white"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            Hindi (hi-IN)
          </button>
          <button
            type="button"
            disabled={disabled || effectiveState === "listening"}
            onClick={() => onChangeMicLang("en-IN")}
            className={`min-h-[48px] px-3.5 rounded-full text-xs font-semibold transition-colors disabled:opacity-60 ${
              micLang === "en-IN"
                ? "bg-indigo-600 text-white"
                : "text-slate-600 hover:text-slate-900"
            }`}
          >
            English (en-IN)
          </button>
        </div>
      )}
    </div>
  );
}
