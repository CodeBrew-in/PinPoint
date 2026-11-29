import { useState } from 'react';
import { Button } from '../../components/Button';
import { FieldCard } from '../../components/FieldCard';
import { Input } from '../../components/Input';
import { LoadError, Loading } from '../../components/PageState';
import { exportCsv, loadAudit } from '../../store/admin';
import { useLoad } from '../../store/useLoad';
import { AdminShell, Pager } from './ui';
import { shortDateTime, tableClass, tdClass, thClass } from './helpers';

export default function Audit() {
  const [typed, setTyped] = useState('');
  const [action, setAction] = useState('');
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState('');
  const load = useLoad(() => loadAudit({ action, offset }), [action, offset]);

  return (
    <AdminShell title="Audit log" intro="Every removal and every admin or moderator action, with who did it. It is kept even after the item itself is gone.">
      <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); setOffset(0); setAction(typed.trim()); }}>
        <div className="w-64"><Input label="Only this action" placeholder="for example user_suspended" value={typed} onChange={(e) => setTyped(e.target.value)} /></div>
        <Button type="submit" variant="dark">Filter</Button>
        <Button type="button" onClick={() => void exportCsv('audit').catch((e) => setError(e instanceof Error ? e.message : 'Download failed.'))}>Download CSV</Button>
      </form>
      {error && <p role="alert" className="mt-3 text-sm font-bold text-danger">{error}</p>}

      {load.status === 'loading' && <Loading label="Loading the log…" />}
      {load.status === 'error' && <LoadError message={load.error} />}
      {load.status === 'ready' && load.result && (
        <FieldCard className="mt-4 overflow-x-auto">
          <p className="label mb-2" role="status">{load.result.total} entries, newest first</p>
          <table className={tableClass}>
            <thead><tr><th className={thClass}>When (UTC)</th><th className={thClass}>Who</th><th className={thClass}>Action</th><th className={thClass}>About</th><th className={thClass}>Detail</th></tr></thead>
            <tbody>
              {load.result.items.map((e) => (
                <tr key={e.id}>
                  <td className={tdClass}>{shortDateTime(e.created_at)}</td>
                  <td className={tdClass}>{e.actor ?? 'system or deleted account'}</td>
                  <td className={tdClass}><code>{e.action}</code></td>
                  <td className={tdClass}>{e.target_type}{e.target_id !== null ? ` #${e.target_id}` : ''}</td>
                  <td className={tdClass}>{e.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pager total={load.result.total} offset={offset} onChange={setOffset} />
        </FieldCard>
      )}
    </AdminShell>
  );
}
