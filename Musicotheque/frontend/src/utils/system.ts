import { tr, locale, trServer } from '../i18n';
import type { UpdateCheckResult } from '../types/musicotheque';

/** « 2026-12-31 » → « 31 décembre 2026 » (date civile, sans décalage de fuseau). */
export function formatReleaseDate(isoDate: string | null | undefined): string {
  if (!isoDate) return '—';
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(isoDate);
  if (!match) return isoDate;
  const d = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
  return d.toLocaleDateString(locale(), { day: 'numeric', month: 'long', year: 'numeric' });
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
      title: tr('Aucune vérification effectuée'),
      detail: tr('Cliquez sur « Vérifier les mises à jour » pour interroger la page des versions publiées.'),
    };
  }
  if (check.status === 'update_available') {
    return {
      tone: 'info',
      title: tr('Nouvelle version disponible : {latest_version}', { latest_version: check.latest_version }),
      detail: check.latest_published_at
        ? tr('Publiée le {latest_published_at}. Vous utilisez la {current_version}.', { latest_published_at: formatReleaseDate(check.latest_published_at), current_version: check.current_version })
        : tr('Vous utilisez la {current_version}.', { current_version: check.current_version }),
    };
  }
  if (check.status === 'up_to_date') {
    return { tone: 'success', title: tr('Musicotekor est à jour'), detail: trServer(check.message) };
  }
  return {
    tone: 'warning',
    title: tr('La vérification a échoué'),
    detail: check.latest_version
      ? tr('{message} Dernière version connue : {latest_version}.', { message: trServer(check.message), latest_version: check.latest_version })
      : trServer(check.message),
  };
}

/** Commande d'installation du paquet annoncé par la release. */
export function installCommand(debAsset: string | null | undefined): string {
  return `sudo apt install ./${debAsset || 'musicotekor_<version>_all.deb'}`;
}
