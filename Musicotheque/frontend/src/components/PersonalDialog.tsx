import { tr, isPlural, trServer } from '../i18n';
import { useEffect, useState } from 'react';
import { Plus, X } from 'lucide-react';
import { discoveryApi } from '../services/discoveryApi';
import type { PersonalTags } from '../types/discovery';
import { Dialog, fieldClass, primaryButtonClass, secondaryButtonClass } from './Dialog';
import { ratingText, StarRating } from './StarRating';

const MAX_NOTE = 1000;
const MAX_TAG = 40;
const chip =
  'inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs border-slate-300 dark:border-slate-700 text-slate-800 dark:text-slate-200';
const fold = (text: string) => text.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().trim();

interface PersonalDialogProps {
  /** One track: everything can be changed. Several: rating and tags only. */
  trackIds: number[];
  title: string;
  onClose: () => void;
  onSaved: (message: string) => void;
}

/** What the user thinks of a track. Kept in the application's database, never in the audio file. */
export function PersonalDialog({ trackIds, title, onClose, onSaved }: PersonalDialogProps) {
  const single = trackIds.length === 1;
  const [loaded, setLoaded] = useState(!single);
  const [rating, setRating] = useState<number | null>(null);
  const [ratingTouched, setRatingTouched] = useState(false);
  const [tags, setTags] = useState<string[]>([]);
  const [removed, setRemoved] = useState<string[]>([]);
  const [note, setNote] = useState('');
  const [known, setKnown] = useState<PersonalTags>({ items: [], suggestions: [] });
  const [typed, setTyped] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let cancelled = false;
    discoveryApi.listPersonalTags().then((r) => !cancelled && setKnown(r)).catch(() => undefined);
    if (single) {
      discoveryApi.getTrackPrefs(trackIds[0])
        .then((p) => {
          if (cancelled) return;
          setRating(p.rating);
          setTags(p.mood_tags);
          setNote(p.notes ?? '');
          setLoaded(true);
        })
        .catch((err) => !cancelled && setError(err instanceof Error ? err.message : tr('Lecture impossible.')));
    }
    return () => {
      cancelled = true;
    };
  }, [single, trackIds]);

  const has = (list: string[], tag: string) => list.some((t) => fold(t) === fold(tag));
  const add = (text: string) => {
    const tag = text.trim().replace(/\s+/g, ' ').toLowerCase();
    if (tag && !has(tags, tag)) setTags((prev) => [...prev, tag]);
    setRemoved((prev) => prev.filter((t) => fold(t) !== fold(tag)));
    setTyped('');
  };
  const pending = typed.trim() && !has(tags, typed) ? [...tags, typed.trim()] : tags;
  const offered = [...known.items.map((t) => t.name), ...known.suggestions.map((t) => trServer(t))].filter((t) => !has(tags, t) && !has(removed, t)).slice(0, 14);

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      if (single) {
        await discoveryApi.updateTrackPrefs(trackIds[0], {
          ...(rating === null ? { clear_rating: true } : { rating }), mood_tags: pending, notes: note,
        });
        onSaved(tr('Informations personnelles enregistrées'));
      } else {
        const { changed } = await discoveryApi.updateManyTrackPrefs({
          track_ids: trackIds,
          ...(ratingTouched ? (rating === null ? { clear_rating: true } : { rating }) : {}),
          add_tags: pending, remove_tags: removed,
        });
        onSaved(`${changed} ${isPlural(changed) ? tr('morceaux modifiés') : tr('morceau modifié')}`);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : tr('Enregistrement impossible.'));
      setSaving(false);
    }
  };

  return (
    <Dialog title={tr('Note, tags et annotation')} subtitle={title} onClose={onClose} widthClass="max-w-lg">
      <form onSubmit={save} className="p-5 space-y-5 text-xs text-slate-700 dark:text-slate-300">
        <p>{tr('Ces informations vous appartiennent et restent dans Musicotekor. Vos fichiers ne sont pas modifiés.')}</p>
        <div className="flex items-center gap-3">
          <span className="font-medium w-16">{tr('Ma note')}</span>
          <StarRating
            size="md" label={tr('Ma note')} value={rating}
            onChange={(r) => { setRating(r); setRatingTouched(true); }}
          />
          <span>{!single && !ratingTouched ? tr('Inchangée') : ratingText(rating)}</span>
          {!single && !ratingTouched && (
            <button type="button" className="underline" onClick={() => setRatingTouched(true)}>{tr('Retirer la note')}</button>
          )}
        </div>

        <fieldset className="space-y-2">
          <legend className="font-medium mb-1.5">{single ? tr('Mes tags') : tr('Tags à ajouter')}</legend>
          <div className="flex flex-wrap gap-1.5">
            {tags.length === 0 && <span className="text-slate-500 dark:text-slate-400">{tr('Aucun')}</span>}
            {tags.map((tag) => (
              <span key={tag} className={`${chip} bg-teal-50 dark:bg-teal-500/10`}>
                {tag}
                <button type="button" aria-label={tr('Enlever le tag {tag}', { tag })} onClick={() => setTags((prev) => prev.filter((t) => t !== tag))}>
                  <X className="w-3 h-3" />
                </button>
              </span>
            ))}
          </div>
          <div className="flex gap-2">
            <input
              aria-label={tr('Nouveau tag')} placeholder={tr('Nouveau tag')} maxLength={MAX_TAG} value={typed}
              onChange={(e) => setTyped(e.target.value)}
              onKeyDown={(e) => {
                if ((e.key === 'Enter' || e.key === ',') && typed.trim()) {
                  e.preventDefault();
                  add(typed);
                }
              }}
              className={`${fieldClass} max-w-52`}
            />
            <button type="button" disabled={!typed.trim()} onClick={() => add(typed)} className={secondaryButtonClass}>
              <Plus className="w-3.5 h-3.5" />{' '}{tr('Ajouter')}</button>
          </div>
          {offered.length > 0 && (
            <div className="flex flex-wrap gap-1.5" role="group" aria-label={tr('Tags proposés')}>
              {offered.map((tag) => (
                <button key={tag} type="button" onClick={() => add(tag)} className={`${chip} hover:bg-slate-100 dark:hover:bg-slate-800`}>
                  <Plus className="w-3 h-3" aria-hidden="true" /> {tag}
                </button>
              ))}
            </div>
          )}
        </fieldset>

        {!single && known.items.length > 0 && (
          <fieldset className="space-y-2">
            <legend className="font-medium mb-1.5">{tr('Tags à retirer')}</legend>
            <div className="flex flex-wrap gap-x-4 gap-y-1.5">
              {known.items.filter((t) => !has(tags, t.name)).map(({ name }) => (
                <label key={name} className="inline-flex items-center gap-1.5">
                  <input
                    type="checkbox" checked={has(removed, name)} className="accent-teal-600"
                    onChange={(e) => setRemoved((prev) => (e.target.checked ? [...prev, name] : prev.filter((t) => t !== name)))}
                  />
                  {name}
                </label>
              ))}
            </div>
          </fieldset>
        )}

        {single && (
          <label className="block space-y-1.5">
            <span className="font-medium">{tr('Mon annotation')}</span>
            <textarea
              rows={4} maxLength={MAX_NOTE} value={note} onChange={(e) => setNote(e.target.value)}
              placeholder={tr('Un souvenir, une version préférée, une remarque…')} className={fieldClass}
            />
            <span className="block text-right text-slate-500 dark:text-slate-400 tabular-nums">{note.length} / {MAX_NOTE}</span>
          </label>
        )}
        {error && <p role="alert" className="text-rose-700 dark:text-rose-400">{error}</p>}
        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className={secondaryButtonClass}>{tr('Annuler')}</button>
          <button type="submit" disabled={saving || !loaded} className={primaryButtonClass}>{tr('Enregistrer')}</button>
        </div>
      </form>
    </Dialog>
  );
}
