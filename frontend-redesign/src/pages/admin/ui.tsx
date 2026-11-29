import { NavLink } from 'react-router-dom';
import { Button } from '../../components/Button';
import { PAGE_SIZE } from '../../store/admin';

const TABS = [
  { to: '/admin', label: 'Dashboard', end: true },
  { to: '/admin/users', label: 'People' },
  { to: '/admin/maps', label: 'Maps and places' },
  { to: '/admin/reports', label: 'Reports' },
  { to: '/admin/audit', label: 'Audit log' },
  { to: '/admin/settings', label: 'Settings' },
];

/** The frame every admin page sits in: a heading and the tabs between the admin pages. */
export function AdminShell({ title, intro, children }: { title: string; intro?: string; children: React.ReactNode }) {
  return (
    <div className="mx-auto max-w-6xl px-4 py-10 md:px-10">
      <p className="label">Admin</p>
      <h1 className="mt-1 text-5xl md:text-6xl">{title}</h1>
      {intro && <p className="mt-2 max-w-2xl">{intro}</p>}
      <nav aria-label="Admin pages" className="mt-5 flex flex-wrap gap-2">
        {TABS.map((t) => (
          <NavLink
            key={t.to}
            to={t.to}
            end={t.end}
            className={({ isActive }) =>
              `rounded-full border-2 border-ink px-4 py-1 text-sm font-bold ${isActive ? 'bg-[#17171A] text-white' : 'bg-transparent text-ink hover:bg-white/40'}`
            }
          >
            {t.label}
          </NavLink>
        ))}
      </nav>
      <div className="mt-6">{children}</div>
    </div>
  );
}

export function Pager({ total, offset, onChange }: { total: number; offset: number; onChange: (offset: number) => void }) {
  if (total <= PAGE_SIZE) return null;
  const last = Math.min(offset + PAGE_SIZE, total);
  return (
    <div className="mt-3 flex items-center gap-3 text-sm">
      <Button className="px-3 py-1 text-sm" disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - PAGE_SIZE))}>Previous</Button>
      <span role="status">{offset + 1} to {last} of {total}</span>
      <Button className="px-3 py-1 text-sm" disabled={last >= total} onClick={() => onChange(offset + PAGE_SIZE)}>Next</Button>
    </div>
  );
}

export function Tag({ children, tone = 'plain' }: { children: React.ReactNode; tone?: 'plain' | 'warn' | 'good' }) {
  const color = tone === 'warn' ? 'bg-orange/30' : tone === 'good' ? 'bg-sage/60' : 'bg-white/60';
  return <span className={`inline-block rounded-full border border-ink px-2 py-0.5 text-xs font-bold ${color}`}>{children}</span>;
}
