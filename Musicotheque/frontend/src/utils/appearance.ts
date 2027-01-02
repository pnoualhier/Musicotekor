/** Display preferences: kept by the server (the desktop window has no lasting storage), applied to <html>. */
import { useSyncExternalStore } from 'react';
import { api } from '../services/api';
import type { Appearance } from '../types/musicotheque';
import { isPhone } from './phone';

const CACHE_KEY = 'musicotekor-appearance';
/** Before version 1.1 the theme was only kept here. */
const LEGACY_THEME_KEY = 'musicotheque-theme';

export const ALL_COLUMNS = ['artist', 'album', 'genre', 'year', 'rating', 'play_count', 'duration_seconds', 'file_format'] as const;

export const DEFAULT_APPEARANCE: Appearance = {
  theme: null,
  accent: 'teal',
  text_size: 'normal',
  density: 'normal',
  thumbnails: 'normal',
  covers_in_lists: false,
  columns: ['artist', 'album', 'genre', 'rating', 'duration_seconds', 'file_format'],
};

const TEXT_SIZES = { normal: '', large: '112.5%', xlarge: '125%' };

let current: Appearance = DEFAULT_APPEARANCE;
let changes = 0;
const listeners = new Set<() => void>();
const systemDark = () => window.matchMedia?.('(prefers-color-scheme: dark)');

/** What is really shown, once « system » is resolved. */
export function effectiveTheme(theme: Appearance['theme'] = current.theme): 'dark' | 'light' {
  if (theme === 'system') return systemDark()?.matches === false ? 'light' : 'dark';
  return theme ?? 'dark';
}

function show(next: Appearance): void {
  current = next;
  const root = document.documentElement;
  root.classList.toggle('dark', effectiveTheme() === 'dark');
  root.dataset.accent = next.accent;
  root.style.fontSize = TEXT_SIZES[next.text_size] ?? '';
  try {
    window.localStorage.setItem(CACHE_KEY, JSON.stringify(next));
  } catch {
    // Private window or full storage: the server keeps the preferences.
  }
  listeners.forEach((listener) => listener());
}

function cached(): Appearance | null {
  try {
    const raw = window.localStorage.getItem(CACHE_KEY);
    return raw ? { ...DEFAULT_APPEARANCE, ...(JSON.parse(raw) as Partial<Appearance>) } : null;
  } catch {
    return null;
  }
}

function legacyTheme(): Appearance['theme'] {
  try {
    const stored = window.localStorage.getItem(LEGACY_THEME_KEY);
    return stored === 'light' || stored === 'dark' ? stored : null;
  } catch {
    return null;
  }
}

/** Preferences of the server. A theme never chosen there gives way to the one kept by the browser. */
export function applyServerAppearance(saved: Partial<Appearance> | undefined): void {
  // A phone keeps its own look; the one of the computer is only its starting point.
  const next = { ...DEFAULT_APPEARANCE, ...saved, ...(isPhone ? cached() : null) };
  show({ ...next, theme: next.theme ?? legacyTheme() });
}

/** To call before the first display; listens to the theme of the system afterwards. */
export function startAppearance(): void {
  show(cached() ?? { ...DEFAULT_APPEARANCE, theme: legacyTheme() });
  systemDark()?.addEventListener?.('change', () => {
    if (current.theme === 'system') show({ ...current });
  });
}

/** Shown at once, then saved. A refusal puts back what the server has, unless another change came meanwhile. */
export async function updateAppearance(patch: Partial<Appearance>): Promise<void> {
  const before = current;
  const change = ++changes;
  show({ ...current, ...patch });
  if (isPhone) return;
  try {
    await api.updateSettings({ appearance: patch });
  } catch (err) {
    if (change === changes) show(before);
    throw err;
  }
}

export function useAppearance(): Appearance {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => current
  );
}
