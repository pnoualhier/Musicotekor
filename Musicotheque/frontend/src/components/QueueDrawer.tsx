import { tr, trn } from '../i18n';
import { Play, Trash2, Volume2, X } from 'lucide-react';
import type { QueueSnapshot, Track } from '../types/musicotheque';
import { formatDuration } from '../utils/format';

interface QueueDrawerProps {
  open: boolean;
  queue: QueueSnapshot | null;
  currentTrackId: number | null;
  isPlaying: boolean;
  onClose: () => void;
  onPlayIndex: (index: number, track: Track) => void;
  onRemoveIndex: (index: number) => void;
  onClear: () => void;
}

export function QueueDrawer({
  open,
  queue,
  currentTrackId,
  isPlaying,
  onClose,
  onPlayIndex,
  onRemoveIndex,
  onClear,
}: QueueDrawerProps) {
  if (!open) return null;
  const tracks = queue?.tracks ?? [];
  const length = queue?.length ?? 0;

  return (
    <aside
      className="w-80 max-md:absolute max-md:inset-0 max-md:z-20 max-md:w-full shrink-0 border-l border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#11141C] flex flex-col"
      aria-label={tr('File d\'attente')}
    >
      <div className="h-14 px-4 flex items-center justify-between border-b border-slate-200 dark:border-slate-800">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('File d\'attente')}</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">
            {trn(length, '{n} morceau', '{n} morceaux', { n: length })}
          </p>
        </div>
        <div className="flex items-center gap-1">
          {tracks.length > 0 && (
            <button
              type="button"
              onClick={onClear}
              aria-label={tr('Vider la file')}
              className="px-2 py-1 rounded text-xs font-medium text-slate-500 hover:text-rose-600 dark:text-slate-400 dark:hover:text-rose-400 hover:bg-slate-100 dark:hover:bg-slate-800"
            >{tr('Vider')}</button>
          )}
          <button
            type="button"
            onClick={onClose}
            aria-label={tr('Fermer la file d\'attente')}
            className="p-1.5 rounded text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800/60">
        {tracks.length === 0 ? (
          <p className="px-4 py-10 text-center text-xs text-slate-500 dark:text-slate-400">{tr('La file d\'attente est vide.')}</p>
        ) : (
          tracks.map((track, position) => {
            const idx = queue?.track_indexes?.[position] ?? position;
            const active = queue?.current_index === idx && track.id === currentTrackId;
            return (
              <div
                key={`${track.id}-${idx}`}
                className={`group flex items-center gap-2.5 px-3 py-2.5 transition-colors ${
                  active
                    ? 'bg-teal-50/70 dark:bg-teal-500/10'
                    : 'hover:bg-slate-50 dark:hover:bg-slate-800/45'
                }`}
              >
                <button
                  type="button"
                  onClick={() => onPlayIndex(idx, track)}
                  aria-label={tr('Lire {title}', { title: track.title })}
                  className="w-6 h-6 shrink-0 flex items-center justify-center rounded text-slate-400 hover:text-teal-600 dark:hover:text-teal-400"
                >
                  {active && isPlaying ? (
                    <Volume2 className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />
                  ) : (
                    <Play className="w-3.5 h-3.5 fill-current opacity-60 group-hover:opacity-100" />
                  )}
                </button>
                <div className="min-w-0 flex-1 cursor-pointer" onClick={() => onPlayIndex(idx, track)}>
                  <p
                    className={`text-xs font-medium truncate ${
                      active
                        ? 'text-teal-700 dark:text-teal-300'
                        : 'text-slate-900 dark:text-slate-100'
                    }`}
                  >
                    {track.title}
                  </p>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                    {track.artist || tr('Artiste inconnu')}
                  </p>
                </div>
                <span className="text-[11px] font-mono-tabular text-slate-400 shrink-0">
                  {formatDuration(track.duration_seconds)}
                </span>
                <button
                  type="button"
                  onClick={() => onRemoveIndex(idx)}
                  aria-label={tr('Retirer de la file')}
                  className="p-1 rounded text-slate-400 hover:text-rose-500 opacity-60 group-hover:opacity-100 focus-visible:opacity-100 transition-opacity"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            );
          })
        )}
        {tracks.length > 0 && length > tracks.length && (
          <p className="px-4 py-3 text-center text-[11px] text-slate-500 dark:text-slate-400">{tr('Seuls les morceaux autour de celui en cours sont affichés.')}</p>
        )}
      </div>
    </aside>
  );
}
