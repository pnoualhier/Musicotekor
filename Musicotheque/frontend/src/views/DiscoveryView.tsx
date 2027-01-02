import { tr } from '../i18n';
import { useCallback, useState } from 'react';
import {
  BarChart3,
  Compass,
  Gamepad2,
  History,
  ListFilter,
  Radio,
  Sparkles,
} from 'lucide-react';
import type { DiscoveryTab, RadioType } from '../types/discovery';
import type { Track } from '../types/musicotheque';
import { DiscoveryGamesView } from './discovery/DiscoveryGamesView';
import { DiscoveryHistoryView } from './discovery/DiscoveryHistoryView';
import { DiscoveryHomeView } from './discovery/DiscoveryHomeView';
import { DiscoveryRadiosView } from './discovery/DiscoveryRadiosView';
import { DiscoveryRecommendationsView } from './discovery/DiscoveryRecommendationsView';
import { DiscoverySmartPlaylistsView } from './discovery/DiscoverySmartPlaylistsView';
import { DiscoveryStatsView } from './discovery/DiscoveryStatsView';

interface DiscoveryViewProps {
  refreshToken: number;
  listenToken: number;
  currentTrackId: number | null;
  onPlayTrack: (track: Track, context: Track[], source?: string) => void;
  onPlayAll: (tracks: Track[], shuffle: boolean, source?: string) => void;
  onAddToQueue: (track: Track) => void;
  onToggleFavorite: (track: Track) => void;
  onOpenPlaylistPicker: (track: Track) => void;
  onOpenLocalArtist: (artistId: number) => void;
  onOpenLocalAlbum: (albumId: number) => void;
  onOpenCultureArtist: (artistId: number) => void;
  onOpenCultureSong: (songId: number) => void;
  onNotify: (tone: 'info' | 'success' | 'warning' | 'error', title: string, detail?: string) => void;
  onError: (msg: string) => void;
}

const TABS: Array<{ id: DiscoveryTab; label: string; icon: typeof Compass }> = [
  { id: 'home', label: tr('Accueil'), icon: Compass },
  { id: 'radios', label: tr('Radios'), icon: Radio },
  { id: 'smart_playlists', label: tr('Playlists intelligentes'), icon: ListFilter },
  { id: 'recommendations', label: tr('Recommandations'), icon: Sparkles },
  { id: 'stats', label: tr('Statistiques'), icon: BarChart3 },
  { id: 'history', label: tr('Historique'), icon: History },
  { id: 'games', label: tr('Jeux musicaux'), icon: Gamepad2 },
];

export function DiscoveryView({
  refreshToken,
  listenToken,
  currentTrackId,
  onPlayTrack,
  onPlayAll,
  onAddToQueue,
  onToggleFavorite,
  onOpenPlaylistPicker,
  onOpenLocalArtist,
  onOpenLocalAlbum,
  onOpenCultureArtist,
  onOpenCultureSong,
  onNotify,
  onError,
}: DiscoveryViewProps) {
  const [tab, setTab] = useState<DiscoveryTab>('home');
  const [pendingRadio, setPendingRadio] = useState<{
    radioType: RadioType;
    seed: Record<string, unknown>;
    nonce: number;
  } | null>(null);

  const handleLaunchRadio = useCallback((radioType: RadioType, seed: Record<string, unknown>) => {
    setPendingRadio({ radioType, seed, nonce: Date.now() });
    setTab('radios');
  }, []);

  return (
    <div className="space-y-5">
      <div className="border-b border-slate-200 dark:border-slate-800 pb-3">
        <nav className="flex flex-wrap items-center gap-1" aria-label={tr('Sections Discovery')}>
          {TABS.map((t) => {
            const Icon = t.icon;
            const active = tab === t.id;
            return (
              <button
                key={t.id}
                type="button"
                onClick={() => setTab(t.id)}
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
      </div>

      {tab === 'home' && (
        <DiscoveryHomeView
          refreshToken={refreshToken}
          currentTrackId={currentTrackId}
          onPlayTrack={onPlayTrack}
          onPlayAll={onPlayAll}
          onToggleFavorite={onToggleFavorite}
          onNavigateTab={setTab}
          onLaunchRadio={handleLaunchRadio}
          onOpenLocalArtist={onOpenLocalArtist}
          onOpenLocalAlbum={onOpenLocalAlbum}
          onOpenCultureArtist={onOpenCultureArtist}
          onOpenCultureSong={onOpenCultureSong}
          onError={onError}
        />
      )}

      {tab === 'radios' && (
        <DiscoveryRadiosView
          refreshToken={refreshToken}
          pendingRadio={pendingRadio}
          currentTrackId={currentTrackId}
          onPlayTrack={onPlayTrack}
          onPlayAll={onPlayAll}
          onToggleFavorite={onToggleFavorite}
          onNotify={onNotify}
          onError={onError}
        />
      )}

      {tab === 'smart_playlists' && (
        <DiscoverySmartPlaylistsView
          refreshToken={refreshToken}
          listenToken={listenToken}
          currentTrackId={currentTrackId}
          onPlayTrack={onPlayTrack}
          onPlayAll={onPlayAll}
          onToggleFavorite={onToggleFavorite}
          onNotify={onNotify}
          onError={onError}
        />
      )}

      {tab === 'recommendations' && (
        <DiscoveryRecommendationsView
          refreshToken={refreshToken}
          currentTrackId={currentTrackId}
          onPlayTrack={onPlayTrack}
          onAddToQueue={onAddToQueue}
          onToggleFavorite={onToggleFavorite}
          onOpenPlaylistPicker={onOpenPlaylistPicker}
          onOpenCultureArtist={onOpenCultureArtist}
          onError={onError}
        />
      )}

      {tab === 'stats' && (
        <DiscoveryStatsView
          refreshToken={refreshToken}
          listenToken={listenToken}
          onOpenLocalArtist={onOpenLocalArtist}
          onOpenLocalAlbum={onOpenLocalAlbum}
          onError={onError}
        />
      )}

      {tab === 'history' && (
        <DiscoveryHistoryView
          refreshToken={refreshToken}
          listenToken={listenToken}
          onPlayTrack={onPlayTrack}
          onNotify={onNotify}
          onError={onError}
        />
      )}

      {tab === 'games' && <DiscoveryGamesView onNotify={onNotify} onError={onError} />}
    </div>
  );
}
