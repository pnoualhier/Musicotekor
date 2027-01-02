import { isPhone } from '../utils/phone';
import { tr } from '../i18n';
import { useCallback, useEffect, useState } from 'react';
import {
  BookMarked,
  Clock,
  Compass,
  Disc3,
  FolderHeart,
  GitCompare,
  Home,
  Image as ImageIcon,
  Layers,
  Mic2,
  Music2,
} from 'lucide-react';
import { cultureApi } from '../services/cultureApi';
import type { CultureStats, CultureTab } from '../types/culture';
import type { Track } from '../types/musicotheque';
import { CultureAlbumsView } from './culture/CultureAlbumsView';
import { CultureArtistsView } from './culture/CultureArtistsView';
import {
  CultureCollectionsView,
  CultureEncyclopediaView,
  CultureGlossaryView,
  CulturePathsView,
  CultureTimelineView,
} from './culture/CultureExploreViews';
import { CultureHomeView } from './culture/CultureHomeView';
import { CultureMatchesView } from './culture/CultureMatchesView';
import { CultureSongsView } from './culture/CultureSongsView';

export interface CultureDeepLink {
  tab: CultureTab;
  artistId?: number | null;
  albumId?: number | null;
  songId?: number | null;
  articleId?: number | null;
  nonce: number;
}

interface CultureViewProps {
  deepLink: CultureDeepLink | null;
  refreshToken: number;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onPlayAll: (tracks: Track[], shuffle: boolean, source?: string) => void;
  onAddToQueue: (track: Track) => void;
  onToggleFavorite: (track: Track) => void;
  onOpenPlaylistPicker: (track: Track) => void;
  onSearchInLibrary: (query: string) => void;
  onNotify: (tone: 'info' | 'success' | 'warning' | 'error', title: string, detail?: string) => void;
  onError: (msg: string) => void;
}

const EXTERNAL_IMG_KEY = 'musicotheque-culture-allow-images';

const TABS: Array<{ id: CultureTab; label: string; icon: typeof Home }> = [
  { id: 'overview', label: tr('Accueil'), icon: Home },
  { id: 'artists', label: tr('Artistes'), icon: Mic2 },
  { id: 'albums', label: tr('Albums'), icon: Disc3 },
  { id: 'songs', label: tr('Chansons'), icon: Music2 },
  { id: 'timeline', label: tr('Chronologie'), icon: Clock },
  { id: 'encyclopedia', label: tr('Encyclopédie'), icon: BookMarked },
  { id: 'glossary', label: tr('Glossaire'), icon: Layers },
  { id: 'paths', label: tr('Parcours'), icon: Compass },
  { id: 'collections', label: tr('Collections'), icon: FolderHeart },
  { id: 'matches', label: tr('Correspondances'), icon: GitCompare },
];

export function CultureView({
  deepLink,
  refreshToken,
  onPlayTrack,
  onPlayAll,
  onAddToQueue,
  onToggleFavorite,
  onOpenPlaylistPicker,
  onSearchInLibrary,
  onNotify,
  onError,
}: CultureViewProps) {
  const [tab, setTab] = useState<CultureTab>('overview');
  const [selectedArtistId, setSelectedArtistId] = useState<number | null>(null);
  const [selectedAlbumId, setSelectedAlbumId] = useState<number | null>(null);
  const [selectedSongId, setSelectedSongId] = useState<number | null>(null);
  const [selectedArticleId, setSelectedArticleId] = useState<number | null>(null);
  const [songsAnalyzedPreset, setSongsAnalyzedPreset] = useState(false);
  const [songsLocalPreset, setSongsLocalPreset] = useState(false);

  const [stats, setStats] = useState<CultureStats | null>(null);
  const [loadingStats, setLoadingStats] = useState(true);
  const [importing, setImporting] = useState(false);
  const [matching, setMatching] = useState(false);
  const [cultureRefresh, setCultureRefresh] = useState(0);

  const [allowExternalImages, setAllowExternalImages] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    return window.localStorage.getItem(EXTERNAL_IMG_KEY) === 'true';
  });

  useEffect(() => {
    window.localStorage.setItem(EXTERNAL_IMG_KEY, allowExternalImages ? 'true' : 'false');
  }, [allowExternalImages]);

  // Apply deep links coming from GlobalSearchBar
  useEffect(() => {
    if (!deepLink) return;
    setTab(deepLink.tab);
    setSelectedArtistId(deepLink.artistId ?? null);
    setSelectedAlbumId(deepLink.albumId ?? null);
    setSelectedSongId(deepLink.songId ?? null);
    setSelectedArticleId(deepLink.articleId ?? null);
  }, [deepLink]);

  const loadStats = useCallback(async () => {
    setLoadingStats(true);
    try {
      const res = await cultureApi.getStats();
      setStats(res);
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Erreur chargement statistiques Culture'));
    } finally {
      setLoadingStats(false);
    }
  }, [onError]);

  useEffect(() => {
    loadStats();
  }, [loadStats, refreshToken, cultureRefresh]);

  const bump = useCallback(() => setCultureRefresh((n) => n + 1), []);

  const handleImport = useCallback(async () => {
    setImporting(true);
    try {
      const res = await cultureApi.runImport(true);
      const t = res.import.totals;
      onNotify(
        'success',
        tr('Catalogue Chansonor importé'),
        tr('{inserted} ajouté(s) · {updated} mis à jour · {unchanged} inchangé(s)', { inserted: t.inserted, updated: t.updated, unchanged: t.unchanged })
      );
      bump();
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Import Chansonor impossible'));
    } finally {
      setImporting(false);
    }
  }, [bump, onError, onNotify]);

  const handleRunMatching = useCallback(async () => {
    setMatching(true);
    try {
      const res = await cultureApi.runMatching();
      onNotify(
        'success',
        tr('Correspondances actualisées'),
        tr('{v} certaine(s) · {v2} probable(s) · {v3} ambiguë(s)', { v: res.track_certain ?? res.certain ?? 0, v2: res.track_probable ?? res.probable ?? 0, v3: res.track_ambiguous ?? res.ambiguous ?? 0 })
      );
      bump();
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Erreur rapprochement bibliothèque'));
    } finally {
      setMatching(false);
    }
  }, [bump, onError, onNotify]);

  const openArtist = useCallback((id: number) => {
    setSelectedArtistId(id);
    setTab('artists');
  }, []);

  const openAlbum = useCallback((id: number) => {
    setSelectedAlbumId(id);
    setTab('albums');
  }, []);

  const openSong = useCallback((id: number) => {
    setSelectedSongId(id);
    setTab('songs');
  }, []);

  const openArticle = useCallback((id: number) => {
    setSelectedArticleId(id);
    setTab('encyclopedia');
  }, []);

  const combinedRefresh = refreshToken + cultureRefresh;

  return (
    <div className="space-y-5">
      {/* Header + Sub-navigation */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 dark:border-slate-800 pb-3">
        <nav className="flex flex-wrap items-center gap-1" aria-label={tr('Sections Culture')}>
          {TABS.filter((t) => !isPhone || t.id !== 'matches').map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => {
                  setTab(t.id);
                  if (t.id !== 'artists') setSelectedArtistId(null);
                  if (t.id !== 'albums') setSelectedAlbumId(null);
                  if (t.id !== 'songs') setSelectedSongId(null);
                  if (t.id !== 'encyclopedia') setSelectedArticleId(null);
                }}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium transition-colors whitespace-nowrap ${
                  active
                    ? 'bg-teal-50 dark:bg-teal-500/15 text-teal-700 dark:text-teal-300'
                    : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/70 hover:text-slate-900 dark:hover:text-slate-100'
                }`}
              >
                <Icon className="w-3.5 h-3.5 shrink-0" />
                {t.label}
              </button>
            );
          })}
        </nav>

        <label
          className="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400 cursor-pointer select-none whitespace-nowrap"
          title={tr('Mode hors ligne par défaut : activez uniquement si vous souhaitez charger les portraits Wikimedia sous licence libre.')}
        >
          <input
            type="checkbox"
            checked={allowExternalImages}
            onChange={(e) => setAllowExternalImages(e.target.checked)}
            className="rounded border-slate-300 dark:border-slate-600 text-teal-600 focus:ring-teal-500"
          />
          <ImageIcon className="w-3.5 h-3.5" />{tr('Portraits Wikimedia (en ligne)')}</label>
      </div>

      {tab === 'overview' && (
        <CultureHomeView
          stats={stats}
          loading={loadingStats}
          importing={importing}
          matching={matching}
          onImport={handleImport}
          onRunMatching={handleRunMatching}
          onNavigateTab={(nextTab, preset) => {
            if (nextTab === 'songs') {
              setSongsAnalyzedPreset(Boolean(preset?.analyzedOnly));
              setSongsLocalPreset(Boolean(preset?.localOnly));
              setSelectedSongId(null);
            }
            setTab(nextTab);
          }}
        />
      )}

      {tab === 'artists' && (
        <CultureArtistsView
          regions={stats?.regions ?? []}
          styles={stats?.styles ?? []}
          selectedArtistId={selectedArtistId}
          onSelectArtist={setSelectedArtistId}
          onOpenAlbum={openAlbum}
          onOpenSong={openSong}
          onOpenArticle={openArticle}
          allowExternalImages={allowExternalImages}
          onPlayTrack={onPlayTrack}
          onPlayAll={onPlayAll}
          onAddToQueue={onAddToQueue}
          onToggleFavorite={onToggleFavorite}
          onOpenPlaylistPicker={onOpenPlaylistPicker}
          onError={onError}
          refreshToken={combinedRefresh}
        />
      )}

      {tab === 'albums' && (
        <CultureAlbumsView
          selectedAlbumId={selectedAlbumId}
          onSelectAlbum={setSelectedAlbumId}
          onOpenArtist={openArtist}
          onOpenSong={openSong}
          allowExternalImages={allowExternalImages}
          onPlayTrack={onPlayTrack}
          onPlayAll={onPlayAll}
          onError={onError}
          refreshToken={combinedRefresh}
        />
      )}

      {tab === 'songs' && (
        <CultureSongsView
          styles={stats?.styles ?? []}
          selectedSongId={selectedSongId}
          onSelectSong={setSelectedSongId}
          onOpenArtist={openArtist}
          onOpenAlbum={openAlbum}
          onOpenArticle={openArticle}
          initialAnalyzedOnly={songsAnalyzedPreset}
          initialLocalOnly={songsLocalPreset}
          allowExternalImages={allowExternalImages}
          onPlayTrack={onPlayTrack}
          onAddToQueue={onAddToQueue}
          onToggleFavorite={onToggleFavorite}
          onOpenPlaylistPicker={onOpenPlaylistPicker}
          onSearchInLibrary={onSearchInLibrary}
          onNotify={onNotify}
          onError={onError}
          refreshToken={combinedRefresh}
        />
      )}

      {tab === 'timeline' && (
        <CultureTimelineView allowExternalImages={allowExternalImages} onError={onError} />
      )}

      {tab === 'encyclopedia' && (
        <CultureEncyclopediaView
          selectedArticleId={selectedArticleId}
          onSelectArticle={setSelectedArticleId}
          onOpenArtist={openArtist}
          onOpenAlbum={openAlbum}
          onOpenSong={openSong}
          onError={onError}
        />
      )}

      {tab === 'glossary' && <CultureGlossaryView onError={onError} />}

      {tab === 'paths' && <CulturePathsView onError={onError} />}

      {tab === 'collections' && <CultureCollectionsView onError={onError} />}

      {tab === 'matches' && (
        <CultureMatchesView
          stats={stats}
          importing={importing}
          matching={matching}
          onImport={handleImport}
          onRunMatching={handleRunMatching}
          onOpenSong={openSong}
          onChanged={bump}
          onNotify={onNotify}
          onError={onError}
          refreshToken={combinedRefresh}
        />
      )}
    </div>
  );
}
