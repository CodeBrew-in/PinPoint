import { useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../../components/Button';
import { FieldCard } from '../../components/FieldCard';
import { Input } from '../../components/Input';
import { LoadError, Loading } from '../../components/PageState';
import {
  bulkPlaces, hideMap, hidePlace, loadAdminMaps, loadAdminPlaces, removeMap, removePlace, unhideMap, unhidePlace,
} from '../../store/admin';
import { useLoad } from '../../store/useLoad';
import { AdminShell, Pager, Tag } from './ui';
import { shortDate, tableClass, tdClass, thClass, useReload } from './helpers';

function useAction() {
  const [error, setError] = useState('');
  const [note, setNote] = useState('');
  const run = async (fn: () => Promise<unknown>, done: string, after: () => void) => {
    try {
      await fn();
      setError('');
      setNote(done);
      after();
    } catch (e) {
      setNote('');
      setError(e instanceof Error ? e.message : 'That did not work.');
    }
  };
  return { error, note, run };
}

function MapsSection() {
  const [typed, setTyped] = useState('');
  const [search, setSearch] = useState('');
  const [visibility, setVisibility] = useState('');
  const [hidden, setHidden] = useState('');
  const [offset, setOffset] = useState(0);
  const { version, reload } = useReload();
  const { error, note, run } = useAction();
  const load = useLoad(() => loadAdminMaps({ search, visibility, hidden, offset }), [search, visibility, hidden, offset, version]);

  return (
    <section aria-labelledby="maps-heading">
      <h2 id="maps-heading" className="text-3xl">Maps</h2>
      <form className="mt-2 flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); setOffset(0); setSearch(typed.trim()); }}>
        <div className="w-64"><Input label="Search maps" placeholder="title, description or category" value={typed} onChange={(e) => setTyped(e.target.value)} /></div>
        <label className="block">
          <span className="label mb-1 block">Visibility</span>
          <select className="rounded-lg border-2 border-[#17171A] bg-[#2D2D2F] text-white px-3 py-2 text-[15px]" value={visibility} onChange={(e) => { setOffset(0); setVisibility(e.target.value); }}>
            <option value="">All</option><option value="public">Public</option><option value="private">Private</option>
          </select>
        </label>
        <label className="block">
          <span className="label mb-1 block">Hidden</span>
          <select className="rounded-lg border-2 border-[#17171A] bg-[#2D2D2F] text-white px-3 py-2 text-[15px]" value={hidden} onChange={(e) => { setOffset(0); setHidden(e.target.value); }}>
            <option value="">Any</option><option value="true">Hidden only</option><option value="false">Visible only</option>
          </select>
        </label>
        <Button type="submit" variant="dark">Search</Button>
      </form>
      {error && <p role="alert" className="mt-3 text-sm font-bold text-danger">{error}</p>}
      {note && <p role="status" className="mt-3 text-sm font-bold">{note}</p>}

      {load.status === 'loading' && <Loading label="Loading maps…" />}
      {load.status === 'error' && <LoadError message={load.error} />}
      {load.status === 'ready' && load.result && (
        <FieldCard className="mt-3 overflow-x-auto">
          <p className="label mb-2" role="status">{load.result.total} maps</p>
          <table className={tableClass}>
            <thead><tr><th className={thClass}>Map</th><th className={thClass}>Owner</th><th className={thClass}>Places</th><th className={thClass}>Updated</th><th className={thClass}>Actions</th></tr></thead>
            <tbody>
              {load.result.items.map((m) => (
                <tr key={m.id}>
                  <td className={tdClass}>
                    <Link to={`/map/${m.id}`} className="font-bold underline">{m.title}</Link>
                    <div className="mt-1 flex flex-wrap gap-1">
                      <Tag>{m.visibility}</Tag>{m.hidden && <Tag tone="warn">hidden</Tag>}
                    </div>
                  </td>
                  <td className={tdClass}>{m.owner_username}</td>
                  <td className={tdClass}>{m.places}</td>
                  <td className={tdClass}>{shortDate(m.updated_at)}</td>
                  <td className={tdClass}>
                    <div className="flex flex-wrap gap-2">
                      {m.hidden ? (
                        <Button className="px-2 py-1 text-xs" onClick={() => void run(() => unhideMap(m.id), `"${m.title}" is visible again.`, reload)}>Unhide</Button>
                      ) : (
                        <Button
                          className="px-2 py-1 text-xs"
                          onClick={() => {
                            const reason = window.prompt(`Hide "${m.title}" and all its places from everyone but admins? Reason (optional, kept in the audit log):`);
                            if (reason !== null) void run(() => hideMap(m.id, reason), `"${m.title}" is hidden.`, reload);
                          }}
                        >Hide</Button>
                      )}
                      <Button
                        variant="ghost"
                        className="px-2 py-1 text-xs text-danger"
                        onClick={() => {
                          if (window.confirm(`Delete "${m.title}" with its ${m.places} places and all their photos? This cannot be undone. Hiding keeps everything.`)) {
                            void run(() => removeMap(m.id), `"${m.title}" was deleted.`, reload);
                          }
                        }}
                      >Delete</Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pager total={load.result.total} offset={offset} onChange={setOffset} />
        </FieldCard>
      )}
    </section>
  );
}

function PlacesSection() {
  const [typed, setTyped] = useState('');
  const [search, setSearch] = useState('');
  const [hidden, setHidden] = useState('');
  const [offset, setOffset] = useState(0);
  const [picked, setPicked] = useState<number[]>([]);
  const { version, reload } = useReload();
  const { error, note, run } = useAction();
  const load = useLoad(() => loadAdminPlaces({ search, hidden, offset }), [search, hidden, offset, version]);

  const after = () => { setPicked([]); reload(); };
  const bulk = (action: 'hide' | 'unhide' | 'delete') => {
    if (picked.length === 0) return;
    if (action === 'delete' && !window.confirm(`Delete ${picked.length} places with their photos? This cannot be undone.`)) return;
    void run(() => bulkPlaces(picked, action), `${picked.length} places: ${action} done.`, after);
  };
  const toggle = (id: number) => setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : [...p, id]));

  return (
    <section aria-labelledby="places-heading" className="mt-10">
      <h2 id="places-heading" className="text-3xl">Places</h2>
      <form className="mt-2 flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); setOffset(0); setSearch(typed.trim()); }}>
        <div className="w-64"><Input label="Search places" placeholder="name or description" value={typed} onChange={(e) => setTyped(e.target.value)} /></div>
        <label className="block">
          <span className="label mb-1 block">Hidden</span>
          <select className="rounded-lg border-2 border-[#17171A] bg-[#2D2D2F] text-white px-3 py-2 text-[15px]" value={hidden} onChange={(e) => { setOffset(0); setHidden(e.target.value); }}>
            <option value="">Any</option><option value="true">Hidden only</option><option value="false">Visible only</option>
          </select>
        </label>
        <Button type="submit" variant="dark">Search</Button>
      </form>
      {error && <p role="alert" className="mt-3 text-sm font-bold text-danger">{error}</p>}
      {note && <p role="status" className="mt-3 text-sm font-bold">{note}</p>}

      <div className="mt-3 flex flex-wrap items-center gap-2" aria-label="Actions for the selected places">
        <span className="label" role="status">{picked.length} selected</span>
        <Button className="px-3 py-1 text-sm" disabled={picked.length === 0} onClick={() => bulk('hide')}>Hide selected</Button>
        <Button className="px-3 py-1 text-sm" disabled={picked.length === 0} onClick={() => bulk('unhide')}>Unhide selected</Button>
        <Button variant="ghost" className="px-3 py-1 text-sm text-danger" disabled={picked.length === 0} onClick={() => bulk('delete')}>Delete selected</Button>
      </div>

      {load.status === 'loading' && <Loading label="Loading places…" />}
      {load.status === 'error' && <LoadError message={load.error} />}
      {load.status === 'ready' && load.result && (
        <FieldCard className="mt-3 overflow-x-auto">
          <p className="label mb-2" role="status">{load.result.total} places</p>
          <table className={tableClass}>
            <thead>
              <tr>
                <th className={thClass}><span className="sr-only">Select</span></th>
                <th className={thClass}>Place</th><th className={thClass}>Map</th><th className={thClass}>By</th><th className={thClass}>Photos</th><th className={thClass}>Added</th><th className={thClass}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {load.result.items.map((p) => (
                <tr key={p.id}>
                  <td className={tdClass}>
                    <input type="checkbox" aria-label={`Select ${p.name}`} checked={picked.includes(p.id)} onChange={() => toggle(p.id)} />
                  </td>
                  <td className={tdClass}>
                    {p.map_id ? <Link to={`/map/${p.map_id}/place/${p.id}`} className="font-bold underline">{p.name}</Link> : <span className="font-bold">{p.name}</span>}
                    <div className="mt-1 flex flex-wrap gap-1">
                      <Tag>{p.visibility}</Tag>
                      {p.hidden && <Tag tone="warn">hidden</Tag>}
                      {p.map_hidden && <Tag tone="warn">map hidden</Tag>}
                    </div>
                  </td>
                  <td className={tdClass}>{p.map_title ?? 'none'}</td>
                  <td className={tdClass}>{p.owner_username}</td>
                  <td className={tdClass}>{p.photos}</td>
                  <td className={tdClass}>{shortDate(p.created_at)}</td>
                  <td className={tdClass}>
                    <div className="flex flex-wrap gap-2">
                      {p.hidden ? (
                        <Button className="px-2 py-1 text-xs" onClick={() => void run(() => unhidePlace(p.id), `"${p.name}" is visible again.`, reload)}>Unhide</Button>
                      ) : (
                        <Button
                          className="px-2 py-1 text-xs"
                          onClick={() => {
                            const reason = window.prompt(`Hide "${p.name}" from everyone but admins? Reason (optional):`);
                            if (reason !== null) void run(() => hidePlace(p.id, reason), `"${p.name}" is hidden.`, reload);
                          }}
                        >Hide</Button>
                      )}
                      <Button
                        variant="ghost"
                        className="px-2 py-1 text-xs text-danger"
                        onClick={() => {
                          if (window.confirm(`Delete "${p.name}" and its photos? This cannot be undone.`)) void run(() => removePlace(p.id), `"${p.name}" was deleted.`, reload);
                        }}
                      >Delete</Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pager total={load.result.total} offset={offset} onChange={(o) => { setPicked([]); setOffset(o); }} />
        </FieldCard>
      )}
    </section>
  );
}

export default function MapsAndPlaces() {
  return (
    <AdminShell
      title="Maps and places"
      intro="Every map and place, public and private. Hide keeps everything but takes it off the site for everyone except admins; delete removes it for good."
    >
      <MapsSection />
      <PlacesSection />
    </AdminShell>
  );
}
