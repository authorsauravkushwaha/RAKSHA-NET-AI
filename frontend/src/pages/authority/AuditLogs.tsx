import { useApi } from '../../lib/hooks';
import { DataTable, EmptyState, ErrorBanner, Loading, PageHeader, Panel } from '../../components/ui';
import { timeAgo, fmtDateTime } from '../../lib/format';

interface AuditEntry { id: string; user_id: string | null; action: string; entity: string; entity_id: string; details: Record<string, unknown>; ip_address: string; created_at: string }

export default function AuditLogs() {
  const { data, error, loading, refresh } = useApi<{ logs: AuditEntry[] }>('/audit/logs?limit=150', 10000);
  return (
    <div>
      <PageHeader title="Audit Logs"
        description="Immutable-ish trail of privileged actions (logins, role changes, incident decisions, assignments, simulation control). Demo database — exports should be sealed in production."
        right={<button onClick={refresh} className="rounded-md border border-edge px-2.5 py-1.5 text-[10px] font-bold uppercase tracking-widest text-inkdim hover:text-ink">↻ Refresh</button>} />
      <ErrorBanner error={error} onRetry={refresh} />
      <Panel title="Recent activity">
        {loading && !data ? <Loading /> : (
          <DataTable<AuditEntry> rows={data?.logs ?? []} rowKey={(l) => l.id}
            empty={<EmptyState title="No audit entries yet" />}
            columns={[
              { key: 'when', header: 'When', render: (l) => <span title={fmtDateTime(l.created_at)}>{timeAgo(l.created_at)}</span> },
              { key: 'action', header: 'Action', render: (l) => <span className="font-mono text-[10px] text-accent">{l.action}</span> },
              { key: 'entity', header: 'Entity', render: (l) => <span className="text-[10px]">{l.entity}{l.entity_id ? <span className="text-inkdim"> · {l.entity_id.slice(0, 8)}</span> : ''}</span> },
              { key: 'details', header: 'Details', render: (l) => <code className="block max-w-md truncate font-mono text-[9px] text-inkdim">{JSON.stringify(l.details)}</code> },
              { key: 'ip', header: 'IP', render: (l) => <span className="font-mono text-[9px] text-inkdim">{l.ip_address || '—'}</span> },
            ]} />
        )}
      </Panel>
    </div>
  );
}
