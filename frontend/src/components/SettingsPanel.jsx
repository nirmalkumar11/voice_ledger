import React from "react";

export default function SettingsPanel({
  open,
  settings,
  onChange,
  onClose,
}) {
  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Settings"
      className="fixed inset-0 z-50 bg-slate-900/40 flex items-start justify-center p-3 pt-14"
      onClick={onClose}
    >
      <div
        className="w-full max-w-[420px] rounded-2xl bg-white border border-slate-200 shadow-xl p-4 space-y-4"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-bold text-slate-900">Settings</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close settings"
            className="min-h-[48px] min-w-[48px] inline-flex items-center justify-center rounded-xl border border-slate-200 text-slate-700 hover:bg-slate-100"
          >
            ✕
          </button>
        </div>

        <div className="space-y-3">
          <div>
            <label
              htmlFor="setting-mic-lang"
              className="block text-sm font-semibold text-slate-800 mb-1"
            >
              Mic language
            </label>
            <select
              id="setting-mic-lang"
              value={settings.micLang}
              onChange={(e) => onChange({ micLang: e.target.value })}
              className="w-full min-h-[48px] rounded-xl border border-slate-300 bg-white px-3 text-sm font-medium text-slate-900"
            >
              <option value="hi-IN">Hindi / Hinglish (hi-IN)</option>
              <option value="en-IN">English India (en-IN)</option>
            </select>
          </div>

          <div>
            <label
              htmlFor="setting-reply-lang"
              className="block text-sm font-semibold text-slate-800 mb-1"
            >
              Reply language
            </label>
            <select
              id="setting-reply-lang"
              value={settings.replyLang}
              onChange={(e) => onChange({ replyLang: e.target.value })}
              className="w-full min-h-[48px] rounded-xl border border-slate-300 bg-white px-3 text-sm font-medium text-slate-900"
            >
              <option value="hinglish">Hinglish</option>
              <option value="en">English</option>
            </select>
          </div>

          <label className="min-h-[48px] flex items-center justify-between gap-3 rounded-xl border border-slate-200 px-3 py-2 cursor-pointer">
            <span className="text-sm font-semibold text-slate-800">
              Voice replies
            </span>
            <input
              type="checkbox"
              checked={Boolean(settings.voiceReplies)}
              onChange={(e) => onChange({ voiceReplies: e.target.checked })}
              className="h-5 w-5 accent-indigo-600"
            />
          </label>

          <label className="min-h-[48px] flex items-center justify-between gap-3 rounded-xl border border-slate-200 px-3 py-2 cursor-pointer">
            <span className="text-sm font-semibold text-slate-800">
              Auto-listen after a question
            </span>
            <input
              type="checkbox"
              checked={Boolean(settings.autoListen)}
              onChange={(e) => onChange({ autoListen: e.target.checked })}
              className="h-5 w-5 accent-indigo-600"
            />
          </label>
        </div>

        <button
          type="button"
          onClick={onClose}
          className="min-h-[48px] w-full rounded-xl bg-slate-900 text-sm font-semibold text-white hover:bg-slate-800"
        >
          Done
        </button>
      </div>
    </div>
  );
}
