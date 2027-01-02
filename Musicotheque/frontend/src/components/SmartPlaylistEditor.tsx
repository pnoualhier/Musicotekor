import { tr, isPlural, trServer } from '../i18n';
import { useEffect, useRef, useState } from 'react';
import { ListPlus, Plus, X } from 'lucide-react';
import { discoveryApi } from '../services/discoveryApi';
import type { SmartOperator, SmartPlaylistDetail, SmartPlaylistPreview, SmartPlaylistSortBy, SmartPlaylistSummary } from '../types/discovery';
import { formatNumber } from '../utils/format';
import {
  AVAILABILITY, buildRules, draftRules, FIELDS, isGroup, needsValue, newCondition, newKey, operatorLabel, SORTS,
  type DraftCondition, type DraftItem,
} from '../utils/smartRules';
import { Dialog, fieldClass, primaryButtonClass, secondaryButtonClass } from './Dialog';

const PREVIEW_DELAY_MS = 350;
const control =
  'rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2 py-1.5 text-xs text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/50';
const iconButton =
  'shrink-0 p-1.5 rounded-md text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-800 dark:hover:text-slate-100';

function MatchSelect({ value, onChange, label }: { value: 'all' | 'any'; onChange: (v: 'all' | 'any') => void; label: string }) {
  return (
    <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value as 'all' | 'any')} className={control}>
      <option value="all">{tr('toutes ces règles (ET)')}</option>
      <option value="any">{tr('au moins une de ces règles (OU)')}</option>
    </select>
  );
}

function ValueInput({ draft, which, label, onChange }: {
  draft: DraftCondition; which: 'a' | 'b'; label: string; onChange: (text: string) => void;
}) {
  const { kind } = FIELDS[draft.field];
  const common = { 'aria-label': label, value: draft[which], className: control };
  if (kind === 'availability' || kind === 'rating') {
    const options = kind === 'rating' ? ['1', '2', '3', '4', '5'].map((n) => [n, `${n} ★`]) : Object.entries(AVAILABILITY);
    return (
      <select {...common} onChange={(e) => onChange(e.target.value)}>
        <option value="">{tr('Choisir…')}</option>
        {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
      </select>
    );
  }
  const days = draft.op.endsWith('_days');
  const type = kind === 'number' || days ? 'number' : kind === 'date' ? 'date' : 'text';
  return (
    <input
      {...common} type={type} maxLength={200} min={type === 'number' ? 0 : undefined}
      placeholder={kind === 'duration' ? '3:30' : undefined}
      className={`${control} ${type === 'text' && kind !== 'duration' ? 'flex-1 min-w-32' : type === 'date' ? '' : 'w-24'}`}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

function ConditionRow({ draft, position, onChange, onRemove }: {
  draft: DraftCondition; position: string; onChange: (next: DraftCondition) => void; onRemove: () => void;
}) {
  const setField = (field: string) => {
    const sameKind = FIELDS[field].kind === FIELDS[draft.field].kind;
    const op = FIELDS[field].ops.includes(draft.op) ? draft.op : FIELDS[field].ops[0];
    onChange({ ...draft, field, op, ...(sameKind && op === draft.op ? {} : { a: '', b: '' }) });
  };
  const setOp = (op: SmartOperator) => {
    // A number of days and a calendar date are not the same kind of value.
    const keep = op.endsWith('_days') === draft.op.endsWith('_days') || FIELDS[draft.field].kind !== 'date';
    onChange({ ...draft, op, ...(keep ? {} : { a: '', b: '' }) });
  };
  return (
    <div role="group" aria-label={tr('Règle {position}', { position })} className="flex flex-wrap items-center gap-2">
      <select aria-label={tr('Critère de la règle {position}', { position })} value={draft.field} onChange={(e) => setField(e.target.value)} className={control}>
        {Object.entries(FIELDS).map(([id, f]) => <option key={id} value={id}>{f.label}</option>)}
      </select>
      <select aria-label={tr('Comparaison de la règle {position}', { position })} value={draft.op} onChange={(e) => setOp(e.target.value as SmartOperator)} className={control}>
        {FIELDS[draft.field].ops.map((op) => <option key={op} value={op}>{operatorLabel(draft.field, op)}</option>)}
      </select>
      {needsValue(draft.op) && (
        <ValueInput draft={draft} which="a" label={tr('Valeur de la règle {position}', { position })} onChange={(a) => onChange({ ...draft, a })} />
      )}
      {draft.op === 'between' && (
        <>
          <span className="text-xs">{tr('et')}</span>
          <ValueInput draft={draft} which="b" label={tr('Seconde valeur de la règle {position}', { position })} onChange={(b) => onChange({ ...draft, b })} />
        </>
      )}
      <button type="button" onClick={onRemove} aria-label={tr('Retirer la règle {position}', { position })} className={iconButton}>
        <X className="w-3.5 h-3.5" />
      </button>
    </div>
  );
}

interface SmartPlaylistEditorProps {
  /** Playlist to change, or to copy when `copy` is set; null for a new one. */
  source: SmartPlaylistSummary | null;
  copy: boolean;
  onClose: () => void;
  onSaved: (playlist: SmartPlaylistDetail, created: boolean) => void;
}

export function SmartPlaylistEditor({ source, copy, onClose, onSaved }: SmartPlaylistEditorProps) {
  const editing = source !== null && !copy;
  const [name, setName] = useState(source ? (copy ? tr('{name} (copie)', { name: source.is_preset ? trServer(source.name) : source.name }) : source.name) : '');
  const [description, setDescription] = useState((source?.is_preset ? trServer(source.description) : source?.description) ?? '');
  const [match, setMatch] = useState<'all' | 'any'>(source?.normalized_rules.match ?? 'all');
  const [items, setItems] = useState<DraftItem[]>(() => (source ? draftRules(source.normalized_rules) : [newCondition()]));
  const [sortBy, setSortBy] = useState<SmartPlaylistSortBy>(source?.sort_by ?? 'title');
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>(source?.sort_dir ?? 'asc');
  const [limit, setLimit] = useState(String(source?.limit_count ?? 100));
  const [preview, setPreview] = useState<SmartPlaylistPreview | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const request = useRef(0);

  const rules = buildRules(match, items);
  const limitCount = Number(limit);
  const limitOk = Number.isInteger(limitCount) && limitCount >= 1 && limitCount <= 5000;
  const query = rules && limitOk ? JSON.stringify({ rules, sort_by: sortBy, sort_dir: sortDir, limit_count: limitCount }) : null;

  useEffect(() => {
    const id = ++request.current;
    if (!query) {
      setPreview(null);
      return;
    }
    const timer = window.setTimeout(async () => {
      try {
        const result = await discoveryApi.previewSmartPlaylist(JSON.parse(query));
        if (id !== request.current) return; // an older answer must not replace a newer one
        setPreview(result);
        setError(null);
      } catch (err) {
        if (id !== request.current) return;
        setPreview(null);
        setError(err instanceof Error ? err.message : tr('Règles refusées.'));
      }
    }, PREVIEW_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [query]);

  const replace = (key: number, next: DraftItem | null) =>
    setItems((prev) => prev.flatMap((item) => (item.key !== key ? [item] : next ? [next] : [])));

  const save = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!rules || !limitOk || !name.trim()) return;
    setSaving(true);
    const payload = {
      name: name.trim(), description: description.trim(), rules, sort_by: sortBy, sort_dir: sortDir, limit_count: limitCount,
    };
    try {
      const saved = editing
        ? await discoveryApi.updateSmartPlaylist(source.id, payload)
        : await discoveryApi.createSmartPlaylist(payload);
      onSaved(saved, !editing);
    } catch (err) {
      setError(err instanceof Error ? err.message : tr('Enregistrement impossible.'));
      setSaving(false);
    }
  };

  const summary = !rules
    ? tr('Complétez les règles pour voir le résultat.')
    : !limitOk
      ? tr('Indiquez un nombre de morceaux entre 1 et 5 000.')
      : preview
        ? preview.total_matching > preview.track_count
          ? tr('{total_matching} morceaux correspondent, {track_count} seront gardés.', { total_matching: formatNumber(preview.total_matching), track_count: formatNumber(preview.track_count) })
          : `${formatNumber(preview.total_matching)} ${isPlural(preview.total_matching) ? tr('morceaux correspondent') : tr('morceau correspond')}.`
        : error ? '' : tr('Calcul…');

  return (
    <Dialog
      title={editing ? tr('Modifier la playlist intelligente') : tr('Nouvelle playlist intelligente')}
      subtitle={tr('La liste se met à jour toute seule quand votre bibliothèque change.')}
      onClose={onClose} widthClass="max-w-3xl"
    >
      <form onSubmit={save} className="p-5 space-y-5 text-xs text-slate-700 dark:text-slate-300">
        <div className="grid sm:grid-cols-2 gap-3">
          <label className="space-y-1">
            <span className="font-medium">{tr('Nom')}</span>
            <input data-autofocus required maxLength={256} value={name} onChange={(e) => setName(e.target.value)} className={fieldClass} />
          </label>
          <label className="space-y-1">
            <span className="font-medium">{tr('Description (facultative)')}</span>
            <input maxLength={1000} value={description} onChange={(e) => setDescription(e.target.value)} className={fieldClass} />
          </label>
        </div>

        <fieldset className="space-y-2.5">
          <legend className="mb-2 flex flex-wrap items-center gap-2">{tr('Garder les morceaux qui respectent')}{' '}<MatchSelect label={tr('Combinaison des règles')} value={match} onChange={setMatch} />
          </legend>
          {items.length === 0 && <p>{tr('Aucune règle : tous les morceaux sont gardés.')}</p>}
          {items.map((item, i) =>
            isGroup(item) ? (
              <fieldset key={item.key} className="rounded-lg border border-slate-300 dark:border-slate-700 p-3 space-y-2">
                <legend className="px-1 flex flex-wrap items-center gap-2">{tr('Groupe {v} :', { v: i + 1 })}<MatchSelect label={tr('Combinaison du groupe {v}', { v: i + 1 })} value={item.match} onChange={(m) => replace(item.key, { ...item, match: m })} />
                  <button type="button" onClick={() => replace(item.key, null)} aria-label={tr('Retirer le groupe {v}', { v: i + 1 })} className={iconButton}>
                    <X className="w-3.5 h-3.5" />
                  </button>
                </legend>
                {item.conditions.map((c, j) => (
                  <ConditionRow
                    key={c.key} draft={c} position={`${i + 1}.${j + 1}`}
                    onChange={(next) => replace(item.key, { ...item, conditions: item.conditions.map((x) => (x.key === c.key ? next : x)) })}
                    onRemove={() => replace(item.key, item.conditions.length > 1
                      ? { ...item, conditions: item.conditions.filter((x) => x.key !== c.key) } : null)}
                  />
                ))}
                <button
                  type="button" className={secondaryButtonClass} aria-label={tr('Ajouter au groupe {v}', { v: i + 1 })}
                  onClick={() => replace(item.key, { ...item, conditions: [...item.conditions, newCondition()] })}
                >
                  <Plus className="w-3.5 h-3.5" />{' '}{tr('Ajouter au groupe')}</button>
              </fieldset>
            ) : (
              <ConditionRow
                key={item.key} draft={item} position={String(i + 1)}
                onChange={(next) => replace(item.key, next)} onRemove={() => replace(item.key, null)}
              />
            ))}
          <div className="flex flex-wrap gap-2 pt-1">
            <button type="button" className={secondaryButtonClass} onClick={() => setItems((prev) => [...prev, newCondition()])}>
              <Plus className="w-3.5 h-3.5" />{' '}{tr('Ajouter une règle')}</button>
            <button
              type="button" className={secondaryButtonClass}
              onClick={() => setItems((prev) => [
                ...prev, { key: newKey(), match: match === 'all' ? 'any' : 'all', conditions: [newCondition(), newCondition()] },
              ])}
            >
              <ListPlus className="w-3.5 h-3.5" />{' '}{tr('Ajouter un groupe')}</button>
          </div>
        </fieldset>

        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          <label className="inline-flex items-center gap-2">{tr('Trier par')}<select value={sortBy} onChange={(e) => setSortBy(e.target.value as SmartPlaylistSortBy)} className={control}>
              {Object.entries(SORTS).map(([id, s]) => <option key={id} value={id}>{s.label}</option>)}
            </select>
          </label>
          {sortBy !== 'random' && (
            <select aria-label={tr('Sens du tri')} value={sortDir} onChange={(e) => setSortDir(e.target.value as 'asc' | 'desc')} className={control}>
              <option value="asc">{SORTS[sortBy].asc}</option>
              <option value="desc">{SORTS[sortBy].desc}</option>
            </select>
          )}
          <label className="inline-flex items-center gap-2">{tr('Garder au plus')}<input type="number" min={1} max={5000} value={limit} onChange={(e) => setLimit(e.target.value)} className={`${control} w-20`} />{tr('morceaux')}</label>
        </div>

        <div className="rounded-lg bg-slate-100 dark:bg-slate-800/60 p-3 space-y-1 min-h-16">
          <p role="status" className="font-medium text-slate-900 dark:text-slate-100">{summary}</p>
          {preview?.reading_files?.running && (
            <p>{tr('Les fichiers sont en cours de lecture pour cette règle : le nombre va évoluer.')}</p>
          )}
          {preview && preview.tracks.length > 0 && (
            <p className="truncate">{preview.tracks.map((t) => t.title).join(' · ')}{preview.track_count > preview.tracks.length ? '…' : ''}</p>
          )}
        </div>
        {error && <p role="alert" className="text-rose-700 dark:text-rose-400">{error}</p>}

        <div className="flex justify-end gap-2">
          <button type="button" onClick={onClose} className={secondaryButtonClass}>{tr('Annuler')}</button>
          <button type="submit" disabled={saving || !rules || !limitOk || !name.trim()} className={primaryButtonClass}>
            {editing ? tr('Enregistrer') : tr('Créer')}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
