/**
 * Talking to the backend (docs/api-contract.md).
 *
 * API mode is on when VITE_API_URL is set at build or start time (and VITE_USE_MOCKS is not "true").
 * Otherwise the app runs fully in the browser with demo data, as before.
 */

const rawUrl = import.meta.env.VITE_API_URL as string | undefined;

export const API_URL = rawUrl ? rawUrl.replace(/\/+$/, '') : '';
export const USE_API = Boolean(API_URL) && import.meta.env.VITE_USE_MOCKS !== 'true';

/** Where uploaded photos live: the API host without the /api/v1 part. */
// VITE_API_URL may be absolute (http://localhost:8000/api/v1) or relative (/api/v1, when the same web server
// serves the app and proxies the API, as in production). A relative one resolves against this page.
const API_ORIGIN = API_URL ? new URL(API_URL, window.location.origin).origin : '';

/** Same key the other frontend uses, so both read the same login if they share an origin. */
const TOKEN_KEY = 'token';

export const getToken = (): string | null => {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
};
export const setToken = (token: string) => {
  try {
    localStorage.setItem(TOKEN_KEY, token);
  } catch {
    /* storage blocked: the login lasts until the page is closed */
  }
};
export const clearToken = () => {
  try {
    localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* nothing to clear */
  }
};

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

/** One readable sentence from FastAPI's error shapes (a string, or a list of field errors). */
function messageFrom(detail: unknown, fallback: string): string {
  if (typeof detail === 'string') return detail;
  if (Array.isArray(detail) && detail.length > 0) {
    const texts = detail
      .map((d: { msg?: string; loc?: unknown[] }) => {
        const field = Array.isArray(d.loc) ? String(d.loc[d.loc.length - 1]) : '';
        return d.msg ? (field && field !== 'body' ? `${field}: ${d.msg}` : d.msg) : '';
      })
      .filter(Boolean);
    if (texts.length) return texts.join('. ');
  }
  return fallback;
}

type Options = { method?: string; json?: unknown; form?: FormData };

export async function request<T>(path: string, options: Options = {}): Promise<T> {
  const headers: Record<string, string> = {};
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (options.json !== undefined) headers['Content-Type'] = 'application/json';

  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, {
      method: options.method ?? (options.json !== undefined || options.form ? 'POST' : 'GET'),
      headers,
      body: options.json !== undefined ? JSON.stringify(options.json) : options.form,
    });
  } catch {
    throw new ApiError('Cannot reach the server. Check that the backend is running.', 0);
  }

  if (!response.ok) {
    let detail: unknown;
    try {
      detail = (await response.json()).detail;
    } catch {
      /* not JSON */
    }
    if (response.status === 429) {
      throw new ApiError('Too many attempts. Please wait a few minutes and try again.', 429);
    }
    throw new ApiError(messageFrom(detail, `The server answered with an error (${response.status}).`), response.status);
  }
  if (response.status === 204) return undefined as T; // deletes answer with no body
  return (await response.json()) as T;
}

/** Photo urls from the API are relative (/media/photos/7.jpg) or absolute (S3 later). */
export const mediaUrl = (path: string) => (/^https?:\/\//.test(path) ? path : `${API_ORIGIN}${path}`);

/** Saves a file from the API (for example a CSV export). The login token travels in a header, so a plain link would not work. */
export async function downloadFile(path: string, fallbackName: string): Promise<void> {
  const token = getToken();
  let response: Response;
  try {
    response = await fetch(`${API_URL}${path}`, { headers: token ? { Authorization: `Bearer ${token}` } : {} });
  } catch {
    throw new ApiError('Cannot reach the server. Check that the backend is running.', 0);
  }
  if (!response.ok) throw new ApiError(`The server answered with an error (${response.status}).`, response.status);
  const match = /filename="([^"]+)"/.exec(response.headers.get('Content-Disposition') ?? '');
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a');
  link.href = url;
  link.download = match?.[1] ?? fallbackName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}
