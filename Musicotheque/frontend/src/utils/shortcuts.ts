import { tr } from '../i18n';
import { useEffect, useRef } from 'react';

export type PlayerShortcut =
  | 'play_pause'
  | 'next'
  | 'previous'
  | 'seek_forward'
  | 'seek_backward'
  | 'volume_up'
  | 'volume_down'
  | 'mute';

export const SEEK_STEP_SECONDS = 10;
export const VOLUME_STEP = 5;

export const SHORTCUT_HELP: Array<{ keys: string; label: string }> = [
  { keys: tr('Espace'), label: tr('Lecture / pause') },
  { keys: '→', label: tr('Morceau suivant') },
  { keys: '←', label: tr('Morceau précédent') },
  { keys: 'Ctrl + →', label: tr('Avancer de {SEEK_STEP_SECONDS} s', { SEEK_STEP_SECONDS }) },
  { keys: 'Ctrl + ←', label: tr('Reculer de {SEEK_STEP_SECONDS} s', { SEEK_STEP_SECONDS }) },
  { keys: '↑', label: tr('Augmenter le volume') },
  { keys: '↓', label: tr('Baisser le volume') },
  { keys: 'M', label: tr('Couper ou rétablir le son') },
  { keys: 'Ctrl + K', label: tr('Rechercher') },
  { keys: tr('↑ ↓ dans une liste'), label: tr('Changer de ligne') },
  { keys: tr('Entrée dans une liste'), label: tr('Lire le morceau') },
  { keys: tr('Maj + ↑ ↓ dans une liste'), label: tr('Étendre la sélection') },
  { keys: tr('Ctrl + Espace'), label: tr('Ajouter ou retirer la ligne') },
  { keys: tr('Ctrl + A dans une liste'), label: tr('Tout sélectionner') },
];

/** Elements where a key already has a meaning: text, choices, sliders, menus, grids. */
const KEY_OWNERS =
  'input, textarea, select, summary, audio, video, [contenteditable=""], [contenteditable="true"], [role="textbox"], ' +
  '[role="combobox"], [role="listbox"], [role="menu"], [role="menuitem"], [role="slider"], [role="dialog"]';
/** Space (and Enter) activate these; the other shortcuts stay usable while they have the focus. */
const SPACE_OWNERS = 'button, a[href], [role="button"], [role="tab"], [role="switch"], [role="checkbox"]';

/** Map a key press to a player command, or null when the key belongs to something else. */
export function resolvePlayerShortcut(event: KeyboardEvent): PlayerShortcut | null {
  if (event.defaultPrevented || event.isComposing || event.altKey || event.metaKey || event.shiftKey) return null;
  const target = event.target instanceof Element ? event.target : null;
  if (target?.closest(KEY_OWNERS)) return null;
  // In a track list, arrows move between rows; the other shortcuts keep working.
  if (target?.closest('[role="grid"]') && !event.ctrlKey && event.key.startsWith('Arrow')) return null;
  if (document.querySelector('[aria-modal="true"], [role="menu"]')) return null;

  if (event.ctrlKey) {
    if (event.key === 'ArrowRight') return 'seek_forward';
    if (event.key === 'ArrowLeft') return 'seek_backward';
    return null;
  }
  // Holding a key repeats volume changes only, never track changes or play/pause.
  if (event.key === 'ArrowUp') return 'volume_up';
  if (event.key === 'ArrowDown') return 'volume_down';
  if (event.repeat) return null;
  if (event.key === ' ' || event.key === 'Spacebar') {
    // A button reached with the keyboard keeps Space; one merely clicked with the mouse does not,
    // otherwise Space would press "Suivant" again instead of pausing.
    const owner = target?.closest(SPACE_OWNERS);
    return owner && owner.matches(':focus-visible') ? null : 'play_pause';
  }
  if (event.key === 'ArrowRight') return 'next';
  if (event.key === 'ArrowLeft') return 'previous';
  if (event.key === 'm' || event.key === 'M') return 'mute';
  return null;
}

export function usePlayerShortcuts(onShortcut: (shortcut: PlayerShortcut) => void): void {
  const handlerRef = useRef(onShortcut);
  handlerRef.current = onShortcut;
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const shortcut = resolvePlayerShortcut(event);
      if (!shortcut) return;
      event.preventDefault();
      if (shortcut === 'play_pause' && document.activeElement instanceof HTMLElement) document.activeElement.blur();
      handlerRef.current(shortcut);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);
}
