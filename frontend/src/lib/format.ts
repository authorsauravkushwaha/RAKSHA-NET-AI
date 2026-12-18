export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return '—';
  const then = new Date(iso).getTime();
  const diff = Date.now() - then;
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return 'just now';
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  return `${days}d ago`;
}

export function fmtDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('en-IN', { hour12: false, timeZone: 'UTC' }) + ' UTC';
}

export function riskColor(category?: string): string {
  switch (category) {
    case 'critical': return 'text-red-400 bg-red-500/10 border-red-500/30';
    case 'high': return 'text-orange-400 bg-orange-500/10 border-orange-500/30';
    case 'moderate': return 'text-amber-300 bg-amber-400/10 border-amber-400/30';
    default: return 'text-emerald-400 bg-emerald-500/10 border-emerald-500/30';
  }
}

export function riskDot(category?: string): string {
  switch (category) {
    case 'critical': return '#ef4444';
    case 'high': return '#fb923c';
    case 'moderate': return '#fbbf24';
    default: return '#34d399';
  }
}

export function severityBadge(sev?: string): string {
  switch (sev) {
    case 'severe': return 'text-red-400 bg-red-500/10 border-red-500/40';
    case 'high': return 'text-orange-400 bg-orange-500/10 border-orange-500/40';
    case 'moderate': return 'text-amber-300 bg-amber-400/10 border-amber-400/40';
    default: return 'text-sky-300 bg-sky-400/10 border-sky-400/40';
  }
}

export function incidentStateBadge(state?: string): string {
  switch (state) {
    case 'VERIFIED': return 'text-red-300 bg-red-500/15 border-red-500/40';
    case 'SUSPECTED': return 'text-amber-300 bg-amber-400/10 border-amber-400/40';
    case 'CORROBORATING': return 'text-orange-300 bg-orange-500/10 border-orange-500/40';
    case 'DISPATCH_PENDING': return 'text-fuchsia-300 bg-fuchsia-500/10 border-fuchsia-500/40';
    case 'ACKNOWLEDGED': return 'text-sky-300 bg-sky-500/10 border-sky-500/40';
    case 'RESPONDING': return 'text-cyan-300 bg-cyan-500/10 border-cyan-500/40';
    case 'RESOLVED': return 'text-emerald-300 bg-emerald-500/10 border-emerald-500/40';
    case 'FALSE_ALARM': return 'text-slate-400 bg-slate-500/10 border-slate-500/40';
    default: return 'text-slate-300 bg-slate-600/10 border-slate-600/40';
  }
}

export function alertLevelBadge(level?: string): string {
  switch (level) {
    case 'critical': return 'text-red-300 bg-red-500/15 border-red-500/40';
    case 'danger': return 'text-orange-300 bg-orange-500/15 border-orange-500/40';
    case 'caution': return 'text-amber-300 bg-amber-400/10 border-amber-400/40';
    default: return 'text-sky-300 bg-sky-500/10 border-sky-500/40';
  }
}
