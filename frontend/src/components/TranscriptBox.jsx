import React from "react";

export default function TranscriptBox({ interim, lastTranscript, lastSpeak }) {
  const showTranscript = Boolean(interim || lastTranscript);

  return (
    <div className="space-y-2">
      {showTranscript && (
        <div className="rounded-xl border border-slate-200 bg-white px-3 py-2.5">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            Aapne kaha
          </div>
          <p
            className={`mt-0.5 text-base break-words ${
              interim ? "text-slate-400 italic" : "text-slate-900 font-medium"
            }`}
          >
            {interim || lastTranscript}
          </p>
        </div>
      )}

      <div
        aria-live="polite"
        className={
          lastSpeak
            ? "rounded-xl border border-indigo-200 bg-indigo-50 px-3 py-2.5"
            : "sr-only"
        }
      >
        {lastSpeak && (
          <>
            <div className="text-xs font-semibold uppercase tracking-wide text-indigo-700">
              Awaaz Khata
            </div>
            <p className="mt-0.5 text-base font-medium text-indigo-950 break-words">
              {lastSpeak}
            </p>
          </>
        )}
      </div>
    </div>
  );
}
