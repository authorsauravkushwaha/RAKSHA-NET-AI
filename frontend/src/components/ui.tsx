import type { ReactNode } from 'react';

export function StatCard({ label, value, sub, tone = 'default', icon }: {
  label: string; value: ReactNode; sub?: string; tone?: 'default' | 'ok' | 'warn' | 'danger' | 'info'; icon?: ReactNode;
}) {
  const toneRing = {
    default: 'border-edge', ok: 'border-emerald-500/30', warn: 'border-amber-400/30',
    danger: 'border-red-500/40', info: 'border-cyan-400/30',
  }[tone];
  const toneText = {
    default: 'text-ink', ok: 'text-emerald-400', warn: 'text-amber-300',
    danger: 'text-red-400', info: 'text-cyan-300',
  }[tone];
  return (
    <div className={`rounded-xl border ${toneRing} bg-panel p-4 shadow-sm`}>
      <div className="flex items-center justify-between gap-2">
        <p className="text-[11px] uppercase tracking-widest text-inkdim">{label}</p>
        {icon && <div className="text-inkdim">{icon}</div>}
      </div>
      <p className={`mt-1.5 text-2xl font-semibold tabular-nums ${toneText}`}>{value}</p>
      {sub && <p className="mt-1 text-[11px] text-inkdim">{sub}</p>}
    </div>
  );
}

export function PageHeader({ title, description, right }: { title: string; description?: string; right?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3 border-b border-edge pb-3">
      <div>
        <h1 className="text-xl font-semibold text-ink">{title}</h1>
        {description && <p className="mt-0.5 max-w-2xl text-xs text-inkdim">{description}</p>}
      </div>
      {right && <div className="flex items-center gap-2">{right}</div>}
    </div>
  );
}

export function Badge({ children, className = '', title }: { children: ReactNode; className?: string; title?: string }) {
  return (
    <span title={title} className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${className}`}>
      {children}
    </span>
  );
}

export function Panel({ title, children, className = '', action }: { title?: string; children: ReactNode; className?: string; action?: ReactNode }) {
  return (
    <section className={`rounded-xl border border-edge bg-panel ${className}`}>
      {(title || action) && (
        <header className="flex items-center justify-between gap-2 border-b border-edge px-4 py-2.5">
          {title && <h2 className="text-xs font-semibold uppercase tracking-widest text-inkdim">{title}</h2>}
          {action}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function EmptyState({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed border-edge2 py-10 text-center">
      <p className="text-sm font-medium text-inkdim">{title}</p>
      {hint && <p className="max-w-md text-xs text-inkdim/70">{hint}</p>}
    </div>
  );
}

export function Loading({ label = 'Loading…' }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 py-10 text-sm text-inkdim">
      <span className="h-4 w-4 animate-spin rounded-full border-2 border-edge2 border-t-accent" />
      {label}
    </div>
  );
}

export function ErrorBanner({ error, onRetry }: { error: Error | null; onRetry?: () => void }) {
  if (!error) return null;
  return (
    <div role="alert" className="mb-3 flex items-center justify-between gap-3 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-300">
      <span>Failed to load: {error.message}</span>
      {onRetry && <button className="rounded border border-red-500/40 px-2 py-1 hover:bg-red-500/20" onClick={onRetry}>Retry</button>}
    </div>
  );
}

export function DataTable<T>({ columns, rows, rowKey, empty }: {
  columns: { key: string; header: string; render?: (row: T) => ReactNode; className?: string }[];
  rows: T[];
  rowKey: (row: T) => string;
  empty?: ReactNode;
}) {
  if (rows.length === 0) return <>{empty ?? <EmptyState title="No records found" />}</>;
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-left text-xs">
        <thead className="text-[10px] uppercase tracking-widest text-inkdim">
          <tr className="border-b border-edge">
            {columns.map((c) => <th key={c.key} className={`px-3 py-2 font-semibold ${c.className ?? ''}`}>{c.header}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={rowKey(row)} className="border-b border-edge/60 align-top transition-colors hover:bg-panel2/60">
              {columns.map((c) => (
                <td key={c.key} className={`px-3 py-2 text-ink ${c.className ?? ''}`}>
                  {c.render ? c.render(row) : String((row as Record<string, unknown>)[c.key] ?? '—')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function SimulatedTag({ note }: { note?: string }) {
  return (
    <Badge className="border-fuchsia-500/40 bg-fuchsia-500/10 text-fuchsia-300" title={note ?? 'All data on this page is demonstration data, not real sensors.'}>
      SIMULATED{note ? ` · ${note}` : ''}
    </Badge>
  );
}
