import { useCallback, useEffect, useState } from 'react';
import {
  Ban,
  Heart,
  Play,
  Radio,
  RefreshCw,
  Shuffle,
  Sparkles,
} from 'lucide-react';
import { AlbumArtwork } from '../../components/AlbumArtwork';
import { discoveryApi } from '../../services/discoveryApi';
import type { RadioFacets, RadioSession, RadioType } from '../../types/discovery';
import type { Track } from '../../types/musicotheque';
import { formatDateTime, formatDuration } from '../../utils/format';

interface DiscoveryRadiosViewProps {
  refreshToken: number;
  pendingRadio: { radioType: RadioType; seed: Record<string, unknown>; nonce: number } | null;
  currentTrackId: number | null;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onPlayAll: (tracks: Track[], shuffle: boolean, source?: string) => void;
  onToggleFavorite: (track: Track) => void;
  onNotify: (tone: 'info' | 'success' | 'warning' | 'error', title: string, detail?: string) => void;
  onError: (msg: string) => void;
}

export function DiscoveryRadiosView({
  refreshToken,
  pendingRadio,
  currentTrackId,
  onPlayTrack,
  onPlayAll,
  onToggleFavorite,
  onNotify,
  onError,
}: DiscoveryRadiosViewProps) {
  const [facets, setFacets] = useState<RadioFacets | null>(null);
  const [activeRadio, setActiveRadio] = useState<RadioSession | null>(null);
  const [recentRadios, setRecentRadios] = useState<RadioSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);

  const [radioType, setRadioType] = useState<RadioType>('smart');
  const [selectedArtistId, setSelectedArtistId] = useState<string>('');
  const [selectedStyle, setSelectedStyle] = useState<string>('');
  const [selectedDecade, setSelectedDecade] = useState<string>('');
  const [selectedMood, setSelectedMood] = useState<string>('découverte');
  const [yearMin, setYearMin] = useState<string>('1970');
  const [yearMax, setYearMax] = useState<string>('1999');
  const [limit, setLimit] = useState<number>(40);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [facetsRes, activeRes, listRes] = await Promise.all([
        discoveryApi.getRadioFacets(),
        discoveryApi.getActiveRadio(),
        discoveryApi.listRadios(8),
      ]);
      setFacets(facetsRes);
      setActiveRadio(activeRes.radio);
      setRecentRadios(listRes.items);
      if (!selectedArtistId && facetsRes.artists.length > 0) {
        setSelectedArtistId(String(facetsRes.artists[0].id));
      }
      if (!selectedStyle && facetsRes.styles.length > 0) {
        setSelectedStyle(facetsRes.styles[0].name);
      }
      if (!selectedDecade && facetsRes.decades.length > 0) {
        setSelectedDecade(String(facetsRes.decades[0].decade));
      }
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Erreur chargement radios locales');
    } finally {
      setLoading(false);
    }
  }, [onError, selectedArtistId, selectedDecade, selectedStyle]);

  useEffect(() => {
    loadAll();
  }, [loadAll, refreshToken]);

  const generateRadio = useCallback(
    async (type: RadioType, seed: Record<string, unknown>, autoPlay = false) => {
      setCreating(true);
      try {
        const created = await discoveryApi.createRadio({ radio_type: type, seed, limit });
        setActiveRadio(created);
        setRecentRadios((prev) => [created, ...prev.filter((r) => r.id !== created.id)].slice(0, 8));
        if (created.tracks.length === 0) {
          onNotify('warning', 'Aucun titre correspondant', 'Essayez un autre critère ou vérifiez vos métadonnées locales.');
        } else {
          onNotify('success', created.name, `${created.tracks.length} pistes programmées localement.`);
          if (autoPlay) {
            onPlayAll(created.tracks, false, 'radio');
          }
        }
      } catch (err) {
        onError(err instanceof Error ? err.message : 'Création radio impossible');
      } finally {
        setCreating(false);
      }
    },
    [limit, onError, onNotify, onPlayAll]
  );

  // Triggered when clicking a decade/style/mood shortcut from DiscoveryHomeView
  useEffect(() => {
    if (!pendingRadio) return;
    setRadioType(pendingRadio.radioType);
    generateRadio(pendingRadio.radioType, pendingRadio.seed, false);
  }, [pendingRadio, generateRadio]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    let seed: Record<string, unknown> = {};
    if (radioType === 'artist') {
      if (!selectedArtistId) {
        onError('Sélectionnez un artiste local.');
        return;
      }
      seed = { artist_id: Number(selectedArtistId) };
    } else if (radioType === 'style') {
      if (!selectedStyle) {
        onError('Sélectionnez un style ou genre.');
        return;
      }
      seed = { style: selectedStyle };
    } else if (radioType === 'decade') {
      seed = { decade: Number(selectedDecade || 1980) };
    } else if (radioType === 'period') {
      seed = { year_min: Number(yearMin || 1950), year_max: Number(yearMax || 2025) };
    } else if (radioType === 'mood') {
      seed = { mood: selectedMood };
    }
    generateRadio(radioType, seed, false);
  };

  const handleExclude = async (track: Track) => {
    if (!activeRadio) return;
    try {
      const updated = await discoveryApi.excludeFromRadio(activeRadio.id, track.id);
      setActiveRadio(updated);
      onNotify('info', 'Titre exclu des radios', track.title);
    } catch (err) {
      onError(err instanceof Error ? err.message : 'Impossible d’exclure ce titre');
    }
  };

  const TYPE_OPTIONS: Array<{ id: RadioType; label: string }> = [
    { id: 'smart', label: 'Aléatoire intelligente' },
    { id: 'artist', label: 'Artiste' },
    { id: 'style', label: 'Style / Genre' },
    { id: 'decade', label: 'Décennie' },
    { id: 'period', label: 'Période libre' },
    { id: 'mood', label: 'Ambiance' },
  ];

  return (
    <div className="space-y-6">
      {/* Creator form */}
      <form
        onSubmit={handleSubmit}
        className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] p-5 space-y-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
              Générer une radio locale
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Mélange anti-répétition enrichi par les liens du catalogue Culture. Les titres exclus ne réapparaissent plus.
            </p>
          </div>
          <button
            type="button"
            onClick={loadAll}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
            Rafraîchir
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {TYPE_OPTIONS.map((opt) => (
            <button
              key={opt.id}
              type="button"
              onClick={() => setRadioType(opt.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                radioType === opt.id
                  ? 'bg-teal-600 text-white border-teal-600'
                  : 'border-slate-200 dark:border-slate-700 text-slate-700 dark:text-slate-300 hover:border-teal-400'
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-end gap-3">
          {radioType === 'artist' && (
            <label className="flex flex-col gap-1 text-xs text-slate-600 dark:text-slate-400 min-w-[220px]">
              Artiste local
              <select
                value={selectedArtistId}
                onChange={(e) => setSelectedArtistId(e.target.value)}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm text-slate-900 dark:text-slate-100"
              >
                {facets?.artists.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.track_count})
                  </option>
                ))}
              </select>
            </label>
          )}

          {radioType === 'style' && (
            <label className="flex flex-col gap-1 text-xs text-slate-600 dark:text-slate-400 min-w-[220px]">
              Style ou genre
              <select
                value={selectedStyle}
                onChange={(e) => setSelectedStyle(e.target.value)}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm text-slate-900 dark:text-slate-100"
              >
                {facets?.styles.map((s) => (
                  <option key={s.name} value={s.name}>
                    {s.name} ({s.track_count})
                  </option>
                ))}
              </select>
            </label>
          )}

          {radioType === 'decade' && (
            <label className="flex flex-col gap-1 text-xs text-slate-600 dark:text-slate-400 min-w-[180px]">
              Décennie
              <select
                value={selectedDecade}
                onChange={(e) => setSelectedDecade(e.target.value)}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm text-slate-900 dark:text-slate-100"
              >
                {facets?.decades.map((d) => (
                  <option key={d.decade} value={d.decade}>
                    {d.label} ({d.track_count})
                  </option>
                ))}
              </select>
            </label>
          )}

          {radioType === 'period' && (
            <>
              <label className="flex flex-col gap-1 text-xs text-slate-600 dark:text-slate-400 w-28">
                Année début
                <input
                  type="number"
                  min={1900}
                  max={2035}
                  value={yearMin}
                  onChange={(e) => setYearMin(e.target.value)}
                  className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm tabular-nums text-slate-900 dark:text-slate-100"
                />
              </label>
              <label className="flex flex-col gap-1 text-xs text-slate-600 dark:text-slate-400 w-28">
                Année fin
                <input
                  type="number"
                  min={1900}
                  max={2035}
                  value={yearMax}
                  onChange={(e) => setYearMax(e.target.value)}
                  className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm tabular-nums text-slate-900 dark:text-slate-100"
                />
              </label>
            </>
          )}

          {radioType === 'mood' && (
            <label className="flex flex-col gap-1 text-xs text-slate-600 dark:text-slate-400 min-w-[220px]">
              Ambiance (métadonnées réelles uniquement)
              <select
                value={selectedMood}
                onChange={(e) => setSelectedMood(e.target.value)}
                className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm capitalize text-slate-900 dark:text-slate-100"
              >
                {facets?.moods.map((m) => (
                  <option key={m.name} value={m.name}>
                    {m.name} ({m.track_count})
                  </option>
                ))}
              </select>
            </label>
          )}

          <label className="flex flex-col gap-1 text-xs text-slate-600 dark:text-slate-400 w-24">
            Titres max
            <input
              type="number"
              min={1}
              max={120}
              value={limit}
              onChange={(e) => setLimit(Math.max(1, Math.min(120, Number(e.target.value) || 40)))}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-sm tabular-nums text-slate-900 dark:text-slate-100"
            />
          </label>

          <button
            type="submit"
            disabled={creating}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-50 text-white text-sm font-semibold transition-colors"
          >
            {creating ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Radio className="w-4 h-4" />}
            Générer la radio
          </button>
        </div>
      </form>

      {/* Active radio panel */}
      {activeRadio ? (
        <section className="rounded-2xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] overflow-hidden">
          <div className="p-5 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1.5 min-w-0">
              <div className="flex items-center gap-2">
                <Radio className="w-5 h-5 text-teal-600 dark:text-teal-400 shrink-0" />
                <h3 className="text-lg font-bold text-slate-900 dark:text-slate-100 truncate">
                  {activeRadio.name}
                </h3>
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                {activeRadio.tracks.length} piste{activeRadio.tracks.length > 1 ? 's' : ''} · mise à jour {formatDateTime(activeRadio.updated_at)}
              </p>
              {activeRadio.explanation && activeRadio.explanation.length > 0 && (
                <div className="flex flex-wrap gap-1.5 pt-1">
                  {activeRadio.explanation.map((line, i) => (
                    <span
                      key={i}
                      className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-teal-50 dark:bg-teal-500/10 text-[11px] font-medium text-teal-700 dark:text-teal-300"
                    >
                      <Sparkles className="w-3 h-3" />
                      {line}
                    </span>
                  ))}
                </div>
              )}
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={activeRadio.tracks.length === 0}
                onClick={() => onPlayAll(activeRadio.tracks, false, 'radio')}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-40 text-white text-xs font-semibold"
              >
                <Play className="w-3.5 h-3.5 fill-current" />
                Écouter
              </button>
              <button
                type="button"
                disabled={activeRadio.tracks.length === 0}
                onClick={() => onPlayAll(activeRadio.tracks, true, 'radio')}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40"
              >
                <Shuffle className="w-3.5 h-3.5" />
                Aléatoire
              </button>
            </div>
          </div>

          {activeRadio.tracks.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-500 dark:text-slate-400">
              Cette radio ne contient aucun titre éligible pour le moment.
            </div>
          ) : (
            <div className="divide-y divide-slate-100 dark:divide-slate-800/70">
              {activeRadio.tracks.map((track, idx) => {
                const isCurrent = currentTrackId === track.id;
                return (
                  <div
                    key={track.id}
                    className={`flex items-center gap-3 px-4 py-2.5 text-sm transition-colors ${
                      isCurrent
                        ? 'bg-teal-50/70 dark:bg-teal-500/10'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-800/40'
                    }`}
                  >
                    <span className="w-6 text-right text-xs text-slate-400 tabular-nums shrink-0">
                      {idx + 1}
                    </span>
                    <button
                      type="button"
                      onClick={() => onPlayTrack(track, activeRadio.tracks, 'radio')}
                      className="shrink-0"
                    >
                      <AlbumArtwork albumId={track.album_id} title={track.album || track.title} subtitle={track.artist} size="xs" />
                    </button>
                    <div className="min-w-0 flex-1">
                      <button
                        type="button"
                        onClick={() => onPlayTrack(track, activeRadio.tracks, 'radio')}
                        className="block w-full text-left truncate font-medium text-slate-900 dark:text-slate-100 hover:text-teal-600 dark:hover:text-teal-400"
                      >
                        {track.title}
                      </button>
                      <p className="truncate text-xs text-slate-500 dark:text-slate-400">
                        {track.artist || 'Artiste inconnu'}
                        {track.album ? ` · ${track.album}` : ''}
                      </p>
                    </div>
                    <span className="hidden sm:inline text-xs text-slate-400 tabular-nums shrink-0">
                      {track.year || '—'}
                    </span>
                    <span className="text-xs text-slate-400 tabular-nums shrink-0 w-12 text-right">
                      {formatDuration(track.duration_seconds)}
                    </span>
                    <button
                      type="button"
                      onClick={() => onToggleFavorite(track)}
                      className={`p-1.5 rounded-md ${
                        track.is_favorite ? 'text-rose-500' : 'text-slate-400 hover:text-slate-700 dark:hover:text-slate-200'
                      }`}
                      title="Favori"
                    >
                      <Heart className={`w-4 h-4 ${track.is_favorite ? 'fill-current' : ''}`} />
                    </button>
                    <button
                      type="button"
                      onClick={() => handleExclude(track)}
                      className="p-1.5 rounded-md text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-500/10"
                      title="Exclure définitivement des radios"
                    >
                      <Ban className="w-4 h-4" />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      ) : (
        <div className="rounded-xl border border-dashed border-slate-300 dark:border-slate-700 p-8 text-center text-sm text-slate-500 dark:text-slate-400">
          Aucune radio active. Choisissez un mode ci-dessus pour démarrer une session locale.
        </div>
      )}

      {/* Recent radio sessions */}
      {recentRadios.length > 0 && (
        <section className="space-y-3">
          <h3 className="text-sm font-semibold text-slate-800 dark:text-slate-200">
            Radios récentes
          </h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {recentRadios.map((r) => (
              <button
                key={r.id}
                type="button"
                onClick={() => setActiveRadio(r)}
                className={`text-left rounded-xl border p-3 transition-colors ${
                  activeRadio?.id === r.id
                    ? 'border-teal-500 bg-teal-50/50 dark:bg-teal-500/10'
                    : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-[#131720] hover:border-teal-400/50'
                }`}
              >
                <div className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                  {r.name}
                </div>
                <div className="mt-1 text-xs text-slate-500 dark:text-slate-400 tabular-nums">
                  {r.tracks.length} pistes · {r.radio_type}
                </div>
              </button>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
