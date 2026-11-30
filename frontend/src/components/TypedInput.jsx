import React, { useState } from "react";

export default function TypedInput({ value, onChange, disabled, onSend }) {
  const [localText, setLocalText] = useState("");
  const isControlled = value !== undefined;
  const text = isControlled ? value : localText;

  function updateText(next) {
    if (isControlled) {
      onChange?.(next);
    } else {
      setLocalText(next);
    }
  }

  function handleSubmit(e) {
    e.preventDefault();
    const trimmed = text.trim();
    if (!trimmed || disabled) return;
    onSend(trimmed);
    updateText("");
  }

  return (
    <form onSubmit={handleSubmit} className="space-y-1.5">
      <label
        htmlFor="typed-transcript"
        className="block text-xs font-semibold text-slate-700"
      >
        Type instead (testing)
      </label>
      <div className="flex gap-2">
        <input
          id="typed-transcript"
          type="text"
          value={text}
          onChange={(e) => updateText(e.target.value)}
          disabled={disabled}
          placeholder="e.g. Ramesh Sharma ko 2 kilo chawal udhaar"
          className="flex-1 min-w-0 min-h-[48px] rounded-xl border border-slate-300 bg-white px-3 text-base text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:outline-none focus:ring-2 focus:ring-indigo-200 disabled:bg-slate-100"
        />
        <button
          type="submit"
          disabled={disabled || !text.trim()}
          className="min-h-[48px] px-4 rounded-xl bg-slate-900 text-white font-semibold text-sm hover:bg-slate-800 active:bg-slate-950 disabled:bg-slate-300 disabled:text-slate-500"
        >
          Send
        </button>
      </div>
    </form>
  );
}
