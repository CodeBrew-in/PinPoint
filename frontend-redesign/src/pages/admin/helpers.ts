import { useState } from 'react';

/** Bump `version` to load a list again after a change. */
export function useReload() {
  const [version, setVersion] = useState(0);
  return { version, reload: () => setVersion((v) => v + 1) };
}

export const shortDate = (iso: string | null | undefined) => (iso ? iso.slice(0, 10) : '');
export const shortDateTime = (iso: string | null | undefined) => (iso ? iso.slice(0, 16).replace('T', ' ') : '');

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export const tableClass = 'w-full min-w-[640px] text-left text-sm';
export const thClass = 'label border-b-2 border-ink px-2 py-2';
export const tdClass = 'border-b border-ink/20 px-2 py-2 align-top';
