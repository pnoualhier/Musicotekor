import { useCallback, useEffect, useState } from 'react';
import {
  Heart,
  Pencil,
  Play,
  Plus,
  RefreshCw,
  Shuffle,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { AlbumArtwork } from '../../components/AlbumArtwork';
import { discoveryApi } from '../../services/discoveryApi';
import type {
  SmartPlaylistDetail,
  SmartPlaylistRules,
  SmartPlaylistSortBy,
  SmartPlaylistSummary,
} from '../../types/discovery';
import type { Track } from '../../types/musicotheque';
import { formatDuration } from '../../utils/format';

interface DiscoverySmartPlaylistsViewProps {
  refreshToken: number;
  currentTrackId: number | null;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onPlayAll: (tracks: Track[], shuffle: boolean, source?: string) => void;
  onToggleFavorite: (track: Track) => void;
  onNotify: (tone: 'info' | 'success' | 'warning' | 'error', title: string, detail?: string) => void;
  onError: (msg: string) => void;
}

const SORT_OPTIONS: Array<{ value: SmartPlaylistSortBy; label: string }> = [
  { value: 'title', label: 'Titre' },
  { value: 'artist', label: 'Artiste' },
  { value: 'year', label: 'Année' },
  { value: 'play_count', label: 'Écoutes' },
  { value: 'duration_seconds', label: 'Durée' },
  { value: 'last_played_at', label: 'Dernière écoute' },
  { value: 'indexed_at', label: 'Date d’ajout' },
  { value: 'rating', label: 'Note' },
];

interface FormState {
  id: number | null;
  name: string;
  description: string;
  sort_by: SmartPlaylistSortBy;
  sort_dir: 'asc' | 'desc';
  limit_count: number;
  artist: string;
  album: string;
  genre: string;
  style: string;
  mood: string;
  folder: string;
  file_format: string;
  year_min: string;
  year_max: string;
  duration_min: string;
  duration_max: string;
  play_count_min: string;
  play_count_max: string;
  rating_min: string;
  added_within_days: string;
  last_played_before_days: string;
  never_played: boolean;
  is_favorite: 'any' | 'true' | 'false';
  has_culture: 'any' | 'true' | 'false';
}

const EMPTY_FORM: FormState = {
  id: null,
  name: '',
  description: '',
  sort_by: 'title',
  sort_dir: 'asc',
  limit_count: 100,
  artist: '',
  album: '',
  genre: '',
  style: '',
  mood: '',
  folder: '',
  file_format: '',
  year_min: '',
  year_max: '',
  duration_min: '',
  duration_max: '',
  play_count_min: '',
  play_count_max: '',
  rating_min: '',
  added_within_days: '',
  last_played_before_days: '',
  never_played: false,
  is_favorite: 'any',
  has_culture: 'any',
};

function rulesToForm(pl: SmartPlaylistSummary): FormState {
  const r = pl.rules || {};
  return {
    id: pl.id,
    name: pl.name,
    description: pl.description || '',
    sort_by: pl.sort_by,
    sort_dir: pl.sort_dir,
    limit_count: pl.limit_count,
    artist: r.artist || '',
    album: r.album || '',
    genre: r.genre || '',
    style: r.style || '',
    mood: r.mood || '',
    folder: r.folder || '',
    file_format: r.file_format || '',
    year_min: r.year_min !== undefined ? String(r.year_min) : '',
    year_max: r.year_max !== undefined ? String(r.year_max) : '',
    duration_min: r.duration_min !== undefined ? String(r.duration_min) : '',
    duration_max: r.duration_max !== undefined ? String(r.duration_max) : '',
    play_count_min: r.play_count_min !== undefined ? String(r.play_count_min) : '',
    play_count_max: r.play_count_max !== undefined ? String(r.play_count_max) : '',
    rating_min: r.rating_min !== undefined ? String(r.rating_min) : '',
    added_within_days: r.added_within_days !== undefined ? String(r.added_within_days) : '',
    last_played_before_days: r.last_played_before_days !== undefined ? String(r.last_played_before_days) : '',
    never_played: Boolean(r.never_played),
    is_favorite: r.is_favorite === true ? 'true' : r.is_favorite === false ? 'false' : 'any',
    has_culture: r.has_culture === true ? 'true' : r.has_culture === false ? 'false' : 'any',
  };
}

function formToRules(f: FormState): SmartPlaylistRules {
  const rules: SmartPlaylistRules = {};
  if (f.artist.trim()) rules.artist = f.artist.trim();
  if (f.album.trim()) rules.album = f.album.trim();
  if (f.genre.trim()) rules.genre = f.genre.trim();
  if (f.style.trim()) rules.style = f.style.trim();
  if (f.mood.trim()) rules.mood = f.mood.trim();
  if (f.folder.trim()) rules.folder = f.folder.trim();
  if (f.file_format.trim()) rules.file_format = f.file_format.trim();
  if (f.year_min.trim()) rules.year_min = Number(f.year_min);
  if (f.year_max.trim()) rules.year_max = Number(f.year_max);
  if (f.duration_min.trim()) rules.duration_min = Number(f.duration_min);
  if (f.duration_max.trim()) rules.duration_max = Number(f.duration_max);
  if (f.play_count_min.trim()) rules.play_count_min = Number(f.play_count_min);
  if (f.play_count_max.trim()) rules.play_count_max = Number(f.play_count_max);
  if (f.rating_min.trim()) rules.rating_min = Number(f.rating_min);
  if (f.added_within_days.trim()) rules.added_within_days = Number(f.added_within_days);
  if (f.last_played_before_days.trim()) rules.last_played_before_days = Number(f.last_played_before_days);
  if (f.never_played) rules.never_played = true;
  if (f.is_favorite === 'true') rules.is_favorite = true;
  if (f.is_favorite === 'false') rules.is_favorite = false;
  if (f.has_culture === 'true') rules.has_culture = true;
  if (f.has_culture === 'false') rules.has_culture = false;
  return rules;
}

export function DiscoverySmartPlaylistsView({
  refreshToken,
  currentTrackId,
  onPlayTrack,
  onPlayAll,
  onToggleFavorite,
  onNotify,
  onError,
}: DiscoverySmartPlaylistsViewProps) {
  const [items, setItems] = useState<SmartPlaylistSummary[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<SmartPlaylistDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadingDetail, setLoadingDetail] = useState(false);

  const [editorOpen, setEditorOpen] = useState(false);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [saving, setSaving] = useState(false);

  const loadList = useCallback(async () => {
    setLoading(true);
    try {
      const res = await discoveryApi.listSmartPlaylists();
      setItems(res.items);
      if (res.items.length > 0 && selectedId === null) {
        setSelectedId(res.items[0].id);
      }
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Erreur chargement playlists intelligentes');
    } finally {
      setLoading(false);
    }
  }, [onError, selectedId]);

  const loadDetail = useCallback(
    async (id: number) => {
      setLoadingDetail(true);
      try {
        setDetail(await discoveryApi.getSmartPlaylist(id));
      } catch (err) {
        onError(err instanceof Error ? err.message : 'Impossible de charger la playlist intelligente');
      } finally {
        setLoadingDetail(false);
      }
    },
    [onError]
  );

  useEffect(() => {
    loadList();
  }, [loadList, refreshToken]);

  useEffect(() => {
    if (selectedId !== null) {
      loadDetail(selectedId);
    } else {
      setDetail(null);
    }
  }, [selectedId, loadDetail, refreshToken]);

  const openCreate = () => {
    setForm(EMPTY_FORM);
    setEditorOpen(true);
  };

  const openEdit = (pl: SmartPlaylistSummary) => {
    setForm(rulesToForm(pl));
    setEditorOpen(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) {
      onError('Veuillez saisir un nom pour la playlist intelligente.');
      return;
    }
    setSaving(true);
    const rules = formToRules(form);
    try {
      if (form.id) {
        const updated = await discoveryApi.updateSmartPlaylist(form.id, {
          name: form.name.trim(),
          description: form.description.trim() || undefined,
          rules,
          sort_by: form.sort_by,
          sort_dir: form.sort_dir,
          limit_count: form.limit_count,
        });
        setDetail(updated);
        onNotify('success', 'Playlist intelligente mise à jour', updated.name);
      } else {
        const created = await discoveryApi.createSmartPlaylist({
          name: form.name.trim(),
          description: form.description.trim() || undefined,
          rules,
          sort_by: form.sort_by,
          sort_dir: form.sort_dir,
          limit_count: form.limit_count,
        });
        setSelectedId(created.id);
        setDetail(created);
        onNotify('success', 'Playlist intelligente créée', created.name);
      }
      setEditorOpen(false);
      loadList();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Sauvegarde impossible');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (pl: SmartPlaylistSummary) => {
    try {
      await discoveryApi.deleteSmartPlaylist(pl.id);
      onNotify('info', 'Playlist intelligente supprimée', pl.name);
      if (selectedId === pl.id) {
        setSelectedId(null);
        setDetail(null);
      }
      loadList();
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Suppression impossible');
    }
  };

  const presets = items.filter((i) => i.is_preset);
  const custom = items.filter((i) => !i.is_preset);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Playlists intelligentes
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Règles dynamiques enregistrées dans SQLite — aucune copie physique des fichiers audio.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={loadList}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Actualiser
          </button>
          <button
            type="button"
            onClick={openCreate}
            className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
          >
            <Plus className="w-3.5 h-3.5" />
            Nouvelle règle
          </button>
        </div>
      </div>

      {/* Inline builder / editor form */}
      {editorOpen && (
        <form
          onSubmit={handleSave}
          className="rounded-2xl border border-teal-500/40 bg-white dark:bg-[#131720] p-5 space-y-4"
        >
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              {form.id ? 'Modifier la playlist intelligente' : 'Créer une playlist intelligente'}
            </h3>
            <button
              type="button"
              onClick={() => setEditorOpen(false)}
              className="p-1 rounded-md text-slate-400 hover:text-slate-700 dark:hover:text-slate-200"
            >
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Nom *
              <input
                type="text"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400 sm:col-span-2">
              Description
              <input
                type="text"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-1.5 text-sm text-slate-900 dark:text-slate-100"
              />
            </label>

            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Artiste contient
              <input
                type="text"
                value={form.artist}
                onChange={(e) => setForm({ ...form, artist: e.target.value })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Album contient
              <input
                type="text"
                value={form.album}
                onChange={(e) => setForm({ ...form, album: e.target.value })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Genre local contient
              <input
                type="text"
                value={form.genre}
                onChange={(e) => setForm({ ...form, genre: e.target.value })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Style (local ou Culture)
              <input
                type="text"
                value={form.style}
                onChange={(e) => setForm({ ...form, style: e.target.value })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Ambiance / tag
              <input
                type="text"
                placeholder="instrumental, calme…"
                value={form.mood}
                onChange={(e) => setForm({ ...form, mood: e.target.value })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Dossier / chemin contient
              <input
                type="text"
                value={form.folder}
                onChange={(e) => setForm({ ...form, folder: e.target.value })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Format (flac, mp3…)
              <input
                type="text"
                value={form.file_format}
                onChange={(e) => setForm({ ...form, file_format: e.target.value })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Année min / max
              <div className="flex gap-1.5">
                <input
                  type="number"
                  placeholder="Min"
                  value={form.year_min}
                  onChange={(e) => setForm({ ...form, year_min: e.target.value })}
                  className="w-1/2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1.5 tabular-nums text-slate-900 dark:text-slate-100"
                />
                <input
                  type="number"
                  placeholder="Max"
                  value={form.year_max}
                  onChange={(e) => setForm({ ...form, year_max: e.target.value })}
                  className="w-1/2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1.5 tabular-nums text-slate-900 dark:text-slate-100"
                />
              </div>
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Durée (sec) min / max
              <div className="flex gap-1.5">
                <input
                  type="number"
                  placeholder="Min"
                  value={form.duration_min}
                  onChange={(e) => setForm({ ...form, duration_min: e.target.value })}
                  className="w-1/2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1.5 tabular-nums text-slate-900 dark:text-slate-100"
                />
                <input
                  type="number"
                  placeholder="Max"
                  value={form.duration_max}
                  onChange={(e) => setForm({ ...form, duration_max: e.target.value })}
                  className="w-1/2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1.5 tabular-nums text-slate-900 dark:text-slate-100"
                />
              </div>
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Écoutes min / max
              <div className="flex gap-1.5">
                <input
                  type="number"
                  placeholder="Min"
                  value={form.play_count_min}
                  onChange={(e) => setForm({ ...form, play_count_min: e.target.value })}
                  className="w-1/2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1.5 tabular-nums text-slate-900 dark:text-slate-100"
                />
                <input
                  type="number"
                  placeholder="Max"
                  value={form.play_count_max}
                  onChange={(e) => setForm({ ...form, play_count_max: e.target.value })}
                  className="w-1/2 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1.5 tabular-nums text-slate-900 dark:text-slate-100"
                />
              </div>
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Note minimale (1–5)
              <input
                type="number"
                min={1}
                max={5}
                value={form.rating_min}
                onChange={(e) => setForm({ ...form, rating_min: e.target.value })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 tabular-nums text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Ajouté depuis (jours)
              <input
                type="number"
                min={1}
                value={form.added_within_days}
                onChange={(e) => setForm({ ...form, added_within_days: e.target.value })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 tabular-nums text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Non écouté depuis (jours)
              <input
                type="number"
                min={1}
                value={form.last_played_before_days}
                onChange={(e) => setForm({ ...form, last_played_before_days: e.target.value })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 tabular-nums text-slate-900 dark:text-slate-100"
              />
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Favori
              <select
                value={form.is_favorite}
                onChange={(e) => setForm({ ...form, is_favorite: e.target.value as FormState['is_favorite'] })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-slate-900 dark:text-slate-100"
              >
                <option value="any">Indifférent</option>
                <option value="true">Uniquement favoris</option>
                <option value="false">Exclure les favoris</option>
              </select>
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Lien Culture
              <select
                value={form.has_culture}
                onChange={(e) => setForm({ ...form, has_culture: e.target.value as FormState['has_culture'] })}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1.5 text-slate-900 dark:text-slate-100"
              >
                <option value="any">Indifférent</option>
                <option value="true">Relié à Chansonor</option>
                <option value="false">Non relié</option>
              </select>
            </label>
            <label className="flex flex-col gap-1 text-slate-600 dark:text-slate-400">
              Tri & limite
              <div className="flex gap-1.5">
                <select
                  value={form.sort_by}
                  onChange={(e) => setForm({ ...form, sort_by: e.target.value as SmartPlaylistSortBy })}
                  className="flex-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1.5 text-slate-900 dark:text-slate-100"
                >
                  {SORT_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>{o.label}</option>
                  ))}
                </select>
                <select
                  value={form.sort_dir}
                  onChange={(e) => setForm({ ...form, sort_dir: e.target.value as 'asc' | 'desc' })}
                  className="w-20 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1.5 text-slate-900 dark:text-slate-100"
                >
                  <option value="asc">Asc</option>
                  <option value="desc">Desc</option>
                </select>
                <input
                  type="number"
                  min={1}
                  max={500}
                  value={form.limit_count}
                  onChange={(e) => setForm({ ...form, limit_count: Math.max(1, Math.min(500, Number(e.target.value) || 100)) })}
                  className="w-16 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1.5 tabular-nums text-slate-900 dark:text-slate-100"
                />
              </div>
            </label>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-slate-200 dark:border-slate-800">
            <label className="inline-flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300 cursor-pointer">
              <input
                type="checkbox"
                checked={form.never_played}
                onChange={(e) => setForm({ ...form, never_played: e.target.checked })}
                className="rounded border-slate-300 dark:border-slate-600 text-teal-600"
              />
              Titres jamais écoutés uniquement
            </label>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setEditorOpen(false)}
                className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs text-slate-600 dark:text-slate-300"
              >
                Annuler
              </button>
              <button
                type="submit"
                disabled={saving}
                className="px-4 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold disabled:opacity-50"
              >
                {saving ? 'Enregistrement…' : form.id ? 'Mettre à jour' : 'Créer'}
              </button>
            </div>
          </div>
        </form>
      )}

      {/* Split layout: list + active detail */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        <aside className="lg:col-span-4 space-y-4">
          {custom.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 px-1">
                Personnalisées ({custom.length})
              </div>
              {custom.map((pl) => (
                <button
                  key={pl.id}
                  type="button"
                  onClick={() => setSelectedId(pl.id)}
                  className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl border text-left transition-colors ${
                    selectedId === pl.id
                      ? 'border-teal-500 bg-teal-50/70 dark:bg-teal-500/10'
                      : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] hover:border-teal-400/50'
                  }`}
                >
                  <span className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                    {pl.name}
                  </span>
                  <span className="text-xs tabular-nums text-slate-500 shrink-0">
                    {pl.track_count}
                  </span>
                </button>
              ))}
            </div>
          )}

          <div className="space-y-1.5">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 px-1">
              Sélections automatiques ({presets.length})
            </div>
            {presets.map((pl) => (
              <button
                key={pl.id}
                type="button"
                onClick={() => setSelectedId(pl.id)}
                className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl border text-left transition-colors ${
                  selectedId === pl.id
                    ? 'border-teal-500 bg-teal-50/70 dark:bg-teal-500/10'
                    : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] hover:border-teal-400/50'
                }`}
              >
                <span className="flex items-center gap-2 min-w-0">
                  <Sparkles className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400 shrink-0" />
                  <span className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">
                    {pl.name}
                  </span>
                </span>
                <span className="text-xs tabular-nums text-slate-500 shrink-0">
                  {pl.track_count}
                </span>
              </button>
            ))}
          </div>
        </aside>

        <section className="lg:col-span-8">
          {loadingDetail && !detail ? (
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-10 text-center text-sm text-slate-500">
              Évaluation dynamique des règles…
            </div>
          ) : detail ? (
            <div className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] overflow-hidden">
              <div className="p-5 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-1">
                  <h3 className="text-lg font-bold text-slate-900 dark:text-slate-100">
                    {detail.name}
                  </h3>
                  {detail.description && (
                    <p className="text-xs text-slate-500 dark:text-slate-400">{detail.description}</p>
                  )}
                  <p className="text-xs text-slate-400 tabular-nums">
                    {detail.tracks.length} morceau{detail.tracks.length > 1 ? 'x' : ''} correspondant{detail.tracks.length > 1 ? 's' : ''}
                    {detail.is_preset ? ' · Sélection prédéfinie' : ' · Personnalisée'}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={detail.tracks.length === 0}
                    onClick={() => onPlayAll(detail.tracks, false, 'smart_playlist')}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-40 text-white text-xs font-semibold"
                  >
                    <Play className="w-3.5 h-3.5 fill-current" />
                    Lire
                  </button>
                  <button
                    type="button"
                    disabled={detail.tracks.length === 0}
                    onClick={() => onPlayAll(detail.tracks, true, 'smart_playlist')}
                    className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40"
                  >
                    <Shuffle className="w-3.5 h-3.5" />
                  </button>
                  {!detail.is_preset && (
                    <>
                      <button
                        type="button"
                        onClick={() => openEdit(detail)}
                        className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                        title="Modifier"
                      >
                        <Pencil className="w-3.5 h-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDelete(detail)}
                        className="p-1.5 rounded-lg border border-rose-200 dark:border-rose-900/60 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-500/10"
                        title="Supprimer"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </>
                  )}
                </div>
              </div>

              {detail.tracks.length === 0 ? (
                <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
                  Aucun titre local ne correspond encore à ces règles.
                </div>
              ) : (
                <div className="divide-y divide-slate-100 dark:divide-slate-800/70">
                  {detail.tracks.map((track) => {
                    const active = currentTrackId === track.id;
                    return (
                      <div
                        key={track.id}
                        className={`flex items-center gap-3 px-4 py-2.5 text-sm ${
                          active
                            ? 'bg-teal-50/70 dark:bg-teal-500/10'
                            : 'hover:bg-slate-50 dark:hover:bg-slate-800/40'
                        }`}
                      >
                        <button
                          type="button"
                          onClick={() => onPlayTrack(track, detail.tracks, 'smart_playlist')}
                          className="shrink-0"
                        >
                          <AlbumArtwork albumId={track.album_id} title={track.album || track.title} subtitle={track.artist} size="xs" />
                        </button>
                        <div className="min-w-0 flex-1">
                          <button
                            type="button"
                            onClick={() => onPlayTrack(track, detail.tracks, 'smart_playlist')}
                            className="block w-full text-left truncate font-medium text-slate-900 dark:text-slate-100 hover:text-teal-600 dark:hover:text-teal-400"
                          >
                            {track.title}
                          </button>
                          <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                            {track.artist || 'Artiste inconnu'}
                            {track.album ? ` · ${track.album}` : ''}
                          </p>
                        </div>
                        <span className="hidden sm:inline text-xs text-slate-400 tabular-nums">
                          {track.year || '—'}
                        </span>
                        <span className="hidden md:inline text-xs text-slate-400 tabular-nums w-16 text-right">
                          {track.play_count} écoute{track.play_count > 1 ? 's' : ''}
                        </span>
                        <span className="text-xs text-slate-400 tabular-nums w-12 text-right">
                          {formatDuration(track.duration_seconds)}
                        </span>
                        <button
                          type="button"
                          onClick={() => onToggleFavorite(track)}
                          className={`p-1.5 rounded-md ${
                            track.is_favorite ? 'text-rose-500' : 'text-slate-400 hover:text-slate-700 dark:hover:text-slate-200'
                          }`}
                        >
                          <Heart className={`w-4 h-4 ${track.is_favorite ? 'fill-current' : ''}`} />
                        </button>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          ) : (
            <div className="rounded-2xl border border-dashed border-slate-300 dark:border-slate-700 p-10 text-center text-sm text-slate-500">
              Sélectionnez une playlist intelligente à gauche.
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
