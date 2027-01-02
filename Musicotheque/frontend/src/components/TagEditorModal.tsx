import { tr } from '../i18n';
import { useEffect, useState, type FormEvent } from 'react';
import { AlertTriangle } from 'lucide-react';
import { api } from '../services/api';
import { Dialog } from './Dialog';
import type { Track } from '../types/musicotheque';

const TAG_FIELDS = [
  { field: 'title', label: tr('Titre'), numeric: false },
  { field: 'artist', label: tr('Artiste'), numeric: false },
  { field: 'album', label: tr('Album'), numeric: false },
  { field: 'album_artist', label: tr('Artiste de l\'album'), numeric: false },
  { field: 'genre', label: tr('Genre'), numeric: false },
  { field: 'year', label: tr('Année'), numeric: true },
  { field: 'track_number', label: tr('N° de piste'), numeric: true },
  { field: 'disc_number', label: tr('N° de disque'), numeric: true },
  { field: 'composer', label: tr('Compositeur'), numeric: false },
  { field: 'author', label: tr('Auteur / parolier'), numeric: false },
  { field: 'comment', label: tr('Commentaire'), numeric: false },
] as const;

export type TagField = (typeof TAG_FIELDS)[number]['field'];

export interface TagChange {
  field: TagField;
  label: string;
  previousLabel: string;
  next: string | number | null;
  invalid: boolean;
}

/**
 * Compare the form values with the values currently known for the track and return only
 * the fields the user really changed. Untouched fields are never sent, so the tag writer
 * cannot overwrite or delete them as a side effect.
 */
export function computeTagChanges(
  track: Pick<Track, TagField>,
  form: Record<TagField, string>
): TagChange[] {
  const changes: TagChange[] = [];
  for (const { field, label, numeric } of TAG_FIELDS) {
    const raw = track[field] as string | number | null | undefined;
    const previous = raw == null ? '' : String(raw).trim();
    const current = (form[field] ?? '').trim();
    if (current === previous) continue;
    let next: string | number | null = current === '' ? null : current;
    let invalid = false;
    if (numeric && next !== null) {
      const parsed = Number(next);
      invalid = !Number.isInteger(parsed) || parsed < 0;
      next = invalid ? next : parsed;
    }
    changes.push({ field, label, previousLabel: previous === '' ? tr('(vide)') : previous, next, invalid });
  }
  return changes;
}

interface TagEditorModalProps {
  track: Track | null;
  onClose: () => void;
  onSaved: (updated: Track, fields: string[]) => void;
  onError: (msg: string) => void;
}

export function TagEditorModal({ track, onClose, onSaved, onError }: TagEditorModalProps) {
  const [title, setTitle] = useState('');
  const [artist, setArtist] = useState('');
  const [album, setAlbum] = useState('');
  const [albumArtist, setAlbumArtist] = useState('');
  const [genre, setGenre] = useState('');
  const [year, setYear] = useState('');
  const [trackNumber, setTrackNumber] = useState('');
  const [discNumber, setDiscNumber] = useState('');
  const [composer, setComposer] = useState('');
  const [author, setAuthor] = useState('');
  const [comment, setComment] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!track) return;
    setTitle(track.title ?? '');
    setArtist(track.artist ?? '');
    setAlbum(track.album ?? '');
    setAlbumArtist(track.album_artist ?? '');
    setGenre(track.genre ?? '');
    setYear(track.year != null ? String(track.year) : '');
    setTrackNumber(track.track_number != null ? String(track.track_number) : '');
    setDiscNumber(track.disc_number != null ? String(track.disc_number) : '');
    setComposer(track.composer ?? '');
    setAuthor(track.author ?? '');
    setComment(track.comment ?? '');
    setConfirmed(false);
  }, [track]);

  if (!track) return null;

  const changes = computeTagChanges(track, {
    title,
    artist,
    album,
    album_artist: albumArtist,
    genre,
    year,
    track_number: trackNumber,
    disc_number: discNumber,
    composer,
    author,
    comment,
  });
  const invalidNumbers = changes.filter((c) => c.invalid);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!confirmed || changes.length === 0 || invalidNumbers.length > 0) return;
    setSaving(true);
    try {
      // Only the fields the user actually changed are sent: untouched tags stay as they are in the file.
      const patch: Record<string, string | number | null> = {};
      for (const c of changes) patch[c.field] = c.next;
      const res = await api.updateTrackMetadata(track.id, patch, true);
      onSaved(res.track, res.written_fields);
      onClose();
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Impossible de modifier les tags du fichier.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Dialog title={tr('Éditer les tags du fichier audio')} subtitle={track.file_path} onClose={onClose} widthClass="max-w-xl">
        <form onSubmit={handleSubmit} className="p-5 space-y-4 text-xs">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <label className="space-y-1 sm:col-span-2">
              <span className="font-medium text-slate-600 dark:text-slate-300">{tr('Titre')}</span>
              <input
                type="text"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600 dark:text-slate-300">{tr('Artiste')}</span>
              <input
                type="text"
                value={artist}
                onChange={(e) => setArtist(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600 dark:text-slate-300">{tr('Artiste de l\'album')}</span>
              <input
                type="text"
                value={albumArtist}
                onChange={(e) => setAlbumArtist(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600 dark:text-slate-300">{tr('Album')}</span>
              <input
                type="text"
                value={album}
                onChange={(e) => setAlbum(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600 dark:text-slate-300">{tr('Genre')}</span>
              <input
                type="text"
                value={genre}
                onChange={(e) => setGenre(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600 dark:text-slate-300">{tr('Année')}</span>
              <input
                type="number"
                min={1000}
                max={2999}
                value={year}
                onChange={(e) => setYear(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 font-mono-tabular text-slate-900 dark:text-slate-100"
              />
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="space-y-1">
                <span className="font-medium text-slate-600 dark:text-slate-300">{tr('Piste n°')}</span>
                <input
                  type="number"
                  min={0}
                  value={trackNumber}
                  onChange={(e) => setTrackNumber(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 font-mono-tabular text-slate-900 dark:text-slate-100"
                />
              </label>
              <label className="space-y-1">
                <span className="font-medium text-slate-600 dark:text-slate-300">{tr('Disque n°')}</span>
                <input
                  type="number"
                  min={0}
                  value={discNumber}
                  onChange={(e) => setDiscNumber(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 font-mono-tabular text-slate-900 dark:text-slate-100"
                />
              </label>
            </div>
            <label className="space-y-1">
              <span className="font-medium text-slate-600 dark:text-slate-300">{tr('Compositeur')}</span>
              <input
                type="text"
                value={composer}
                onChange={(e) => setComposer(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="space-y-1">
              <span className="font-medium text-slate-600 dark:text-slate-300">{tr('Auteur / Parolier')}</span>
              <input
                type="text"
                value={author}
                onChange={(e) => setAuthor(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="space-y-1 sm:col-span-2">
              <span className="font-medium text-slate-600 dark:text-slate-300">{tr('Commentaire')}</span>
              <textarea
                rows={2}
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
          </div>

          {(track.isrc || track.musicbrainz_track_id || track.musicbrainz_album_id || track.cover_source) && (
            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#161A23] px-3 py-2 text-[11px] font-mono-tabular text-slate-500 dark:text-slate-400 space-y-0.5">
              {track.isrc && <div>{tr('ISRC : {isrc}', { isrc: track.isrc })}</div>}
              {track.musicbrainz_track_id && <div>{tr('MB Track ID : {musicbrainz_track_id}', { musicbrainz_track_id: track.musicbrainz_track_id })}</div>}
              {track.musicbrainz_album_id && <div>{tr('MB Album ID : {musicbrainz_album_id}', { musicbrainz_album_id: track.musicbrainz_album_id })}</div>}
              {track.cover_source && <div>{tr('Source pochette : {cover_source}', { cover_source: track.cover_source })}</div>}
            </div>
          )}

          <div
            data-testid="tag-changes-summary"
            className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#161A23] px-3 py-2 space-y-1"
          >
            <p className="font-medium text-slate-700 dark:text-slate-200">
              {changes.length === 0
                ? tr('Aucune modification : rien ne sera écrit dans le fichier.')
                : tr('Modifications qui seront écrites dans le fichier ({changes}) :', { changes: changes.length })}
            </p>
            {changes.length > 0 && (
              <ul className="space-y-0.5 text-[11px] text-slate-600 dark:text-slate-300">
                {changes.map((c) => (
                  <li key={c.field}>
                    <span className="font-semibold">{c.label}</span> :{' '}
                    <span className="line-through opacity-70">{c.previousLabel}</span> →{' '}
                    {c.invalid ? (
                      <span className="text-red-600 dark:text-red-400">{tr('valeur numérique invalide')}</span>
                    ) : c.next === null ? (
                      <span className="text-red-600 dark:text-red-400">{tr('tag supprimé du fichier')}</span>
                    ) : (
                      <span>{String(c.next)}</span>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="rounded-lg border border-amber-300 dark:border-amber-800/70 bg-amber-50 dark:bg-amber-500/10 p-3 text-amber-900 dark:text-amber-200 space-y-2">
            <div className="flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <p className="leading-relaxed">{tr('Par défaut, Musicothèque ne modifie jamais vos fichiers. En validant ci-dessous, seuls les tags listés ci-dessus seront écrits dans le fichier audio d\'origine ; les autres tags et les données sonores restent inchangés (les données éditoriales de Musicotekor Culture restent séparées).')}</p>
            </div>
            <label className="flex items-center gap-2 font-medium cursor-pointer">
              <input
                type="checkbox"
                checked={confirmed}
                onChange={(e) => setConfirmed(e.target.checked)}
                className="accent-amber-600"
              />{tr('Je confirme vouloir modifier les tags intégrés dans ce fichier local.')}</label>
          </div>

          <div className="flex items-center justify-end gap-2 pt-1">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-2 rounded-lg border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
            >{tr('Annuler')}</button>
            <button
              type="submit"
              disabled={!confirmed || saving || changes.length === 0 || invalidNumbers.length > 0}
              className="px-4 py-2 rounded-lg bg-amber-600 hover:bg-amber-700 text-white font-semibold disabled:opacity-40"
            >
              {saving ? tr('Écriture…') : tr('Écrire dans le fichier')}
            </button>
          </div>
        </form>
    </Dialog>
  );
}
