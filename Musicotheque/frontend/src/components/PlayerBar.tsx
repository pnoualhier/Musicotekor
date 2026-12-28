import { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  Heart,
  ListMusic,
  Pause,
  Play,
  Repeat,
  Repeat1,
  Shuffle,
  SkipBack,
  SkipForward,
  Square,
  Volume2,
  VolumeX,
} from 'lucide-react';
import type { PlayerStatus, RepeatMode, Track } from '../types/musicotheque';
import { formatDuration } from '../utils/format';
import { AlbumArtwork } from './AlbumArtwork';

interface PlayerBarProps {
  status: PlayerStatus | null;
  queueOpen: boolean;
  onToggleQueue: () => void;
  onPlayPause: () => void;
  onStop: () => void;
  onNext: () => void;
  onPrevious: () => void;
  onSeek: (positionSeconds: number) => void;
  onVolumeChange: (volume: number) => void;
  onToggleShuffle: () => void;
  onCycleRepeat: (nextMode: RepeatMode) => void;
  onToggleFavorite: (track: Track) => void;
}

export function PlayerBar({
  status,
  queueOpen,
  onToggleQueue,
  onPlayPause,
  onStop,
  onNext,
  onPrevious,
  onSeek,
  onVolumeChange,
  onToggleShuffle,
  onCycleRepeat,
  onToggleFavorite,
}: PlayerBarProps) {
  const track = status?.current_track ?? null;
  const isPlaying = status?.state === 'playing';
  const duration = status?.duration_seconds ?? track?.duration_seconds ?? 0;
  const [displayPos, setDisplayPos] = useState(status?.position_seconds ?? 0);
  const [draggingPos, setDraggingPos] = useState<number | null>(null);
  const lastVolumeRef = useRef<number>(status?.volume && status.volume > 0 ? status.volume : 80);

  useEffect(() => {
    setDisplayPos(status?.position_seconds ?? 0);
  }, [status?.position_seconds, status?.current_track?.id, status?.state]);

  useEffect(() => {
    if (!isPlaying) return;
    const interval = window.setInterval(() => {
      setDisplayPos((prev) => {
        const next = prev + 0.5;
        return duration > 0 ? Math.min(next, duration) : next;
      });
    }, 500);
    return () => window.clearInterval(interval);
  }, [isPlaying, duration]);

  useEffect(() => {
    if (status?.volume && status.volume > 0) {
      lastVolumeRef.current = status.volume;
    }
  }, [status?.volume]);

  const effectivePos = draggingPos !== null ? draggingPos : displayPos;
  const progressPct = duration > 0 ? Math.min(100, (effectivePos / duration) * 100) : 0;
  const volume = status?.volume ?? 80;
  const repeatMode: RepeatMode = status?.repeat_mode ?? 'off';

  const nextRepeatMode = (): RepeatMode => {
    if (repeatMode === 'off') return 'all';
    if (repeatMode === 'all') return 'one';
    return 'off';
  };

  return (
    <footer className="shrink-0 border-t border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#0F1218] px-4 py-2.5 z-30">
      {status?.last_error && (
        <div className="mb-2 flex items-center gap-2 rounded-md border border-rose-200 dark:border-rose-900/60 bg-rose-50 dark:bg-rose-500/10 px-3 py-1.5 text-xs text-rose-700 dark:text-rose-300">
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
          <span className="truncate">{status.last_error}</span>
        </div>
      )}

      <div className="grid grid-cols-[minmax(0,1fr)_auto] md:grid-cols-[minmax(200px,1fr)_minmax(300px,1.5fr)_minmax(180px,1fr)] items-center gap-4">
        {/* Track summary */}
        <div className="flex items-center gap-3 min-w-0">
          <AlbumArtwork
            albumId={track?.album_id}
            title={track?.album || track?.title}
            subtitle={track?.artist}
            size="sm"
          />
          <div className="min-w-0 flex-1">
            {track ? (
              <>
                <p className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                  {track.title}
                </p>
                <p className="text-xs text-slate-500 dark:text-slate-400 truncate">
                  {track.artist || 'Artiste inconnu'}
                  {track.album ? ` · ${track.album}` : ''}
                </p>
              </>
            ) : (
              <>
                <p className="text-sm font-medium text-slate-500 dark:text-slate-400 truncate">
                  Aucune lecture en cours
                </p>
                <p className="text-xs text-slate-400 dark:text-slate-500 truncate">
                  {status?.engine.display_name || 'Lecteur prêt'}
                </p>
              </>
            )}
          </div>
          {track && (
            <button
              type="button"
              onClick={() => onToggleFavorite(track)}
              aria-label={track.is_favorite ? 'Retirer des favoris' : 'Ajouter aux favoris'}
              className={`p-1.5 rounded-md transition-colors hidden sm:inline-flex ${
                track.is_favorite
                  ? 'text-rose-500'
                  : 'text-slate-400 hover:text-rose-500'
              }`}
            >
              <Heart className={`w-4 h-4 ${track.is_favorite ? 'fill-current' : ''}`} />
            </button>
          )}
        </div>

        {/* Transport & Progress */}
        <div className="flex flex-col items-center gap-1.5">
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={onToggleShuffle}
              aria-label="Lecture aléatoire"
              aria-pressed={Boolean(status?.shuffle)}
              className={`p-1.5 rounded-md transition-colors hidden sm:inline-flex ${
                status?.shuffle
                  ? 'text-teal-600 dark:text-teal-400 bg-teal-50 dark:bg-teal-500/15'
                  : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
              }`}
            >
              <Shuffle className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={onPrevious}
              disabled={!track && (status?.queue_length ?? 0) === 0}
              aria-label="Précédent"
              className="p-1.5 rounded-md text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35 transition-colors"
            >
              <SkipBack className="w-4 h-4 fill-current" />
            </button>
            <button
              type="button"
              onClick={onPlayPause}
              disabled={!track && (status?.queue_length ?? 0) === 0}
              aria-label={isPlaying ? 'Pause' : 'Lecture'}
              className="w-9 h-9 rounded-full bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 flex items-center justify-center transition-colors disabled:opacity-35"
            >
              {isPlaying ? (
                <Pause className="w-4 h-4 fill-current" />
              ) : (
                <Play className="w-4 h-4 fill-current ml-0.5" />
              )}
            </button>
            <button
              type="button"
              onClick={onStop}
              disabled={!track && status?.state === 'stopped'}
              aria-label="Arrêt"
              className="p-1.5 rounded-md text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100 disabled:opacity-35 transition-colors hidden sm:inline-flex"
            >
              <Square className="w-3.5 h-3.5 fill-current" />
            </button>
            <button
              type="button"
              onClick={onNext}
              disabled={!track && (status?.queue_length ?? 0) === 0}
              aria-label="Suivant"
              className="p-1.5 rounded-md text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35 transition-colors"
            >
              <SkipForward className="w-4 h-4 fill-current" />
            </button>
            <button
              type="button"
              onClick={() => onCycleRepeat(nextRepeatMode())}
              aria-label={`Répétition : ${repeatMode}`}
              title={`Répétition : ${repeatMode === 'off' ? 'désactivée' : repeatMode === 'one' ? 'morceau' : 'liste'}`}
              className={`p-1.5 rounded-md transition-colors hidden sm:inline-flex ${
                repeatMode !== 'off'
                  ? 'text-teal-600 dark:text-teal-400 bg-teal-50 dark:bg-teal-500/15'
                  : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
              }`}
            >
              {repeatMode === 'one' ? <Repeat1 className="w-4 h-4" /> : <Repeat className="w-4 h-4" />}
            </button>
          </div>

          <div className="hidden md:flex items-center gap-2.5 w-full max-w-lg">
            <span className="text-[11px] font-mono-tabular text-slate-500 dark:text-slate-400 w-10 text-right">
              {formatDuration(effectivePos)}
            </span>
            <input
              type="range"
              min={0}
              max={duration > 0 ? duration : 1}
              step={0.1}
              disabled={!track || duration <= 0}
              value={effectivePos}
              onChange={(e) => setDraggingPos(Number(e.target.value))}
              onMouseUp={(e) => {
                const val = Number((e.target as HTMLInputElement).value);
                setDraggingPos(null);
                setDisplayPos(val);
                onSeek(val);
              }}
              onTouchEnd={(e) => {
                const val = Number((e.target as HTMLInputElement).value);
                setDraggingPos(null);
                setDisplayPos(val);
                onSeek(val);
              }}
              aria-label="Position de lecture"
              className="mq-slider flex-1"
              style={{
                background: `linear-gradient(to right, #0d9488 ${progressPct}%, rgba(148,163,184,0.3) ${progressPct}%)`,
              }}
            />
            <span className="text-[11px] font-mono-tabular text-slate-500 dark:text-slate-400 w-10">
              {formatDuration(duration)}
            </span>
          </div>
        </div>

        {/* Volume & Queue */}
        <div className="hidden md:flex items-center justify-end gap-3">
          <button
            type="button"
            onClick={onToggleQueue}
            aria-label="File d'attente"
            aria-pressed={queueOpen}
            className={`inline-flex items-center gap-1.5 px-2 py-1.5 rounded-md text-xs font-medium transition-colors whitespace-nowrap ${
              queueOpen
                ? 'bg-teal-50 dark:bg-teal-500/15 text-teal-700 dark:text-teal-300'
                : 'text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100'
            }`}
          >
            <ListMusic className="w-4 h-4" />
            <span className="tabular-nums">{status?.queue_length ?? 0}</span>
          </button>

          <div className="flex items-center gap-2 w-28">
            <button
              type="button"
              onClick={() => onVolumeChange(volume > 0 ? 0 : lastVolumeRef.current)}
              aria-label={volume > 0 ? 'Couper le son' : 'Rétablir le son'}
              className="p-1 rounded text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100"
            >
              {volume === 0 ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
            </button>
            <input
              type="range"
              min={0}
              max={100}
              value={volume}
              onChange={(e) => onVolumeChange(Number(e.target.value))}
              aria-label="Volume"
              className="mq-slider flex-1"
              style={{
                background: `linear-gradient(to right, #0d9488 ${volume}%, rgba(148,163,184,0.3) ${volume}%)`,
              }}
            />
          </div>
        </div>
      </div>
    </footer>
  );
}
