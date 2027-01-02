import { tr, locale } from '../i18n';
import type { PlayerStatus } from '../types/musicotheque';

export function formatDb(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—';
  const sign = value > 0 ? '+' : value < 0 ? '−' : '';
  return `${sign}${Math.abs(value).toLocaleString(locale(), { minimumFractionDigits: 1, maximumFractionDigits: 2 })} dB`;
}

const REASONS: Record<string, string> = {
  no_tag: tr('aucune information ReplayGain dans ce fichier, volume inchangé'),
  album_incoherent: tr('les morceaux de cet album n’ont pas tous le même gain d’album, volume inchangé'),
  error: tr('lecture des informations impossible, volume inchangé'),
};

/** What normalisation really does to the current track. */
export function describeNormalization(status: PlayerStatus | null): string | null {
  const gain = status?.normalization;
  if (!status?.current_track || !gain || gain.mode === 'off') return null;
  if (!gain.applied) return tr('Morceau en cours : {v}.', { v: REASONS[gain.reason] ?? tr('volume inchangé') });
  return tr('Morceau en cours : {gain_db} appliqué{v}.', { gain_db: formatDb(gain.gain_db), v: gain.limited ? tr(', réduit pour éviter la saturation') : '' });
}
