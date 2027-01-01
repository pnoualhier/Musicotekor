import { useCallback, useEffect, useState } from 'react';
import { AlertTriangle, ChevronLeft, ChevronRight, Search, Trash2 } from 'lucide-react';
import { Dialog, primaryButtonClass, secondaryButtonClass } from '../components/Dialog';
import { api } from '../services/api';
import type { MissingTrack, PurgePreview, ScanLocation } from '../types/musicotheque';
import { formatDateTime } from '../utils/format';

interface MissingTracksViewProps {
  refreshToken: number;
  onNotify: (tone: 'success' | 'warning' | 'error' | 'info', title: string, detail?: string) => void;
}

const PAGE_SIZE = 100;
const selectClass =
  'rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12151C] px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-300 focus:outline-none focus:ring-2 focus:ring-teal-500/40';

const plural = (n: number, one: string, many: string) => `${n} ${n > 1 ? many : one}`;

export function MissingTracksView({ refreshToken, onNotify }: MissingTracksViewProps) {
  const [items, setItems] = useState<MissingTrack[]>([]);
  const [total, setTotal] = useState(0);
  const [unreachable, setUnreachable] = useState(0);
  const [locations, setLocations] = useState<ScanLocation[]>([]);
  const [search, setSearch] = useState('');
  const [locationId, setLocationId] = useState('');
  const [playlists, setPlaylists] = useState<'all' | 'in_playlist' | 'not_in_playlist'>('all');
  const [offset, setOffset] = useState(0);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [loading, setLoading] = useState(true);
  const [includePlaylists, setIncludePlaylists] = useState(false);
  const [preview, setPreview] = useState<PurgePreview | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const res = await api.getMissingTracks({
        search: search.trim() || undefined,
        location_id: locationId ? Number(locationId) : undefined,
        playlists,
        offset,
        limit: PAGE_SIZE,
      });
      setItems(res.items);
      setTotal(res.total);
      setUnreachable(res.unreachable_total);
      if (res.items.length === 0 && res.total > 0) setOffset(0);
    } catch (err) {
      onNotify('error', 'Chargement impossible', err instanceof Error ? err.message : undefined);
    } finally {
      setLoading(false);
    }
  }, [search, locationId, playlists, offset, onNotify]);

  useEffect(() => {
    const timer = window.setTimeout(load, 150);
    return () => window.clearTimeout(timer);
  }, [load, refreshToken]);

  useEffect(() => {
    api.getLocations().then((res) => setLocations(res.items)).catch(() => undefined);
  }, []);

  const resetTo = <T,>(setter: (v: T) => void) => (v: T) => {
    setter(v);
    setOffset(0);
    setSelected(new Set()); // never purge something the current filter no longer shows
  };

  const pageSelected = items.length > 0 && items.every((t) => selected.has(t.id));
  const toggle = (ids: number[], on: boolean) =>
    setSelected((prev) => {
      const next = new Set(prev);
      ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
      return next;
    });

  const openPreview = async (include: boolean) => {
    setBusy(true);
    try {
      setIncludePlaylists(include);
      setPreview(await api.previewMissingPurge([...selected], include));
    } catch (err) {
      onNotify('error', 'Vérification impossible', err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  };

  const purge = async () => {
    setBusy(true);
    try {
      const res = await api.purgeMissing([...selected], includePlaylists);
      setPreview(null);
      setSelected(new Set());
      onNotify(
        'success',
        `${plural(res.purged, 'entrée retirée', 'entrées retirées')} de la bibliothèque`,
        res.recovered > 0
          ? `${plural(res.recovered, 'fichier retrouvé', 'fichiers retrouvés')} et conservé(s).`
          : 'Aucun fichier audio n’a été supprimé.'
      );
      await load();
    } catch (err) {
      onNotify('error', 'Purge impossible', err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  };

  const c = preview?.consequences;
  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">Fichiers absents</h1>
        <p className="text-sm text-slate-600 dark:text-slate-400 mt-1">
          Ces morceaux restent dans la bibliothèque tant que vous ne les retirez pas. Si un fichier revient à sa place, il
          redevient disponible à la prochaine analyse.
        </p>
      </div>

      {unreachable > 0 && (
        <p className="flex items-start gap-2 rounded-lg border border-amber-300 dark:border-amber-800/70 bg-amber-50 dark:bg-amber-500/10 px-4 py-2.5 text-xs text-amber-900 dark:text-amber-200">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          {plural(unreachable, 'morceau est', 'morceaux sont')} sur un disque déconnecté ou inaccessible. Cette absence est
          temporaire : ils ne sont pas listés ici et ne peuvent pas être retirés.
        </p>
      )}

      <div className="flex flex-wrap items-center gap-2.5">
        <div className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={search}
            onChange={(e) => resetTo(setSearch)(e.target.value)}
            aria-label="Filtrer les fichiers absents"
            placeholder="Filtrer par titre, artiste ou chemin…"
            className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12151C] pl-8 pr-3 py-1.5 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-500 dark:placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
        </div>
        <select value={locationId} onChange={(e) => resetTo(setLocationId)(e.target.value)} aria-label="Filtrer par emplacement" className={selectClass}>
          <option value="">Tous les emplacements</option>
          {locations.map((loc) => (
            <option key={loc.id} value={loc.id}>
              {loc.label || loc.path}
            </option>
          ))}
        </select>
        <select
          value={playlists}
          onChange={(e) => resetTo(setPlaylists)(e.target.value as typeof playlists)}
          aria-label="Filtrer par présence dans une playlist"
          className={selectClass}
        >
          <option value="all">Avec ou sans playlist</option>
          <option value="not_in_playlist">Hors playlist</option>
          <option value="in_playlist">Dans une playlist</option>
        </select>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p role="status" className="text-xs text-slate-600 dark:text-slate-400 tabular-nums">
          {plural(total, 'fichier absent', 'fichiers absents')} · {plural(selected.size, 'sélectionné', 'sélectionnés')}
        </p>
        <button
          type="button"
          disabled={selected.size === 0 || busy}
          onClick={() => openPreview(false)}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-rose-700 hover:bg-rose-800 text-white text-xs font-semibold disabled:opacity-40"
        >
          <Trash2 className="w-3.5 h-3.5" />
          Retirer de la bibliothèque…
        </button>
      </div>

      {items.length === 0 ? (
        <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-800 py-14 text-center text-sm text-slate-700 dark:text-slate-300">
          {loading ? 'Chargement…' : 'Aucun fichier absent.'}
        </div>
      ) : (
        <div className="overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C]">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-200 dark:border-slate-800 text-xs text-left text-slate-600 dark:text-slate-400">
                <th className="w-10 py-2.5 pl-3">
                  <input
                    type="checkbox"
                    aria-label="Sélectionner toute la page"
                    checked={pageSelected}
                    onChange={(e) => toggle(items.map((t) => t.id), e.target.checked)}
                    className="accent-teal-600"
                  />
                </th>
                <th className="py-2.5 px-3 font-medium">Morceau</th>
                <th className="py-2.5 px-3 font-medium hidden md:table-cell">Absent depuis</th>
                <th className="py-2.5 px-3 font-medium hidden lg:table-cell">Utilisé dans</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
              {items.map((t) => (
                <tr key={t.id} className="hover:bg-slate-50 dark:hover:bg-slate-800/45">
                  <td className="py-2 pl-3">
                    <input
                      type="checkbox"
                      aria-label={`Sélectionner ${t.title}`}
                      checked={selected.has(t.id)}
                      onChange={(e) => toggle([t.id], e.target.checked)}
                      className="accent-teal-600"
                    />
                  </td>
                  <td className="py-2 px-3 max-w-0 w-full">
                    <span className="block truncate font-medium text-slate-900 dark:text-slate-100">
                      {t.title}
                      {t.artist ? ` — ${t.artist}` : ''}
                    </span>
                    <span className="block truncate text-xs text-slate-600 dark:text-slate-400" title={t.file_path}>
                      {t.file_path}
                    </span>
                  </td>
                  <td className="py-2 px-3 text-xs text-slate-600 dark:text-slate-400 hidden md:table-cell whitespace-nowrap">
                    {formatDateTime(t.missing_since)}
                  </td>
                  <td className="py-2 px-3 text-xs text-slate-600 dark:text-slate-400 hidden lg:table-cell whitespace-nowrap">
                    {[
                      t.playlist_entries > 0 && plural(t.playlist_entries, 'entrée de playlist', 'entrées de playlist'),
                      t.history_entries > 0 && plural(t.history_entries, 'écoute', 'écoutes'),
                    ]
                      .filter(Boolean)
                      .join(' · ') || '—'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {total > PAGE_SIZE && (
        <div className="flex items-center justify-end gap-1.5">
          <button type="button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))} className={secondaryButtonClass}>
            <ChevronLeft className="w-3.5 h-3.5" />
            Précédent
          </button>
          <button type="button" disabled={offset + PAGE_SIZE >= total} onClick={() => setOffset(offset + PAGE_SIZE)} className={secondaryButtonClass}>
            Suivant
            <ChevronRight className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {preview && c && (
        <Dialog title="Retirer ces morceaux de la bibliothèque ?" onClose={() => setPreview(null)} widthClass="max-w-lg">
          <div className="p-5 space-y-3 text-xs text-slate-700 dark:text-slate-300">
            <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {plural(preview.purgeable, 'entrée sera retirée', 'entrées seront retirées')} de la base. Aucun fichier audio ne
              sera supprimé.
            </p>
            {(c.playlist_entries > 0 || c.history_entries > 0 || c.culture_links > 0 || c.favorites > 0) && (
              <div>
                <p>Disparaîtront aussi, avec ces entrées :</p>
                <ul className="list-disc pl-5 mt-1 space-y-0.5">
                  {c.playlist_entries > 0 && (
                    <li>
                      {plural(c.playlist_entries, 'entrée', 'entrées')} dans : {c.playlists.join(', ')}
                    </li>
                  )}
                  {c.history_entries > 0 && <li>{plural(c.history_entries, 'écoute', 'écoutes')} de l’historique</li>}
                  {c.culture_links > 0 && <li>{plural(c.culture_links, 'lien', 'liens')} avec le catalogue Culture</li>}
                  {c.favorites > 0 && <li>{plural(c.favorites, 'favori', 'favoris')}</li>}
                </ul>
              </div>
            )}
            {preview.found_again > 0 && (
              <p>{plural(preview.found_again, 'fichier est revenu : il sera conservé', 'fichiers sont revenus : ils seront conservés')}.</p>
            )}
            {preview.refused > 0 && <p>{plural(preview.refused, 'morceau ne peut', 'morceaux ne peuvent')} pas être retiré(s) : disque absent ou fichier présent.</p>}
            {(preview.kept_in_playlists > 0 || includePlaylists) && (
              <label className="flex items-start gap-2 rounded-lg border border-slate-200 dark:border-slate-800 px-3 py-2">
                <input
                  type="checkbox"
                  checked={includePlaylists}
                  disabled={busy}
                  onChange={(e) => openPreview(e.target.checked)}
                  className="accent-rose-600 mt-0.5"
                />
                <span>
                  Retirer aussi les morceaux présents dans une playlist
                  {!includePlaylists && ` (${preview.kept_in_playlists} conservé(s) pour l’instant)`}
                </span>
              </label>
            )}
            <p>Une sauvegarde de la base est créée juste avant.</p>
            <div className="flex justify-end gap-2 pt-1">
              <button type="button" data-autofocus onClick={() => setPreview(null)} className={secondaryButtonClass}>
                Annuler
              </button>
              <button type="button" disabled={busy || (preview.purgeable === 0 && preview.found_again === 0)} onClick={purge} className={primaryButtonClass}>
                {preview.purgeable > 0 ? `Retirer ${plural(preview.purgeable, 'entrée', 'entrées')}` : 'Mettre à jour'}
              </button>
            </div>
          </div>
        </Dialog>
      )}
    </div>
  );
}
