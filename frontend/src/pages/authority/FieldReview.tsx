import { useState, type FormEvent } from 'react';
import { Link } from 'react-router-dom';
import { ErrorBanner, Panel, PageHeader } from '../../components/ui';
import { patch } from '../../lib/api';
import { useApi } from '../../lib/hooks';

interface Report { id: string; kind: 'road' | 'gateway'; category: string; location: string; details: string; urgent: boolean; status: 'pending' | 'published'; created_at: string; lat: number | null; lng: number | null }

function ReviewCard({ report, refresh }: { report: Report; refresh: () => Promise<void> }) {
  const [note, setNote] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const decision = ((e.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null)?.value ?? 'close';
    setBusy(true); setError(null);
    try { await patch(`/field-reports/${report.id}`, { decision, note }); setNote(''); await refresh(); }
    catch (e) { setError(e instanceof Error ? e : new Error('Review failed')); }
    finally { setBusy(false); }
  }
  return <Panel title={`${report.urgent ? 'Urgent · ' : ''}${report.kind} · ${report.category.replace(/_/g, ' ')} · ${report.status}`}>
    <p className="font-semibold">{report.location}</p>
    <p className="mt-1 whitespace-pre-wrap break-words text-sm text-inkdim">{report.details}</p>
    <p className="my-2 text-xs text-inkdim">{report.lat !== null && `${report.lat}, ${report.lng} · `} ID: {report.id}</p>
    <ErrorBanner error={error} />
    <form className="space-y-2" onSubmit={submit}>
      <label className="block text-sm">{report.kind === 'road' && report.status === 'pending' ? 'Review note (public if published; include corroboration, no personal data)' : 'Private review note'}
        <textarea required minLength={10} maxLength={300} value={note} onChange={e => setNote(e.target.value)} className="mt-1 block w-full rounded-lg border border-edge bg-panel2 p-2" />
      </label>
      <div className="flex flex-wrap gap-2">
        {report.kind === 'road' && report.status === 'pending' && <button disabled={busy} value="publish" className="rounded-lg border border-amber-400/40 px-3 py-2 text-sm text-amber-200">Publish for 4 hours</button>}
        <button disabled={busy} value="close" className="rounded-lg border border-edge px-3 py-2 text-sm">{report.status === 'published' ? 'Remove from map' : 'Close privately'}</button>
      </div>
    </form>
  </Panel>;
}

export default function FieldReview() {
  const { data, error, loading, refresh } = useApi<{ reports: Report[] }>('/field-reports/queue', 15000);
  return <div className="mx-auto max-w-5xl">
    <PageHeader title="Field Report Review" description="Urgent submissions move to the top of the pending queue. Verify the actual road position, current condition, and evidence before publication. Gateway reports are not release approvals."
      right={<Link className="text-sm text-cyan-300" to="/odisha-safety">Public safety map</Link>} />
    <ErrorBanner error={error} onRetry={refresh} />
    {loading && <p>Loading review queue…</p>}
    {!loading && !error && !data?.reports.length && <p>No active field reports.</p>}
    {!error && <div className="space-y-4">{data?.reports.map(report => <ReviewCard key={report.id} report={report} refresh={refresh} />)}</div>}
  </div>;
}
