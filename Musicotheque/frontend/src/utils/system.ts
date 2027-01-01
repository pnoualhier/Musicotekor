import type { UpdateCheckResult } from '../types/musicotheque';

/** « 2026-12-31 » → « 31 décembre 2026 » (date civile, sans décalage de fuseau). */
export function formatReleaseDate(isoDate: string | null | undefined): string {
  if (!isoDate) return '—';
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(isoDate);
  if (!match) return isoDate;
  const d = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  return d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' });
}

export type UpdateTone = 'success' | 'info' | 'warning' | 'neutral';

export interface UpdateSummary {
  tone: UpdateTone;
  title: string;
  detail: string;
}

/** Texte affiché sous « Dernière vérification ». */
export function summarizeUpdateCheck(check: UpdateCheckResult | null): UpdateSummary {
  if (!check) {
    return {
      tone: 'neutral',
      title: 'Aucune vérification effectuée',
      detail: 'Cliquez sur « Vérifier les mises à jour » pour interroger la page des versions publiées.',
    };
  }
  if (check.status === 'update_available') {
    return {
      tone: 'info',
      title: `Nouvelle version disponible : ${check.latest_version}`,
      detail: check.latest_published_at
        ? `Publiée le ${formatReleaseDate(check.latest_published_at)}. Vous utilisez la ${check.current_version}.`
        : `Vous utilisez la ${check.current_version}.`,
    };
  }
  if (check.status === 'up_to_date') {
    return { tone: 'success', title: 'Musicotekor est à jour', detail: check.message };
  }
  return {
    tone: 'warning',
    title: 'La vérification a échoué',
    detail: check.latest_version
      ? `${check.message} Dernière version connue : ${check.latest_version}.`
      : check.message,
  };
}

/** Commande d'installation du paquet annoncé par la release. */
export function installCommand(debAsset: string | null | undefined): string {
  return `sudo apt install ./${debAsset || 'musicotekor_<version>_all.deb'}`;
}
