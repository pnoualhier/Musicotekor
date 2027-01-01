import type { PlayerStatus } from '../types/musicotheque';

export function formatDb(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—';
  const sign = value > 0 ? '+' : value < 0 ? '−' : '';
  return `${sign}${Math.abs(value).toLocaleString('fr-FR', { minimumFractionDigits: 1, maximumFractionDigits: 2 })} dB`;
}

const REASONS: Record<string, string> = {
  no_tag: 'aucune information ReplayGain dans ce fichier, volume inchangé',
  album_incoherent: 'les morceaux de cet album n’ont pas tous le même gain d’album, volume inchangé',
  error: 'lecture des informations impossible, volume inchangé',
};

/** What normalisation really does to the current track. */
export function describeNormalization(status: PlayerStatus | null): string | null {
  const gain = status?.normalization;
  if (!status?.current_track || !gain || gain.mode === 'off') return null;
  if (!gain.applied) return `Morceau en cours : ${REASONS[gain.reason] ?? 'volume inchangé'}.`;
  return `Morceau en cours : ${formatDb(gain.gain_db)} appliqué${gain.limited ? ', réduit pour éviter la saturation' : ''}.`;
}
