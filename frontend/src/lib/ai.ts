/**
 * AI shift brief — pluggable free-tier LLM providers, with an honest local fallback.
 *
 * Providers (all optional, all free-tier, all browser-direct):
 *   1. Groq     — OpenAI-compatible, generous free tier. Key: localStorage raksha_groq_key
 *   2. Gemini   — Google AI Studio free tier.          Key: localStorage raksha_gemini_key
 *   3. template — deterministic on-device brief from structured inputs. NOT an LLM; labelled as such.
 *
 * KEYS NEVER LEAVE THE BROWSER EXCEPT TO THE PROVIDER'S OWN API.
 * Keys are stored only in localStorage. They are never sent to the RAKSHA-NET backend,
 * never committed, and never logged. Clearing browser data removes them.
 */

export type BriefProvider = 'groq' | 'gemini' | 'template-local';

export interface BriefInput {
  windowDays: number;
  incidents: number;
  incidentsVerified: number;
  nearMisses: number;
  highRisk: number;
  critical: number;
  falseAlarms: number;
  ambulancesAvailable: number;
  alertsUnacknowledged: number;
}

export interface BriefResult {
  provider: BriefProvider;
  model: string;
  text: string;
}

const GROQ_MODEL = 'llama-3.1-8b-instant';
const GEMINI_MODEL = 'gemini-1.5-flash';

export const getGroqKey = () => localStorage.getItem('raksha_groq_key')?.trim() || '';
export const getGeminiKey = () => localStorage.getItem('raksha_gemini_key')?.trim() || '';
export const setAiKey = (provider: 'groq' | 'gemini', key: string) =>
  key ? localStorage.setItem(`raksha_${provider}_key`, key.trim()) : localStorage.removeItem(`raksha_${provider}_key`);

function prompt(b: BriefInput): string {
  return [
    'You are a road-safety shift analyst for a rural Indian highway corridor (simulated demo).',
    'Write ONE terse shift brief (max 120 words): 3 bullets + 1 line of priority for the duty dispatcher.',
    'Facts (all simulated):',
    `- window: last ${b.windowDays} days`,
    `- incidents: ${b.incidents} (${b.incidentsVerified} verified), false alarms: ${b.falseAlarms}`,
    `- near-miss conflicts: ${b.nearMisses}; currently high-risk segments: ${b.highRisk}, critical: ${b.critical}`,
    `- ambulances available: ${b.ambulancesAvailable}; unacknowledged alerts: ${b.alertsUnacknowledged}`,
    'Rules: never invent numbers; do not claim lives saved; recommend human verification before any dispatch; no enforcement advice.',
  ].join('\n');
}

function templateBrief(b: BriefInput): string {
  const p1 = b.critical > 0
    ? `• CRITICAL state: ${b.critical} corridor segment(s) at critical risk — authority review recommended immediately.`
    : b.highRisk > 0
      ? `• ${b.highRisk} segment(s) at elevated risk — check factor breakdowns in Road Risk Map and advise, do not enforce.`
      : '• Corridor risk within normal envelope; continue routine monitoring.';
  const p2 = `• ${b.incidents} incident(s) in window (${b.incidentsVerified} verified, ${b.falseAlarms} false alarms); ${b.nearMisses} near-miss conflict(s) logged. Verify every VERIFIED incident in Incidents console before dispatching.`;
  const p3 = `• Fleet: ${b.ambulancesAvailable} ambulance(s) available; ${b.alertsUnacknowledged} alert(s) unacknowledged — acknowledge or assign before shift handover.`;
  return [p1, p2, p3, `PRIORITY: human verification of any open VERIFIED/DISPATCH_PENDING incident before shift change. (Generated on-device from structured inputs — connect a free Groq or Gemini key in Settings for LLM analysis.)`].join('\n');
}

async function callGroq(key: string, b: BriefInput): Promise<BriefResult> {
  const res = await fetch('https://api.groq.com/openai/v1/chat/completions', {
    method: 'POST',
    headers: { Authorization: `Bearer ${key}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({
      model: GROQ_MODEL,
      messages: [{ role: 'user', content: prompt(b) }],
      temperature: 0.3, max_tokens: 220,
    }),
    signal: AbortSignal.timeout(12000),
  });
  if (!res.ok) throw new Error(`Groq HTTP ${res.status}`);
  const body = await res.json();
  const text = body?.choices?.[0]?.message?.content?.trim();
  if (!text) throw new Error('Groq: empty completion');
  return { provider: 'groq', model: GROQ_MODEL, text };
}

async function callGemini(key: string, b: BriefInput): Promise<BriefResult> {
  const res = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${GEMINI_MODEL}:generateContent?key=${encodeURIComponent(key)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ contents: [{ parts: [{ text: prompt(b) }] }], generationConfig: { temperature: 0.3, maxOutputTokens: 220 } }),
    signal: AbortSignal.timeout(12000),
  });
  if (!res.ok) throw new Error(`Gemini HTTP ${res.status}`);
  const body = await res.json();
  const text = body?.candidates?.[0]?.content?.parts?.[0]?.text?.trim();
  if (!text) throw new Error('Gemini: empty completion');
  return { provider: 'gemini', model: GEMINI_MODEL, text };
}

/** Try free LLM providers in order; fall back to the clearly-labelled local template. Never throws. */
export async function generateShiftBrief(b: BriefInput): Promise<BriefResult> {
  const groq = getGroqKey();
  const gemini = getGeminiKey();
  const errors: string[] = [];
  if (groq) {
    try { return await callGroq(groq, b); } catch (e) { errors.push(`groq:${(e as Error).message}`); }
  }
  if (gemini) {
    try { return await callGemini(gemini, b); } catch (e) { errors.push(`gemini:${(e as Error).message}`); }
  }
  const text = templateBrief(b);
  return { provider: 'template-local', model: 'on-device-template', text: errors.length ? `${text}\n\n(LLM providers failed: ${errors.join('; ')})` : text };
}
