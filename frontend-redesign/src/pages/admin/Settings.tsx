import { useEffect, useState } from 'react';
import { Button } from '../../components/Button';
import { FieldCard } from '../../components/FieldCard';
import { LoadError, Loading } from '../../components/PageState';
import { exportCsv, loadSettings, saveSettings, type AdminSettings } from '../../store/admin';
import { useLoad } from '../../store/useLoad';
import { AdminShell } from './ui';

export default function Settings() {
  const load = useLoad(loadSettings, []);
  const [text, setText] = useState('');
  const [level, setLevel] = useState<'info' | 'warning'>('info');
  const [signups, setSignups] = useState<AdminSettings['signups']>('default');
  const [current, setCurrent] = useState<AdminSettings>();
  const [error, setError] = useState('');
  const [note, setNote] = useState('');

  useEffect(() => {
    if (load.result) {
      setCurrent(load.result);
      setText(load.result.banner_text);
      setLevel(load.result.banner_level);
      setSignups(load.result.signups);
    }
  }, [load.result]);

  const save = async (body: Parameters<typeof saveSettings>[0], done: string) => {
    try {
      const next = await saveSettings(body);
      setCurrent(next);
      setError('');
      setNote(done);
    } catch (e) {
      setNote('');
      setError(e instanceof Error ? e.message : 'That did not save.');
    }
  };

  const download = (kind: 'users' | 'places' | 'reports' | 'audit') =>
    void exportCsv(kind).then(() => setError('')).catch((e) => setError(e instanceof Error ? e.message : 'Download failed.'));

  if (load.status === 'loading') return <Loading label="Loading settings…" />;
  if (load.status === 'error') return <LoadError message={load.error} />;

  return (
    <AdminShell title="Settings" intro="Switches that take effect at once, without a new deploy.">
      {error && <p role="alert" className="mb-3 text-sm font-bold text-danger">{error}</p>}
      {note && <p role="status" className="mb-3 text-sm font-bold">{note}</p>}

      <FieldCard>
        <h2 className="text-2xl">Banner</h2>
        <p className="mt-1 text-sm">A message shown at the top of every page, for example about maintenance. Leave it empty and save to remove it.</p>
        <label className="mt-3 block">
          <span className="label mb-1 block">Message (up to 280 characters)</span>
          <textarea
            className="w-full rounded-lg border-2 border-[#17171A] bg-[#2D2D2F] text-white px-3 py-2 text-[15px]"
            rows={2}
            maxLength={280}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </label>
        <label className="mt-3 block">
          <span className="label mb-1 block">Style</span>
          <select className="rounded-lg border-2 border-[#17171A] bg-[#2D2D2F] text-white px-3 py-2 text-[15px]" value={level} onChange={(e) => setLevel(e.target.value as 'info' | 'warning')}>
            <option value="info">Information</option><option value="warning">Warning</option>
          </select>
        </label>
        <div className="mt-3">
          <Button variant="primary" onClick={() => void save({ banner_text: text, banner_level: level }, text.trim() ? 'The banner is live.' : 'The banner is removed.')}>
            Save banner
          </Button>
        </div>
      </FieldCard>

      <FieldCard className="mt-5">
        <h2 className="text-2xl">New accounts</h2>
        <p className="mt-1 text-sm">
          Right now sign-ups are <strong>{current?.signups_open ? 'open' : 'closed'}</strong>.
          {current?.signups === 'default' && ` This follows the server setting, which is ${current.signups_default_open ? 'open' : 'closed'}.`}
        </p>
        <fieldset className="mt-3 flex flex-col gap-2">
          <legend className="sr-only">Who may create an account</legend>
          {([
            ['open', 'Open: anyone with the link can sign up'],
            ['closed', 'Closed: nobody new can sign up (people with accounts can still sign in)'],
            ['default', 'Follow the server setting (SIGNUPS in Render)'],
          ] as const).map(([value, label]) => (
            <label key={value} className="flex items-start gap-2">
              <input type="radio" name="signups" className="mt-1" checked={signups === value} onChange={() => setSignups(value)} />
              <span>{label}</span>
            </label>
          ))}
        </fieldset>
        <div className="mt-3">
          <Button variant="primary" onClick={() => void save({ signups }, 'The sign-up setting is saved.')}>Save</Button>
        </div>
      </FieldCard>

      <FieldCard className="mt-5">
        <h2 className="text-2xl">Download data</h2>
        <p className="mt-1 text-sm">Spreadsheets (CSV). They contain no passwords. Each download is written to the audit log.</p>
        <div className="mt-3 flex flex-wrap gap-2">
          <Button onClick={() => download('users')}>People</Button>
          <Button onClick={() => download('places')}>Places</Button>
          <Button onClick={() => download('reports')}>Reports</Button>
          <Button onClick={() => download('audit')}>Audit log</Button>
        </div>
      </FieldCard>
    </AdminShell>
  );
}
