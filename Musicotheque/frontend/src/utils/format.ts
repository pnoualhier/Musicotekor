import { tr, locale } from '../i18n';
import type { ActivityUnit } from '../types/discovery';
import type { FileAvailability } from '../types/musicotheque';

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds) || seconds < 0) {
    return '—';
  }
  const total = Math.floor(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h > 0) {
    return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }
  return `${m}:${String(s).padStart(2, '0')}`;
}

export function formatTotalDuration(seconds: number): string {
  if (!seconds || seconds <= 0) return '0 min';
  const totalMins = Math.round(seconds / 60);
  const hours = Math.floor(totalMins / 60);
  const mins = totalMins % 60;
  if (hours > 0) {
    return tr('{hours} h {mins} min', { hours, mins });
  }
  return `${totalMins} min`;
}

export function formatFileSize(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return '0 o';
  const units = ['o', tr('Ko'), tr('Mo'), tr('Go'), tr('To')];
  let val = bytes;
  let idx = 0;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx += 1;
  }
  return `${val >= 10 || idx === 0 ? val.toFixed(0) : val.toFixed(1)} ${units[idx]}`;
}

/** The server stores UTC; its dates often come without saying so, and would be read as local time. */
export function parseServerDate(iso: string): Date {
  return new Date(iso.includes('T') && !/(Z|[+-]\d\d:?\d\d)$/.test(iso) ? `${iso}Z` : iso);
}

/** YYYY-MM-DD of the user's own day. */
export function localDay(d: Date): string {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
}

/** Name of a step of the activity chart, such as « 2026-07-01 » or « 2026-07-01T14 » (local time). */
export function formatBucket(bucket: string, unit: ActivityUnit, long = false): string {
  if (unit === 'year') return bucket;
  const [year, month, day = 1, hour = 0] = bucket.split(/[-T]/).map(Number);
  const d = new Date(year, month - 1, day, hour);
  if (unit === 'hour') return long ? `${d.toLocaleDateString(locale(), { weekday: 'long', day: 'numeric', month: 'long' })}, ${hour} h` : `${hour} h`;
  if (unit === 'month') return d.toLocaleDateString(locale(), { month: long ? 'long' : 'short', year: 'numeric' });
  return d.toLocaleDateString(locale(), long ? { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' } : { day: 'numeric', month: 'short' });
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return tr('Jamais');
  const d = parseServerDate(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString(locale(), {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function availabilityLabel(status: FileAvailability | string): string {
  switch (status) {
    case 'present':
      return tr('Présent');
    case 'missing':
      return tr('Fichier absent');
    case 'inaccessible':
      return tr('Inaccessible');
    case 'disconnected':
      return tr('Disque déconnecté');
    default:
      return status;
  }
}

export function getInitials(label: string | null | undefined): string {
  const cleaned = (label || '').trim();
  if (!cleaned) return '♪';
  const words = cleaned.split(/\s+/).filter(Boolean);
  if (words.length >= 2) {
    return (words[0][0] + words[1][0]).toUpperCase();
  }
  return cleaned.slice(0, 2).toUpperCase();
}

const ARTWORK_PALETTES: Array<[string, string]> = [
  ['#0f766e', '#115e59'],
  ['#1d4ed8', '#1e3a8a'],
  ['#334155', '#0f172a'],
  ['#0369a1', '#0c4a6e'],
  ['#475569', '#1e293b'],
  ['#047857', '#064e3b'],
  ['#b45309', '#78350f'],
  ['#4338ca', '#312e81'],
];

export function artworkGradient(seed: string): [string, string] {
  let hash = 0;
  for (let i = 0; i < seed.length; i += 1) {
    hash = (hash * 31 + seed.charCodeAt(i)) >>> 0;
  }
  return ARTWORK_PALETTES[hash % ARTWORK_PALETTES.length];
}

/** « 42 % » in French, « 42% » in English; the value is already a percentage. */
export const percent = (value: number): string => (value / 100).toLocaleString(locale(), { style: 'percent', maximumFractionDigits: 1 });
export const formatNumber = (value: number): string => value.toLocaleString(locale());
