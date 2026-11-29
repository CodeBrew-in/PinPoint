import { useState } from 'react';
import { Button } from '../../components/Button';
import { FieldCard } from '../../components/FieldCard';
import { Input } from '../../components/Input';
import { useSession } from '../../components/Layout';
import { LoadError, Loading } from '../../components/PageState';
import {
  confirmUserEmail, deleteUser, loadUsers, setUserRole, suspendUser, unsuspendUser, type AdminUser,
} from '../../store/admin';
import { useLoad } from '../../store/useLoad';
import { AdminShell, Pager, Tag } from './ui';
import { shortDate, tableClass, tdClass, thClass, useReload } from './helpers';

export default function Users() {
  const me = useSession();
  const [search, setSearch] = useState('');
  const [typed, setTyped] = useState('');
  const [role, setRole] = useState('');
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState('');
  const [note, setNote] = useState('');
  const { version, reload } = useReload();
  const load = useLoad(() => loadUsers({ search, role, offset }), [search, role, offset, version]);

  const act = async (fn: () => Promise<unknown>, done: string) => {
    try {
      await fn();
      setError('');
      setNote(done);
      reload();
    } catch (e) {
      setNote('');
      setError(e instanceof Error ? e.message : 'That did not work.');
    }
  };

  const suspend = (u: AdminUser) => {
    const reason = window.prompt(`Why is ${u.username} being suspended? (3 to 200 characters, kept in the audit log)`);
    if (reason === null) return;
    void act(() => suspendUser(u.id, reason), `${u.username} is suspended.`);
  };
  const remove = (u: AdminUser) => {
    if (!window.confirm(`Delete ${u.username} (${u.email}) and everything they made: ${u.maps} maps and ${u.places} places? This cannot be undone.`)) return;
    void act(() => deleteUser(u.id), `${u.username} was deleted.`);
  };

  return (
    <AdminShell title="People" intro="Search accounts, confirm an e-mail by hand, suspend or delete an account, and give someone moderator or admin rights.">
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          setOffset(0);
          setSearch(typed.trim());
        }}
      >
        <div className="w-64"><Input label="Search" placeholder="name, username or e-mail" value={typed} onChange={(e) => setTyped(e.target.value)} /></div>
        <label className="block">
          <span className="label mb-1 block">Show</span>
          <select
            className="rounded-lg border-2 border-[#17171A] bg-[#2D2D2F] text-white px-3 py-2 text-[15px]"
            value={role}
            onChange={(e) => { setOffset(0); setRole(e.target.value); }}
          >
            <option value="">Everyone</option>
            <option value="admin">Admins</option>
            <option value="moderator">Moderators</option>
            <option value="member">Members</option>
            <option value="suspended">Suspended</option>
          </select>
        </label>
        <Button type="submit" variant="dark">Search</Button>
      </form>
      {error && <p role="alert" className="mt-3 text-sm font-bold text-danger">{error}</p>}
      {note && <p role="status" className="mt-3 text-sm font-bold">{note}</p>}

      {load.status === 'loading' && <Loading label="Loading people…" />}
      {load.status === 'error' && <LoadError message={load.error} />}
      {load.status === 'ready' && load.result && (
        <FieldCard className="mt-4 overflow-x-auto">
          <p className="label mb-2" role="status">{load.result.total} accounts</p>
          <table className={tableClass}>
            <thead>
              <tr>
                <th className={thClass}>Person</th><th className={thClass}>Status</th><th className={thClass}>Made</th><th className={thClass}>Joined</th><th className={thClass}>Actions</th>
              </tr>
            </thead>
            <tbody>
              {load.result.items.map((u) => {
                const isMe = me?.id === `u-${u.id}`;
                const isAdmin = u.role === 'admin';
                return (
                  <tr key={u.id}>
                    <td className={tdClass}>
                      <p className="font-bold">{u.username}{isMe && ' (you)'}</p>
                      <p>{u.email}</p>
                    </td>
                    <td className={tdClass}>
                      <div className="flex flex-wrap gap-1">
                        <Tag tone={isAdmin ? 'good' : 'plain'}>{u.role}</Tag>
                        {!u.email_verified && <Tag tone="warn">not confirmed</Tag>}
                        {u.suspended && <Tag tone="warn">suspended</Tag>}
                      </div>
                      {u.suspended_reason && <p className="mt-1 text-xs">{u.suspended_reason}</p>}
                    </td>
                    <td className={tdClass}>{u.maps} maps, {u.places} places</td>
                    <td className={tdClass}>{shortDate(u.created_at)}</td>
                    <td className={tdClass}>
                      <div className="flex flex-wrap items-center gap-2">
                        {!u.email_verified && (
                          <Button className="px-2 py-1 text-xs" onClick={() => void act(() => confirmUserEmail(u.id), `${u.username}'s e-mail is confirmed.`)}>Confirm e-mail</Button>
                        )}
                        {!isMe && !isAdmin && (u.suspended ? (
                          <Button className="px-2 py-1 text-xs" onClick={() => void act(() => unsuspendUser(u.id), `${u.username} can sign in again.`)}>Unsuspend</Button>
                        ) : (
                          <Button className="px-2 py-1 text-xs" onClick={() => suspend(u)}>Suspend</Button>
                        ))}
                        {!isMe && (
                          <label className="text-xs">
                            <span className="sr-only">Role of {u.username}</span>
                            <select
                              className="rounded-md border-2 border-[#17171A] bg-[#2D2D2F] text-white px-1 py-1 text-xs"
                              value={u.stored_role}
                              disabled={u.listed_in_settings}
                              title={u.listed_in_settings ? 'Listed in the server settings. Change it there.' : undefined}
                              onChange={(e) => void act(() => setUserRole(u.id, e.target.value as 'user' | 'moderator' | 'admin'), `${u.username} is now ${e.target.value === 'user' ? 'a member' : `a ${e.target.value}`}.`)}
                            >
                              <option value="user">member</option>
                              <option value="moderator">moderator</option>
                              <option value="admin">admin</option>
                            </select>
                          </label>
                        )}
                        {!isMe && !isAdmin && (
                          <Button variant="ghost" className="px-2 py-1 text-xs text-danger" onClick={() => remove(u)}>Delete</Button>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <Pager total={load.result.total} offset={offset} onChange={setOffset} />
        </FieldCard>
      )}
    </AdminShell>
  );
}
