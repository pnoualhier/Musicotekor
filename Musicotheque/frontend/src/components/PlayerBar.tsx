import { tr, trn, trServer } from '../i18n';
import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Heart,
  ListMusic,
  MicVocal,
  MonitorSpeaker,
  Pause,
  Play,
  Repeat,
  Repeat1,
  Shuffle,
  SkipBack,
  SkipForward,
  SlidersVertical,
  Square,
  Volume2,
  VolumeX,
} from 'lucide-react';
import type { PlayerStatus, RepeatMode, Track } from '../types/musicotheque';
import { formatDuration, percent } from '../utils/format';
import { usePlaybackPosition } from '../utils/playbackPosition';
import { AlbumArtwork } from './AlbumArtwork';

interface PlayerBarProps {
  status: PlayerStatus | null;
  /** Where the sound comes out when it is not here; this page is then a remote control. */
  soundElsewhere?: string | null;
  onListenHere?: () => void;
  queueOpen: boolean;
  onToggleQueue: () => void;
  lyricsOpen: boolean;
  onToggleLyrics: () => void;
  onOpenEqualizer: () => void;
  onPlayPause: () => void;
  onStop: () => void;
  onNext: () => void;
  onPrevious: () => void;
  onSeek: (positionSeconds: number) => void;
  onVolumeChange: (volume: number) => void;
  onToggleMute: () => void;
  onToggleShuffle: () => void;
  onCycleRepeat: (nextMode: RepeatMode) => void;
  onToggleFavorite: (track: Track) => void;
}

export function PlayerBar({
  status,
  soundElsewhere = null,
  onListenHere,
  queueOpen,
  onToggleQueue,
  lyricsOpen,
  onToggleLyrics,
  onOpenEqualizer,
  onPlayPause,
  onStop,
  onNext,
  onPrevious,
  onSeek,
  onVolumeChange,
  onToggleMute,
  onToggleShuffle,
  onCycleRepeat,
  onToggleFavorite,
}: PlayerBarProps) {
  const track = status?.current_track ?? null;
  const isPlaying = status?.state === 'playing';
  const duration = status?.duration_seconds ?? track?.duration_seconds ?? 0;
  const livePos = usePlaybackPosition(status, 500);
  const [pendingPos, setPendingPos] = useState<number | null>(null);
  const [draggingPos, setDraggingPos] = useState<number | null>(null);

  // After a seek, keep showing the requested position until the player confirms it.
  useEffect(() => setPendingPos(null), [status?.received_at]);

  const commitSeek = (value: number) => {
    setDraggingPos(null);
    setPendingPos(value);
    onSeek(value);
  };

  const effectivePos = draggingPos ?? pendingPos ?? livePos;
  const progressPct = duration > 0 ? Math.min(100, (effectivePos / duration) * 100) : 0;
  const volume = status?.volume ?? 80;
  const repeatMode: RepeatMode = status?.repeat_mode ?? 'off';

  const [more, setMore] = useState(false); // narrow screens: the second row of commands

  const nextRepeatMode = (): RepeatMode => {
    if (repeatMode === 'off') return 'all';
    if (repeatMode === 'all') return 'one';
    return 'off';
  };

  const favoriteButton = (current: Track, shown: string) => (
      <button
        type="button"
        onClick={() => onToggleFavorite(current)}
        aria-label={current.is_favorite ? tr('Retirer des favoris') : tr('Ajouter aux favoris')}
        className={`p-1.5 rounded-md transition-colors ${shown} ${
          current.is_favorite
            ? 'text-rose-500'
            : 'text-slate-400 hover:text-rose-500'
        }`}
      >
        <Heart className={`w-4 h-4 ${current.is_favorite ? 'fill-current' : ''}`} />
      </button>
  );
  const shuffleButton = (shown: string) => (
      <button
        type="button"
        onClick={onToggleShuffle}
        aria-label={tr('Lecture aléatoire')}
        aria-pressed={Boolean(status?.shuffle)}
        className={`p-1.5 rounded-md transition-colors ${shown} ${
          status?.shuffle
            ? 'text-teal-600 dark:text-teal-400 bg-teal-50 dark:bg-teal-500/15'
            : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
        }`}
      >
        <Shuffle className="w-4 h-4" />
      </button>
  );
  const repeatButton = (shown: string) => (
      <button
        type="button"
        onClick={() => onCycleRepeat(nextRepeatMode())}
        aria-label={tr('Répétition : {v}', { v: repeatMode === 'off' ? tr('désactivée') : repeatMode === 'one' ? tr('morceau') : tr('liste') })}
        title={tr('Répétition : {v}', { v: repeatMode === 'off' ? tr('désactivée') : repeatMode === 'one' ? tr('morceau') : tr('liste') })}
        className={`p-1.5 rounded-md transition-colors ${shown} ${
          repeatMode !== 'off'
            ? 'text-teal-600 dark:text-teal-400 bg-teal-50 dark:bg-teal-500/15'
            : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100'
        }`}
      >
        {repeatMode === 'one' ? <Repeat1 className="w-4 h-4" /> : <Repeat className="w-4 h-4" />}
      </button>
  );
  const narrowButtons = (
    <span className="md:hidden contents">
      {track && favoriteButton(track, 'inline-flex md:hidden')}
      {shuffleButton('inline-flex md:hidden')}
      {repeatButton('inline-flex md:hidden')}
    </span>
  );

  return (
    <footer className="shrink-0 border-t border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#0F1218] px-3 md:px-4 pt-2.5 pb-[max(0.625rem,env(safe-area-inset-bottom))] z-30">
      {status?.last_error && (
        <div className="mb-2 flex items-center gap-2 rounded-md border border-rose-200 dark:border-rose-900/60 bg-rose-50 dark:bg-rose-500/10 px-3 py-1.5 text-xs text-rose-700 dark:text-rose-300">
          <AlertTriangle className="w-3.5 h-3.5 shrink-0" />
          <span className="truncate">{trServer(status.last_error)}</span>
        </div>
      )}

      {soundElsewhere && (
        <div className="mb-2 flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
          <MonitorSpeaker className="w-3.5 h-3.5 shrink-0" />
          <span className="truncate">{soundElsewhere}</span>
          <button
            type="button"
            onClick={onListenHere}
            className="shrink-0 font-semibold text-teal-700 dark:text-teal-400 hover:underline"
          >
            {tr('Écouter ici')}
          </button>
        </div>
      )}

      <div className="grid grid-cols-[minmax(0,1fr)_auto] md:grid-cols-[minmax(200px,1fr)_minmax(300px,1.5fr)_minmax(180px,1fr)] items-center gap-x-3 gap-y-2 md:gap-4">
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
                  {track.artist || tr('Artiste inconnu')}
                  {track.album ? ` · ${track.album}` : ''}
                </p>
              </>
            ) : (
              <>
                <p className="text-sm font-medium text-slate-500 dark:text-slate-400 truncate">{tr('Aucune lecture en cours')}</p>
                <p className="text-xs text-slate-400 dark:text-slate-500 truncate">
                  {trServer(status?.engine.display_name) || tr('Lecteur prêt')}
                </p>
              </>
            )}
          </div>
          {track && favoriteButton(track, 'hidden md:inline-flex')}
        </div>

        {/* Transport & Progress */}
        <div className="contents md:flex md:flex-col md:items-center md:gap-1.5">
          <div className="flex items-center gap-0.5 md:gap-1.5">
            {shuffleButton('hidden md:inline-flex')}
            <button
              type="button"
              onClick={onPrevious}
              disabled={!track && (status?.queue_length ?? 0) === 0}
              aria-label={tr('Précédent')}
              className="p-1.5 max-md:p-3 rounded-md text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35 transition-colors"
            >
              <SkipBack className="w-4 h-4 fill-current" />
            </button>
            <button
              type="button"
              onClick={onPlayPause}
              disabled={!track && (status?.queue_length ?? 0) === 0}
              aria-label={isPlaying ? tr('Pause') : tr('Lecture')}
              className="w-9 h-9 max-md:w-11 max-md:h-11 shrink-0 rounded-full bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 flex items-center justify-center transition-colors disabled:opacity-35"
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
              aria-label={tr('Arrêt')}
              className="p-1.5 rounded-md text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100 disabled:opacity-35 transition-colors hidden md:inline-flex"
            >
              <Square className="w-3.5 h-3.5 fill-current" />
            </button>
            <button
              type="button"
              onClick={onNext}
              disabled={!track && (status?.queue_length ?? 0) === 0}
              aria-label={tr('Suivant')}
              className="p-1.5 max-md:p-3 rounded-md text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35 transition-colors"
            >
              <SkipForward className="w-4 h-4 fill-current" />
            </button>
            {repeatButton('hidden md:inline-flex')}
            <button
              type="button"
              onClick={() => setMore((shown) => !shown)}
              aria-label={tr('Autres commandes')}
              aria-expanded={more}
              className="md:hidden p-2.5 rounded-md text-slate-600 dark:text-slate-300"
            >
              {more ? <ChevronDown className="w-4 h-4" /> : <ChevronUp className="w-4 h-4" />}
            </button>
          </div>

          <div className="order-1 col-span-2 md:order-none flex items-center gap-2.5 w-full md:max-w-lg">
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
              onMouseUp={(e) => commitSeek(Number(e.currentTarget.value))}
              onTouchEnd={(e) => commitSeek(Number(e.currentTarget.value))}
              onKeyDown={(e) => {
                // The native step (0.1 s) is useless with the keyboard: move by 5 s, 30 s with Page keys.
                const steps: Record<string, number> = {
                  ArrowRight: 5, ArrowUp: 5, ArrowLeft: -5, ArrowDown: -5, PageUp: 30, PageDown: -30,
                };
                const target =
                  e.key === 'Home' ? 0 : e.key === 'End' ? duration : e.key in steps ? effectivePos + steps[e.key] : null;
                if (target === null || e.ctrlKey || e.altKey || e.metaKey) return;
                e.preventDefault();
                commitSeek(Math.max(0, Math.min(duration, target)));
              }}
              aria-label={tr('Position de lecture')}
              aria-valuetext={tr('{effectivePos} sur {duration}', { effectivePos: formatDuration(effectivePos), duration: formatDuration(duration) })}
              className="mq-slider flex-1"
              style={{
                background: `linear-gradient(to right, var(--chart-fill) ${progressPct}%, rgba(148,163,184,0.3) ${progressPct}%)`,
              }}
            />
            <span className="text-[11px] font-mono-tabular text-slate-500 dark:text-slate-400 w-10">
              {formatDuration(duration)}
            </span>
          </div>
        </div>

        {/* Volume & Queue */}
        <div className={`${more ? 'flex' : 'hidden'} order-2 col-span-2 md:order-none md:col-span-1 md:flex flex-wrap md:flex-nowrap items-center justify-between md:justify-end gap-1 md:gap-3 max-md:[&_button]:p-2.5`}>
          {more && narrowButtons}
          <button
            type="button"
            onClick={onToggleLyrics}
            aria-label={tr('Paroles')}
            aria-pressed={lyricsOpen}
            title={tr('Paroles')}
            className={`p-1.5 rounded-md transition-colors ${
              lyricsOpen
                ? 'bg-teal-50 dark:bg-teal-500/15 text-teal-700 dark:text-teal-300'
                : 'text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100'
            }`}
          >
            <MicVocal className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={onOpenEqualizer}
            aria-label={status?.equalizer_active ? tr('Égaliseur (actif)') : tr('Égaliseur')}
            aria-haspopup="dialog"
            title={tr('Égaliseur')}
            className={`computer-only p-1.5 rounded-md transition-colors ${
              status?.equalizer_active
                ? 'bg-teal-50 dark:bg-teal-500/15 text-teal-700 dark:text-teal-300'
                : 'text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100'
            }`}
          >
            <SlidersVertical className="w-4 h-4" />
          </button>
          <button
            type="button"
            onClick={onToggleQueue}
            aria-label={trn(status?.queue_length ?? 0, 'File d\'attente, {n} morceau', 'File d\'attente, {n} morceaux', { n: status?.queue_length ?? 0 })}
            aria-pressed={queueOpen}
            className={`inline-flex items-center gap-1.5 px-2 py-1.5 rounded-md text-xs font-medium transition-colors whitespace-nowrap ${
              queueOpen
                ? 'bg-teal-50 dark:bg-teal-500/15 text-teal-700 dark:text-teal-300'
                : 'text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-slate-100'
            }`}
          >
            <ListMusic className="w-4 h-4" />
            <span aria-hidden="true" className="tabular-nums">{status?.queue_length ?? 0}</span>
          </button>

          <div className="flex items-center gap-2 w-28 max-md:w-full">
            <button
              type="button"
              onClick={onToggleMute}
              aria-label={volume > 0 ? tr('Couper le son') : tr('Rétablir le son')}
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
              aria-label={tr('Volume')}
              aria-valuetext={percent(volume)}
              className="mq-slider flex-1 min-w-0"
              style={{
                background: `linear-gradient(to right, var(--chart-fill) ${volume}%, rgba(148,163,184,0.3) ${volume}%)`,
              }}
            />
          </div>
        </div>
      </div>
    </footer>
  );
}
