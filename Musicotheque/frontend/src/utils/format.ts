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
    return `${hours} h ${mins} min`;
  }
  return `${totalMins} min`;
}

export function formatFileSize(bytes: number | null | undefined): string {
  if (!bytes || bytes <= 0) return '0 o';
  const units = ['o', 'Ko', 'Mo', 'Go', 'To'];
  let val = bytes;
  let idx = 0;
  while (val >= 1024 && idx < units.length - 1) {
    val /= 1024;
    idx += 1;
  }
  return `${val >= 10 || idx === 0 ? val.toFixed(0) : val.toFixed(1)} ${units[idx]}`;
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return 'Jamais';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return d.toLocaleString('fr-FR', {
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
      return 'Présent';
    case 'missing':
      return 'Fichier absent';
    case 'inaccessible':
      return 'Inaccessible';
    case 'disconnected':
      return 'Disque déconnecté';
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
