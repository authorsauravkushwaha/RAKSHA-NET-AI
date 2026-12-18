import { useState } from 'react';
import { generateShiftBrief, getGeminiKey, getGroqKey, type BriefResult } from '../lib/ai';

/** AI shift brief — Groq / Gemini free tier when keyed; clearly-labelled on-device template otherwise. */
export default function AiBrief({ metrics }: {
  metrics: { windowDays: number; incidents: number; incidentsVerified: number; nearMisses: number; highRisk: number; critical: number; falseAlarms: number; ambulancesAvailable: number; alertsUnacknowledged: number };
}) {
  const [brief, setBrief] = useState<BriefResult | null>(null);
  const [busy, setBusy] = useState(false);
  const keyed = Boolean(getGroqKey() || getGeminiKey());

  const run = async () => {
    setBusy(true);
    try { setBrief(await generateShiftBrief(metrics)); } finally { setBusy(false); }
  };

  const PROVIDER_LABEL = { groq: 'Groq · free tier', gemini: 'Gemini · free tier', 'template-local': 'On-device template (no LLM key)' } as const;

  return (
    <div className="flex h-full flex-col rounded-xl border border-edge bg-panel p-4">
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] uppercase tracking-widest text-inkdim">AI shift brief</p>
        <span className={`text-[8px] uppercase tracking-widest ${keyed ? 'text-emerald-400' : 'text-inkdim/70'}`}>{keyed ? 'LLM · free tier' : 'local template'}</span>
      </div>
      {!brief && <p className="mt-2 text-[11px] leading-snug text-inkdim">One-tap situational summary of the monitored window. Numbers come only from stored (simulated) events — never invented. Add a free Groq or Gemini key in Settings for an LLM-written brief.</p>}
      {busy && <p className="mt-3 animate-pulse-soft text-xs text-inkdim">Composing brief…</p>}
      {brief && !busy && (
        <div className="mt-2 flex-1">
          <pre className="whitespace-pre-wrap font-sans text-[11px] leading-relaxed text-ink">{brief.text}</pre>
          <p className="mt-2 text-[9px] uppercase tracking-widest text-inkdim/70">via {PROVIDER_LABEL[brief.provider]} · model {brief.model}</p>
        </div>
      )}
      <button onClick={run} disabled={busy}
        className="mt-3 w-full rounded-lg border border-emerald-400/40 bg-emerald-400/10 py-2 text-[10px] font-bold uppercase tracking-widest text-emerald-300 transition-colors hover:bg-emerald-400/20 disabled:opacity-50">
        {busy ? 'Composing…' : brief ? 'Regenerate brief' : 'Generate brief'}
      </button>
    </div>
  );
}
