import { FieldCard } from '../../components/FieldCard';
import { LoadError, Loading } from '../../components/PageState';
import { loadStats, type AdminStats, type DayCount } from '../../store/admin';
import { useLoad } from '../../store/useLoad';
import { AdminShell } from './ui';
import { formatBytes, tableClass, tdClass, thClass } from './helpers';

function Stat({ label, value, note }: { label: string; value: string | number; note?: string }) {
  return (
    <FieldCard>
      <p className="label">{label}</p>
      <p className="mt-1 font-display text-4xl font-bold">{value}</p>
      {note && <p className="mt-1 text-sm">{note}</p>}
    </FieldCard>
  );
}

/** Sign-ups per day as plain SVG bars: no chart library. */
function SignupChart({ days }: { days: DayCount[] }) {
  const max = Math.max(1, ...days.map((d) => d.count));
  const width = 600;
  const height = 120;
  const bar = width / days.length;
  return (
    <svg viewBox={`0 0 ${width} ${height + 18}`} role="img" aria-label="New accounts per day over the last 30 days" className="w-full">
      {days.map((d, i) => {
        const h = Math.round((d.count / max) * height);
        return (
          <g key={d.day}>
            <title>{`${d.day}: ${d.count}`}</title>
            <rect x={i * bar + 2} y={height - h} width={bar - 4} height={Math.max(h, d.count ? 2 : 0)} fill="currentColor" rx="2" />
          </g>
        );
      })}
      <line x1="0" x2={width} y1={height} y2={height} stroke="currentColor" strokeWidth="2" />
      <text x="0" y={height + 14} fontSize="10" fill="currentColor">{days[0]?.day}</text>
      <text x={width} y={height + 14} fontSize="10" fill="currentColor" textAnchor="end">{days[days.length - 1]?.day}</text>
    </svg>
  );
}

export default function Dashboard() {
  const load = useLoad(loadStats, []);
  if (load.status === 'loading') return <Loading label="Loading the numbers…" />;
  if (load.status === 'error' || !load.result) return <LoadError message={load.error} />;
  const s: AdminStats = load.result;
  const server = s.server;
  const lastWeek = server.per_day.slice(-7).reverse();

  return (
    <AdminShell title="Dashboard" intro="How the site is doing right now. Numbers are read live from the database.">
      <h2 className="text-2xl">People</h2>
      <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Accounts" value={s.users.total} note={`${s.users.confirmed} confirmed their e-mail`} />
        <Stat label="New, last 7 days" value={s.users.new_7_days} note={`${s.users.new_30_days} in 30 days`} />
        <Stat label="Suspended" value={s.users.suspended} />
        <Stat label="Open reports" value={s.reports.open} note={`${s.reports.resolved} resolved`} />
      </div>

      <h2 className="mt-8 text-2xl">Content</h2>
      <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Public maps" value={s.maps.public} note={`${s.maps.private} private, ${s.maps.hidden} hidden`} />
        <Stat label="Places" value={s.content.places} note={`${s.content.hidden_places} hidden`} />
        <Stat label="Photos" value={s.content.photos} note={`${formatBytes(s.content.photo_bytes)} stored`} />
        <Stat label="Notes" value={s.content.notes} />
      </div>

      <h2 className="mt-8 text-2xl">New accounts per day</h2>
      <FieldCard className="mt-2"><SignupChart days={s.signups_per_day} /></FieldCard>

      <h2 className="mt-8 text-2xl">Server response</h2>
      <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Requests today" value={server.today.requests} note={`${server.today.average_ms} ms on average`} />
        <Stat label="Errors today" value={server.today.errors_5xx} note={`${server.today.errors_4xx} refused requests (4xx)`} />
        <Stat label="Requests, 30 days" value={server.last_30_days.requests} note={`${server.last_30_days.average_ms} ms on average`} />
        <Stat label="Server error rate" value={`${server.last_30_days.error_rate_percent}%`} note={`${server.last_30_days.server_errors} errors in 30 days`} />
      </div>
      <FieldCard className="mt-3 overflow-x-auto">
        <table className={tableClass}>
          <thead>
            <tr><th className={thClass}>Day</th><th className={thClass}>Requests</th><th className={thClass}>4xx</th><th className={thClass}>5xx</th><th className={thClass}>Average ms</th></tr>
          </thead>
          <tbody>
            {lastWeek.map((d) => (
              <tr key={d.day}>
                <td className={tdClass}>{d.day}</td><td className={tdClass}>{d.requests}</td>
                <td className={tdClass}>{d.errors_4xx}</td><td className={tdClass}>{d.errors_5xx}</td><td className={tdClass}>{d.average_ms}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-2 text-sm">Counts are kept per day (UTC). The health check is not counted. The free server sleeps when idle, so a quiet night shows few requests.</p>
      </FieldCard>
    </AdminShell>
  );
}
