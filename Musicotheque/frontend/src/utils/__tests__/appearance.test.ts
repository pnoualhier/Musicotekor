import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '../../services/api';
import { applyServerAppearance, effectiveTheme, startAppearance, updateAppearance } from '../appearance';

const root = document.documentElement;
let systemIsDark = true;
let onSystemChange: () => void = () => undefined;

describe('préférences d’affichage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    systemIsDark = true;
    window.matchMedia = (() => ({ get matches() { return systemIsDark; }, addEventListener: (_: string, run: () => void) => { onSystemChange = run; } })) as never;
  });

  it('reprend le thème gardé par les anciennes versions tant que le serveur n’en a pas', () => {
    window.localStorage.setItem('musicotheque-theme', 'light');
    startAppearance();
    expect(root).not.toHaveClass('dark');
    applyServerAppearance({ theme: null });
    expect(root).not.toHaveClass('dark');
    applyServerAppearance({ theme: 'dark', accent: 'blue', text_size: 'large' });
    expect(root).toHaveClass('dark');
    expect(root.dataset.accent).toBe('blue');
    expect(root.style.fontSize).toBe('112.5%');
  });

  it('suit le thème du système, et lui seul', () => {
    startAppearance();
    applyServerAppearance({ theme: 'system' });
    expect(root).toHaveClass('dark');
    systemIsDark = false;
    onSystemChange();
    expect(root).not.toHaveClass('dark');
    applyServerAppearance({ theme: 'dark' });
    onSystemChange();
    expect(effectiveTheme()).toBe('dark');
  });

  it('s’affiche aussitôt et revient en arrière si l’enregistrement échoue', async () => {
    applyServerAppearance({ theme: 'dark' });
    vi.spyOn(api, 'updateSettings').mockRejectedValue(new Error('disque plein'));
    const saving = updateAppearance({ theme: 'light' });
    expect(root).not.toHaveClass('dark');
    await expect(saving).rejects.toThrow('disque plein');
    expect(root).toHaveClass('dark');
  });

  it('supporte un stockage local illisible', () => {
    window.localStorage.setItem('musicotekor-appearance', '{cassé');
    expect(() => startAppearance()).not.toThrow();
  });
});
