import { describe, expect, it } from 'vitest';
import type { UpdateCheckResult } from '../../types/musicotheque';
import { formatReleaseDate, installCommand, summarizeUpdateCheck } from '../../utils/system';

const base: UpdateCheckResult = {
  checked_at: '2027-01-01T10:00:00+00:00',
  current_version: '1.0.1',
  status: 'up_to_date',
  message: 'Vous utilisez la dernière version publiée.',
  latest_version: '1.0.1',
  latest_published_at: '2026-12-31T22:27:44Z',
  release_url: 'https://github.com/pnoualhier/Musicotekor/releases/tag/v1.0.1',
  deb_asset: 'musicotekor_1.0.1_all.deb',
  last_success_at: '2027-01-01T10:00:00+00:00',
};

describe('écran Système', () => {
  it('affiche la date de sortie sans décalage de fuseau', () => {
    expect(formatReleaseDate('2026-12-31')).toBe('31 décembre 2026');
    expect(formatReleaseDate('2027-01-01T00:30:00Z')).toBe('1 janvier 2027');
    expect(formatReleaseDate(null)).toBe('—');
  });

  it('résume chaque résultat de vérification', () => {
    expect(summarizeUpdateCheck(null).title).toBe('Aucune vérification effectuée');
    expect(summarizeUpdateCheck(base)).toMatchObject({ tone: 'success', title: 'Musicotekor est à jour' });

    const newer = summarizeUpdateCheck({ ...base, status: 'update_available', latest_version: '1.0.2' });
    expect(newer.tone).toBe('info');
    expect(newer.title).toBe('Nouvelle version disponible : 1.0.2');
    expect(newer.detail).toContain('Vous utilisez la 1.0.1');

    const failed = summarizeUpdateCheck({
      ...base,
      status: 'error',
      message: 'Impossible de joindre GitHub : vérifiez la connexion Internet.',
    });
    expect(failed.tone).toBe('warning');
    expect(failed.detail).toContain('Dernière version connue : 1.0.1');
  });

  it('propose la commande apt du paquet publié', () => {
    expect(installCommand('musicotekor_1.0.2_all.deb')).toBe('sudo apt install ./musicotekor_1.0.2_all.deb');
    expect(installCommand(null)).toBe('sudo apt install ./musicotekor_<version>_all.deb');
  });
});
