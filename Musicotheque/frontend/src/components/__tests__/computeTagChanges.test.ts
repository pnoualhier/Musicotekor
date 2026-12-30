import { describe, expect, it } from 'vitest';
import { computeTagChanges, type TagField } from '../TagEditorModal';

const track: Record<TagField, string | number | null> = {
  title: 'Ne me quitte pas',
  artist: 'Jacques Brel',
  album: 'La Valse à mille temps',
  album_artist: null,
  genre: 'Chanson',
  year: 1959,
  track_number: 3,
  disc_number: null,
  composer: null,
  author: null,
  comment: null,
};

const formFrom = (t: typeof track): Record<TagField, string> =>
  Object.fromEntries(Object.entries(t).map(([k, v]) => [k, v == null ? '' : String(v)])) as Record<TagField, string>;

describe('computeTagChanges (politique : seuls les champs modifiés sont écrits)', () => {
  it('ne renvoie rien quand le formulaire est inchangé', () => {
    expect(computeTagChanges(track as never, formFrom(track))).toEqual([]);
  });

  it('ignore les espaces ajoutés autour d’une valeur inchangée', () => {
    expect(computeTagChanges(track as never, { ...formFrom(track), title: '  Ne me quitte pas ' })).toEqual([]);
  });

  it('ne renvoie que le champ modifié', () => {
    const changes = computeTagChanges(track as never, { ...formFrom(track), genre: 'Chanson française' });
    expect(changes).toHaveLength(1);
    expect(changes[0]).toMatchObject({ field: 'genre', previousLabel: 'Chanson', next: 'Chanson française', invalid: false });
  });

  it('signale explicitement une suppression (valeur vidée → null)', () => {
    const changes = computeTagChanges(track as never, { ...formFrom(track), album: '' });
    expect(changes).toEqual([
      expect.objectContaining({ field: 'album', next: null, previousLabel: 'La Valse à mille temps' }),
    ]);
  });

  it('convertit les champs numériques et refuse les valeurs invalides', () => {
    const ok = computeTagChanges(track as never, { ...formFrom(track), year: '1961' });
    expect(ok[0]).toMatchObject({ field: 'year', next: 1961, invalid: false });
    const bad = computeTagChanges(track as never, { ...formFrom(track), track_number: '3/12' });
    expect(bad[0]).toMatchObject({ field: 'track_number', invalid: true });
  });
});
