import { afterEach, describe, expect, it, vi } from 'vitest';
import { currentLanguage, languageChoice, locale, resolveLanguage, startLanguage, tr, trn, trServer } from '..';
import { ApiError } from '../../services/api';
import { formatNumber, percent } from '../../utils/format';

afterEach(async () => {
  vi.restoreAllMocks();
  await startLanguage('fr');
});

const systemSpeaks = (...languages: string[]) => vi.spyOn(navigator, 'languages', 'get').mockReturnValue(languages);

describe('language of the interface', () => {
  it('is French unless something else is chosen', async () => {
    expect(tr('Toute la musique')).toBe('Toute la musique');
    await startLanguage(undefined);
    expect([currentLanguage(), languageChoice(), document.documentElement.lang]).toEqual(['fr', 'fr', 'fr']);
  });

  it('changes texts, dates, numbers and the language announced to screen readers', async () => {
    await startLanguage('en');
    expect(tr('Toute la musique')).toBe('All music');
    expect([locale(), document.documentElement.lang]).toEqual(['en-GB', 'en']);
    expect([formatNumber(1234.5), percent(42)]).toEqual(['1,234.5', '42%']);
    await startLanguage('fr');
    expect(formatNumber(1234.5).replace(/\s/g, ' ')).toBe('1 234,5');
  });

  it('follows the system: its first known language, English for the others', async () => {
    systemSpeaks('de-DE', 'fr-CA', 'en-US');
    expect(resolveLanguage('system')).toBe('fr');
    systemSpeaks('en-US', 'fr-FR');
    expect(resolveLanguage('system')).toBe('en');
    systemSpeaks('ja-JP');
    await startLanguage('system');
    expect([currentLanguage(), languageChoice()]).toEqual(['en', 'system']);
  });

  it('follows the plural of each language: zero is singular in French only', async () => {
    const shown = () => [0, 1, 2].map((n) => trn(n, '{n} morceau', '{n} morceaux', { n }));
    expect(shown()).toEqual(['0 morceau', '1 morceau', '2 morceaux']);
    await startLanguage('en');
    expect(shown()).toEqual(['0 tracks', '1 track', '2 tracks']);
  });

  it('shows the French text when a translation is missing, and keeps values as they are', async () => {
    await startLanguage('en');
    expect(tr('Texte jamais traduit {x}', { x: 3 })).toBe('Texte jamais traduit 3');
    expect(tr('Lire {title}', { title: '{title} $& Accueil' })).toBe('Play {title} $& Accueil');
  });
});

describe('texts of the local server', () => {
  it('are shown in English, with their values', async () => {
    await startLanguage('en');
    expect(trServer('Piste introuvable.')).toBe('Track not found.');
    expect(trServer('Un profil nommé « Salon » existe déjà.')).toBe('A profile named “Salon” already exists.');
    expect(trServer('Radio années 1980')).toBe('1980s radio');
    expect(trServer('Radio ambiance calme')).toBe('Mood radio: calm');
  });

  it('are translated inside one another, but never the names they quote', async () => {
    await startLanguage('en');
    expect(trServer('Purge annulée : Fichier introuvable.')).toBe('Removal cancelled: File not found.');
    expect(trServer('Autre morceau de Voix')).toBe('Another track by Voix'); // « Voix » is also an equaliser profile
    expect(trServer('Proche via Culture : associé à Genre dans « Artiste inconnu »')).toBe('Close through Culture: linked to Genre in “Artiste inconnu”');
  });

  it('unknown texts stay as the server wrote them', async () => {
    await startLanguage('en');
    expect(trServer('[Errno 13] Permission denied')).toBe('[Errno 13] Permission denied');
    expect([trServer(null), trServer(undefined), trServer('')]).toEqual([null, undefined, '']);
  });

  it('errors show the English message and keep the original one', async () => {
    await startLanguage('en');
    const error = new ApiError(404, 'Playlist introuvable.');
    expect([error.message, error.detail]).toEqual(['Playlist not found.', 'Playlist introuvable.']);
  });
});
