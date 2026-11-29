import { useEffect, useState } from 'react';
import { Navigate, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { USE_API } from '../lib/http';
import { resendVerification, signOut } from '../store/api';
import { canModerate, sessionUser } from '../store/helpers';
import { fetchConfig, type SiteConfig } from '../store/remote';
import { useAppState, useAuthReady } from '../store/store';
import { Wordmark } from './Art';
import { Loading } from './PageState';

const linkClass = ({ isActive }: { isActive: boolean }) =>
  `text-sm font-medium hover:underline ${isActive ? 'underline decoration-orange decoration-2 underline-offset-8' : ''}`;

export function useSession() {
  return sessionUser(useAppState());
}

/** Pages that need an account. Sends visitors to sign in, then back. */
export function RequireAuth() {
  const user = useSession();
  const ready = useAuthReady();
  const location = useLocation();
  if (!ready) return <Loading />;
  if (!user) return <Navigate to="/signin" state={{ from: location.pathname }} replace />;
  return <Outlet />;
}

/** Admin pages. Anyone else sees a plain "no access" page (the server refuses them too). */
export function RequireAdmin() {
  const user = useSession();
  if (user?.role !== 'admin') {
    return (
      <div className="mx-auto max-w-xl px-4 py-20 text-center">
        <h1 className="text-5xl">No access</h1>
        <p className="mt-3">Only admins can see this page.</p>
      </div>
    );
  }
  return <Outlet />;
}

/** A message an admin put at the top of every page (Admin > Settings). */
function AnnouncementBanner() {
  const [config, setConfig] = useState<SiteConfig>();
  useEffect(() => {
    if (USE_API) void fetchConfig().then(setConfig);
  }, []);
  if (!config?.bannerText) return null;
  return (
    <div
      role="status"
      className={`border-b-2 border-ink px-5 py-2 text-center text-sm font-bold md:px-10 ${config.bannerLevel === 'warning' ? 'bg-orange/30' : 'bg-sage/50'}`}
    >
      {config.bannerText}
    </div>
  );
}

/** Asks a signed-in person to open the link we e-mailed them. Only with the real backend, and only until they have. */
function ConfirmEmailBanner() {
  const user = useSession();
  const [note, setNote] = useState('');
  if (!USE_API || !user || user.emailVerified !== false) return null;

  return (
    <div role="status" className="border-b-2 border-ink bg-orange/20 px-5 py-2 text-sm md:px-10">
      <span className="font-bold">Please confirm your e-mail address.</span> We sent a link to {user.email}. Until you open it you can
      look around but not add maps or places.{' '}
      <button
        type="button"
        className="font-bold underline"
        onClick={async () => {
          try {
            await resendVerification();
            setNote('Sent. Check your inbox and spam folder.');
          } catch (e) {
            setNote(e instanceof Error ? e.message : 'Could not send the link.');
          }
        }}
      >
        Send the link again
      </button>
      {note && <span className="ml-2 font-bold">{note}</span>}
    </div>
  );
}

export function Layout() {
  const user = useSession();
  const navigate = useNavigate();
  const [open, setOpen] = useState(false);
  const { pathname } = useLocation();
  const onHome = pathname === '/'; // the home page's header sits on the sage hero

  // Close the mobile menu after navigating.
  useEffect(() => setOpen(false), [pathname]);

  const main = [
    { to: '/explore', label: 'Explore' },
    ...(user ? [{ to: '/my-maps', label: 'My Maps' }] : []),
  ];
  const right = user
    ? [
        ...(user.role === 'admin' ? [{ to: '/admin', label: 'Admin' }] : []),
        ...(canModerate(user) ? [{ to: '/review', label: 'Review' }] : []),
        { to: '/profile', label: user.username },
      ]
    : [{ to: '/signin', label: 'Sign in' }];

  const logout = () => {
    signOut();
    navigate('/');
  };

  return (
    <div className="flex min-h-screen flex-col">
      <header className={`relative z-[1100] ${onHome ? 'bg-sage' : 'border-b-2 border-ink bg-sage'}`}>
        <nav className="mx-auto flex h-16 max-w-7xl items-center gap-7 px-5 md:px-10" aria-label="Main">
          <NavLink to="/" aria-label="PinPoint home">
            <Wordmark />
          </NavLink>

          <div className="hidden items-center gap-7 md:flex">
            {main.map((l) => (
              <NavLink key={l.to} to={l.to} className={linkClass}>{l.label}</NavLink>
            ))}
          </div>
          <div className="ml-auto hidden items-center gap-7 md:flex">
            {right.map((l) => (
              <NavLink key={l.to} to={l.to} className={linkClass}>{l.label}</NavLink>
            ))}
            {user ? (
              <button type="button" className="rounded-md bg-ink px-5 py-2.5 text-sm font-medium text-white" onClick={logout}>
                Sign out
              </button>
            ) : (
              <NavLink to="/signup" className="rounded-md bg-ink px-5 py-2.5 text-sm font-medium text-white">Create account</NavLink>
            )}
          </div>

          <button
            type="button"
            className="ml-auto rounded-md bg-ink px-4 py-2 text-sm font-medium text-white md:hidden"
            aria-expanded={open}
            aria-controls="mobile-menu"
            onClick={() => setOpen((o) => !o)}
          >
            {open ? 'Close' : 'Menu'}
          </button>
        </nav>

        {open && (
          <div id="mobile-menu" className="absolute inset-x-0 top-full border-b-2 border-ink bg-ink md:hidden">
            <ul className="flex flex-col px-5 py-2">
              {[...main, ...right].map((l) => (
                <li key={l.to} className="border-b border-white/15 last:border-0">
                  <NavLink to={l.to} className={({ isActive }) => `block py-3 font-display text-xl font-bold ${isActive ? 'text-orange' : 'text-white'}`}>
                    {l.label}
                  </NavLink>
                </li>
              ))}
              <li>
                {user ? (
                  <button type="button" className="block py-3 font-display text-xl font-bold text-white" onClick={logout}>
                    Sign out
                  </button>
                ) : (
                  <NavLink to="/signup" className="block py-3 font-display text-xl font-bold text-white">Create account</NavLink>
                )}
              </li>
            </ul>
          </div>
        )}
      </header>
      <AnnouncementBanner />
      <ConfirmEmailBanner />
      <main className="flex-1">
        <Outlet />
      </main>
      <footer className="border-t-2 border-ink bg-sage">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-5 py-4 text-sm md:px-10">
          <span className="font-medium">PinPoint</span>
          <NavLink to="/privacy" className="hover:underline">Privacy</NavLink>
          <NavLink to="/terms" className="hover:underline">Terms</NavLink>
          <NavLink to="/contact" className="hover:underline">Contact</NavLink>
        </div>
      </footer>
    </div>
  );
}
