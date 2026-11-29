import { useState } from 'react';
import { Button } from '../../components/Button';
import { FieldCard } from '../../components/FieldCard';
import { LoadError, Loading } from '../../components/PageState';
import { bulkReports, exportCsv, loadAdminReports } from '../../store/admin';
import { useLoad } from '../../store/useLoad';
import { AdminShell, Pager, Tag } from './ui';
import { shortDateTime, tableClass, tdClass, thClass, useReload } from './helpers';

export default function Reports() {
  const [status, setStatus] = useState('open');
  const [offset, setOffset] = useState(0);
  const [picked, setPicked] = useState<number[]>([]);
  const [error, setError] = useState('');
  const [note, setNote] = useState('');
  const { version, reload } = useReload();
  const load = useLoad(() => loadAdminReports({ status, offset }), [status, offset, version]);

  const act = async (ids: number[], action: 'dismiss' | 'remove') => {
    if (ids.length === 0) return;
    if (action === 'remove' && !window.confirm(`Remove the places behind ${ids.length} report${ids.length === 1 ? '' : 's'}, with their photos? This cannot be undone.`)) return;
    try {
      const r = await bulkReports(ids, action);
      setError('');
      setNote(`${r.done} done${r.skipped ? `, ${r.skipped} skipped (already resolved)` : ''}.`);
      setPicked([]);
      reload();
    } catch (e) {
      setNote('');
      setError(e instanceof Error ? e.message : 'That did not work.');
    }
  };
  const toggle = (id: number) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));
  const tone = (s: string) => (s === 'open' ? 'warn' : s === 'removed' ? 'plain' : 'good');

  return (
    <AdminShell title="Reports" intro="Everything people reported. Dismiss a report if the place is fine, or remove the place. Select several to deal with them together.">
      <div className="flex flex-wrap items-end gap-3">
        <label className="block">
          <span className="label mb-1 block">Show</span>
          <select
            className="rounded-lg border-2 border-[#17171A] bg-[#2D2D2F] text-white px-3 py-2 text-[15px]"
            value={status}
            onChange={(e) => { setOffset(0); setPicked([]); setStatus(e.target.value); }}
          >
            <option value="open">Open</option><option value="dismissed">Dismissed</option><option value="removed">Place removed</option><option value="all">All</option>
          </select>
        </label>
        <Button onClick={() => void exportCsv('reports').catch((e) => setError(e instanceof Error ? e.message : 'Download failed.'))}>Download CSV</Button>
      </div>
      {error && <p role="alert" className="mt-3 text-sm font-bold text-danger">{error}</p>}
      {note && <p role="status" className="mt-3 text-sm font-bold">{note}</p>}

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <span className="label" role="status">{picked.length} selected</span>
        <Button className="px-3 py-1 text-sm" disabled={picked.length === 0} onClick={() => void act(picked, 'dismiss')}>Dismiss selected</Button>
        <Button variant="ghost" className="px-3 py-1 text-sm text-danger" disabled={picked.length === 0} onClick={() => void act(picked, 'remove')}>Remove places of selected</Button>
      </div>

      {load.status === 'loading' && <Loading label="Loading reports…" />}
      {load.status === 'error' && <LoadError message={load.error} />}
      {load.status === 'ready' && load.result && (
        <FieldCard className="mt-3 overflow-x-auto">
          <p className="label mb-2" role="status">{load.result.total} reports</p>
          {load.result.items.length === 0 ? (
            <p>Nothing here.</p>
          ) : (
            <table className={tableClass}>
              <thead>
                <tr>
                  <th className={thClass}><span className="sr-only">Select</span></th>
                  <th className={thClass}>Place</th><th className={thClass}>Reason</th><th className={thClass}>Reported by</th><th className={thClass}>When</th><th className={thClass}>Status</th><th className={thClass}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {load.result.items.map((r) => (
                  <tr key={r.id}>
                    <td className={tdClass}>
                      {r.status === 'open' && <input type="checkbox" aria-label={`Select report about ${r.place_name}`} checked={picked.includes(r.id)} onChange={() => toggle(r.id)} />}
                    </td>
                    <td className={tdClass}>
                      <p className="font-bold">{r.place_name}</p>
                      <p>{r.map_title ?? 'no map'}</p>
                    </td>
                    <td className={tdClass}>
                      <p>{r.kind.replace(/_/g, ' ')}</p>
                      {r.note && <p className="mt-1 text-xs">{r.note}</p>}
                    </td>
                    <td className={tdClass}>{r.reporter_username}</td>
                    <td className={tdClass}>{shortDateTime(r.created_at)}</td>
                    <td className={tdClass}><Tag tone={tone(r.status)}>{r.status}</Tag></td>
                    <td className={tdClass}>
                      {r.status === 'open' && (
                        <div className="flex flex-wrap gap-2">
                          <Button className="px-2 py-1 text-xs" onClick={() => void act([r.id], 'dismiss')}>Dismiss</Button>
                          <Button variant="ghost" className="px-2 py-1 text-xs text-danger" onClick={() => void act([r.id], 'remove')}>Remove place</Button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <Pager total={load.result.total} offset={offset} onChange={(o) => { setPicked([]); setOffset(o); }} />
        </FieldCard>
      )}
    </AdminShell>
  );
}
