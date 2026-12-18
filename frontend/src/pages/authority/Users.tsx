import { useState } from 'react';
import { useApi } from '../../lib/hooks';
import { Badge, DataTable, ErrorBanner, Loading, PageHeader, Panel } from '../../components/ui';
import { fmtDateTime } from '../../lib/format';
import { patch, post, ApiError } from '../../lib/api';
import type { RoleName, User } from '../../lib/types';

const ROLES: RoleName[] = ['SYSTEM_ADMIN', 'AUTHORITY', 'DISPATCHER', 'PARAMEDIC', 'DRIVER', 'ANALYST'];
const ROLE_TONE: Record<string, string> = {
  SYSTEM_ADMIN: 'border-fuchsia-500/40 bg-fuchsia-500/10 text-fuchsia-300',
  AUTHORITY: 'border-cyan-400/40 bg-cyan-400/10 text-cyan-300',
  DISPATCHER: 'border-amber-400/40 bg-amber-400/10 text-amber-300',
  PARAMEDIC: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
  DRIVER: 'border-slate-600 bg-slate-800/40 text-slate-300',
  ANALYST: 'border-violet-400/40 bg-violet-400/10 text-violet-300',
};

export default function Users() {
  const { data, error, loading, refresh } = useApi<{ users: User[] }>('/users');
  const [form, setForm] = useState({ email: '', full_name: '', password: '', role: 'ANALYST' as RoleName });
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [rowBusy, setRowBusy] = useState<string | null>(null);

  const submit = async () => {
    setBusy(true); setFormError(null);
    try {
      await post('/users', form);
      setForm({ email: '', full_name: '', password: '', role: 'ANALYST' });
      await refresh();
    } catch (e) {
      setFormError(e instanceof ApiError ? String(e.detail ?? e.message) : (e as Error).message);
    } finally { setBusy(false); }
  };
  const changeRole = async (u: User, role: RoleName) => {
    setRowBusy(u.id);
    try { await patch(`/users/${u.id}/role`, { role }); await refresh(); } finally { setRowBusy(null); }
  };
  const deactivate = async (u: User) => {
    if (!window.confirm(`Deactivate ${u.email}? Their tokens stop working immediately.`)) return;
    setRowBusy(u.id);
    try { await patch(`/users/${u.id}/deactivate`); await refresh(); } finally { setRowBusy(null); }
  };

  return (
    <div>
      <PageHeader title="Users & Role Management"
        description="Least-privilege RBAC. Self-registered accounts are always DRIVER; only here can roles be elevated. All changes are audit-logged." />
      <ErrorBanner error={error} onRetry={refresh} />
      <div className="grid gap-4 xl:grid-cols-3">
        <Panel title="Registered users" className="xl:col-span-2">
          {loading && !data ? <Loading /> : (
            <DataTable<User> rows={data?.users ?? []} rowKey={(u) => u.id}
              columns={[
                { key: 'name', header: 'User', render: (u) => <div><p className="font-semibold">{u.full_name}</p><p className="text-[9px] text-inkdim">{u.email}</p></div> },
                { key: 'role', header: 'Role', render: (u) => (
                    <select disabled={rowBusy === u.id} value={u.role ?? 'DRIVER'} onChange={(e) => changeRole(u, e.target.value as RoleName)}
                      aria-label={`Role for ${u.email}`}
                      className="rounded-md border border-edge bg-panel2 px-1.5 py-1 text-[9px] font-bold uppercase outline-none">
                      {ROLES.map((r) => <option key={r}>{r}</option>)}
                    </select>) },
                { key: 'badge', header: '', render: (u) => <Badge className={ROLE_TONE[u.role ?? 'DRIVER']}>{u.role}</Badge> },
                { key: 'active', header: 'Status', render: (u) => u.is_active ? <span className="text-[10px] font-bold uppercase text-emerald-400">active</span> : <span className="text-[10px] font-bold uppercase text-red-400">disabled</span> },
                { key: 'last', header: 'Last login', render: (u) => fmtDateTime(u.last_login) },
                { key: 'actions', header: '', render: (u) => u.is_active ? <button disabled={rowBusy === u.id} onClick={() => deactivate(u)} className="text-[9px] font-bold uppercase tracking-widest text-red-400/80 hover:text-red-300">deactivate</button> : <span className="text-[9px] text-inkdim">—</span> },
              ]} />
          )}
        </Panel>
        <Panel title="Provision account">
          <div className="space-y-2.5">
            <label className="block text-[9px] font-bold uppercase tracking-widest text-inkdim">Full name
              <input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="mt-1 block w-full rounded-md border border-edge bg-panel2 px-2 py-1.5 text-xs normal-case outline-none focus:border-accent" /></label>
            <label className="block text-[9px] font-bold uppercase tracking-widest text-inkdim">Email
              <input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="mt-1 block w-full rounded-md border border-edge bg-panel2 px-2 py-1.5 text-xs normal-case outline-none focus:border-accent" /></label>
            <label className="block text-[9px] font-bold uppercase tracking-widest text-inkdim">Temporary password (min 10 chars, mixed case + digit)
              <input type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className="mt-1 block w-full rounded-md border border-edge bg-panel2 px-2 py-1.5 text-xs outline-none focus:border-accent" /></label>
            <label className="block text-[9px] font-bold uppercase tracking-widest text-inkdim">Role
              <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as RoleName })} className="mt-1 block w-full rounded-md border border-edge bg-panel2 px-2 py-1.5 text-xs normal-case outline-none">
                {ROLES.map((r) => <option key={r}>{r}</option>)}
              </select></label>
            {formError && <p role="alert" className="rounded-md border border-red-500/40 bg-red-500/10 px-2 py-1.5 text-[10px] text-red-300">{formError}</p>}
            <button disabled={busy || !form.email || !form.full_name || form.password.length < 10} onClick={submit}
              className="w-full rounded-md border border-cyan-400/40 bg-cyan-400/10 py-2 text-[10px] font-bold uppercase tracking-widest text-cyan-300 hover:bg-cyan-400/20 disabled:opacity-50">{busy ? 'Provisioning…' : '+ Create account'}</button>
            <p className="text-[9px] text-inkdim">Demo build: no email is sent. The account is active immediately — share credentials out-of-band.</p>
          </div>
        </Panel>
      </div>
    </div>
  );
}
