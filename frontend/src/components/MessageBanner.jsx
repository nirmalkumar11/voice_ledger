import React, { useEffect } from "react";

const STYLES = {
  info: "bg-sky-50 border-sky-300 text-sky-900",
  success: "bg-emerald-50 border-emerald-300 text-emerald-900",
  error: "bg-rose-50 border-rose-300 text-rose-900",
};

export default function MessageBanner({ banner, onDismiss }) {
  useEffect(() => {
    if (!banner || banner.type === "error") return undefined;
    const timer = setTimeout(() => {
      onDismiss();
    }, 6000);
    return () => clearTimeout(timer);
  }, [banner, onDismiss]);

  if (!banner) return null;

  const style = STYLES[banner.type] || STYLES.info;

  return (
    <div
      role="status"
      className={`flex items-center justify-between gap-2 rounded-xl border px-3 py-2.5 text-sm font-medium ${style}`}
    >
      <span className="break-words">{banner.text}</span>
      <button
        type="button"
        onClick={onDismiss}
        aria-label="Dismiss message"
        className="min-h-[48px] min-w-[48px] -my-2 -mr-2 inline-flex items-center justify-center rounded-lg text-current opacity-80 hover:opacity-100"
      >
        ✕
      </button>
    </div>
  );
}
