import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  ChevronDown,
  ChevronUp,
  Edit3,
  Heart,
  ListPlus,
  MoreHorizontal,
  Play,
  Trash2,
  Volume2,
} from 'lucide-react';
import type { Track } from '../types/musicotheque';
import { availabilityLabel, formatDuration } from '../utils/format';

interface TrackTableProps {
  tracks: Track[];
  currentTrackId: number | null;
  isPlaying: boolean;
  sortBy?: string;
  sortDir?: 'asc' | 'desc';
  onSort?: (column: string) => void;
  onPlayTrack: (track: Track, queueTracks: Track[]) => void;
  onToggleFavorite: (track: Track) => void;
  onAddToQueue: (track: Track) => void;
  onOpenPlaylistPicker: (track: Track) => void;
  onEditMetadata?: (track: Track) => void;
  onRemoveFromPlaylist?: (track: Track) => void;
  onMoveInPlaylist?: (index: number, direction: 'up' | 'down') => void;
  showIndex?: boolean;
  emptyTitle?: string;
  emptyDescription?: string;
}

interface ContextMenuState {
  track: Track;
  x: number;
  y: number;
}

const SORTABLE_COLUMNS: Array<{ key: string; label: string; className: string }> = [
  { key: 'title', label: 'Titre', className: 'text-left' },
  { key: 'artist', label: 'Artiste', className: 'text-left hidden md:table-cell' },
  { key: 'album', label: 'Album', className: 'text-left hidden lg:table-cell' },
  { key: 'genre', label: 'Genre', className: 'text-left hidden xl:table-cell' },
  { key: 'duration_seconds', label: 'Durée', className: 'text-right w-20' },
  { key: 'file_format', label: 'Format', className: 'text-right w-20 hidden sm:table-cell' },
];

export function TrackTable({
  tracks,
  currentTrackId,
  isPlaying,
  sortBy,
  sortDir = 'asc',
  onSort,
  onPlayTrack,
  onToggleFavorite,
  onAddToQueue,
  onOpenPlaylistPicker,
  onEditMetadata,
  onRemoveFromPlaylist,
  onMoveInPlaylist,
  showIndex = false,
  emptyTitle = 'Aucun morceau trouvé',
  emptyDescription = 'Ajoutez un dossier musical dans Paramètres ou modifiez votre recherche.',
}: TrackTableProps) {
  const [menu, setMenu] = useState<ContextMenuState | null>(null);

  useEffect(() => {
    if (!menu) return;
    const close = () => setMenu(null);
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') close();
    };
    window.addEventListener('click', close);
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('click', close);
      window.removeEventListener('keydown', onKey);
    };
  }, [menu]);

  const openMenu = (track: Track, x: number, y: number) => {
    const safeX = Math.min(x, window.innerWidth - 220);
    const safeY = Math.min(y, window.innerHeight - 240);
    setMenu({ track, x: Math.max(8, safeX), y: Math.max(8, safeY) });
  };

  if (tracks.length === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-800 py-14 px-6 text-center">
        <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">{emptyTitle}</p>
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-md mx-auto">
          {emptyDescription}
        </p>
      </div>
    );
  }

  return (
    <>
      <div className="w-full overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C]">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="border-b border-slate-200 dark:border-slate-800 text-xs font-medium text-slate-500 dark:text-slate-400">
              <th className="w-10 py-2.5 pl-3 pr-1 text-center" aria-label="Lecture">
                {showIndex ? '#' : ''}
              </th>
              {SORTABLE_COLUMNS.map((col) => {
                const canSort = Boolean(onSort && ['title', 'duration_seconds', 'file_format'].includes(col.key));
                const active = canSort && sortBy === col.key;
                return (
                  <th key={col.key} className={`py-2.5 px-3 font-medium ${col.className}`}>
                    {canSort ? (
                      <button
                        type="button"
                        onClick={() => onSort?.(col.key)}
                        className="inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-slate-100 transition-colors whitespace-nowrap"
                      >
                        {col.label}
                        {active &&
                          (sortDir === 'asc' ? (
                            <ArrowUp className="w-3 h-3 text-teal-600 dark:text-teal-400" />
                          ) : (
                            <ArrowDown className="w-3 h-3 text-teal-600 dark:text-teal-400" />
                          ))}
                      </button>
                    ) : (
                      <span>{col.label}</span>
                    )}
                  </th>
                );
              })}
              <th className="w-24 py-2.5 pr-3 pl-2 text-right" aria-label="Actions" />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
            {tracks.map((track, idx) => {
              const isCurrent = track.id === currentTrackId;
              const unavailable = track.availability !== 'present';
              return (
                <tr
                  key={`${track.id}-${idx}`}
                  onDoubleClick={() => onPlayTrack(track, tracks)}
                  onContextMenu={(e) => {
                    e.preventDefault();
                    openMenu(track, e.clientX, e.clientY);
                  }}
                  className={`group transition-colors select-none ${
                    isCurrent
                      ? 'bg-teal-50/70 dark:bg-teal-500/10'
                      : 'hover:bg-slate-50 dark:hover:bg-slate-800/45'
                  } ${unavailable ? 'opacity-65' : ''}`}
                >
                  <td className="py-2 pl-3 pr-1 text-center tabular-nums">
                    <button
                      type="button"
                      onClick={() => onPlayTrack(track, tracks)}
                      aria-label={`Lire ${track.title}`}
                      className="w-7 h-7 inline-flex items-center justify-center rounded-md text-slate-500 dark:text-slate-400 hover:bg-slate-200/70 dark:hover:bg-slate-700/70 hover:text-teal-600 dark:hover:text-teal-400 transition-colors"
                    >
                      {isCurrent && isPlaying ? (
                        <Volume2 className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />
                      ) : (
                        <>
                          <span className="text-xs group-hover:hidden">
                            {showIndex ? idx + 1 : track.track_number ?? idx + 1}
                          </span>
                          <Play className="w-3.5 h-3.5 hidden group-hover:block fill-current" />
                        </>
                      )}
                    </button>
                  </td>
                  <td className="py-2 px-3 min-w-[180px] max-w-[340px]">
                    <div className="flex items-center gap-2 min-w-0">
                      <span
                        className={`truncate font-medium ${
                          isCurrent
                            ? 'text-teal-700 dark:text-teal-300'
                            : 'text-slate-900 dark:text-slate-100'
                        }`}
                        title={track.title}
                      >
                        {track.title}
                      </span>
                      {unavailable && (
                        <span
                          className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-700 dark:text-amber-400 shrink-0"
                          title={`Statut : ${availabilityLabel(track.availability)}`}
                        >
                          <AlertTriangle className="w-3 h-3" />
                          <span className="hidden sm:inline">{availabilityLabel(track.availability)}</span>
                        </span>
                      )}
                    </div>
                    <div className="md:hidden text-xs text-slate-500 dark:text-slate-400 truncate mt-0.5">
                      {track.artist || 'Artiste inconnu'}
                      {track.album ? ` · ${track.album}` : ''}
                    </div>
                  </td>
                  <td className="py-2 px-3 text-slate-600 dark:text-slate-300 hidden md:table-cell max-w-[200px] truncate">
                    {track.artist || '—'}
                  </td>
                  <td className="py-2 px-3 text-slate-600 dark:text-slate-400 hidden lg:table-cell max-w-[220px] truncate">
                    {track.album || '—'}
                  </td>
                  <td className="py-2 px-3 text-slate-500 dark:text-slate-400 hidden xl:table-cell max-w-[140px] truncate">
                    {track.genre || '—'}
                  </td>
                  <td className="py-2 px-3 text-right font-mono-tabular text-xs text-slate-600 dark:text-slate-400">
                    {formatDuration(track.duration_seconds)}
                  </td>
                  <td className="py-2 px-3 text-right text-xs text-slate-500 dark:text-slate-400 hidden sm:table-cell uppercase font-mono-tabular">
                    {track.file_format}
                  </td>
                  <td className="py-2 pr-3 pl-1 text-right">
                    <div className="inline-flex items-center justify-end gap-0.5">
                      {onMoveInPlaylist && (
                        <>
                          <button
                            type="button"
                            disabled={idx === 0}
                            onClick={() => onMoveInPlaylist(idx, 'up')}
                            aria-label="Monter"
                            className="p-1 rounded text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 disabled:opacity-25"
                          >
                            <ChevronUp className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            disabled={idx === tracks.length - 1}
                            onClick={() => onMoveInPlaylist(idx, 'down')}
                            aria-label="Descendre"
                            className="p-1 rounded text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 disabled:opacity-25"
                          >
                            <ChevronDown className="w-3.5 h-3.5" />
                          </button>
                        </>
                      )}
                      <button
                        type="button"
                        onClick={() => onToggleFavorite(track)}
                        aria-label={track.is_favorite ? 'Retirer des favoris' : 'Ajouter aux favoris'}
                        className={`p-1.5 rounded transition-colors ${
                          track.is_favorite
                            ? 'text-rose-500'
                            : 'text-slate-400 hover:text-rose-500 opacity-60 group-hover:opacity-100'
                        }`}
                      >
                        <Heart className={`w-3.5 h-3.5 ${track.is_favorite ? 'fill-current' : ''}`} />
                      </button>
                      <button
                        type="button"
                        onClick={(e) => {
                          const rect = e.currentTarget.getBoundingClientRect();
                          openMenu(track, rect.left - 170, rect.bottom + 4);
                        }}
                        aria-label="Actions"
                        className="p-1.5 rounded text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 hover:bg-slate-200/60 dark:hover:bg-slate-700/60 transition-colors"
                      >
                        <MoreHorizontal className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {menu && (
        <div
          className="fixed z-50 w-52 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#181C25] py-1 shadow-xl text-xs"
          style={{ left: menu.x, top: menu.y }}
          onClick={(e) => e.stopPropagation()}
        >
          <button
            type="button"
            onClick={() => {
              onPlayTrack(menu.track, tracks);
              setMenu(null);
            }}
            className="w-full flex items-center gap-2.5 px-3 py-2 text-left text-slate-800 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <Play className="w-3.5 h-3.5" />
            Lire maintenant
          </button>
          <button
            type="button"
            onClick={() => {
              onAddToQueue(menu.track);
              setMenu(null);
            }}
            className="w-full flex items-center gap-2.5 px-3 py-2 text-left text-slate-800 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <ListPlus className="w-3.5 h-3.5" />
            Ajouter à la file
          </button>
          <button
            type="button"
            onClick={() => {
              onOpenPlaylistPicker(menu.track);
              setMenu(null);
            }}
            className="w-full flex items-center gap-2.5 px-3 py-2 text-left text-slate-800 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <ListPlus className="w-3.5 h-3.5" />
            Ajouter à une playlist…
          </button>
          <button
            type="button"
            onClick={() => {
              onToggleFavorite(menu.track);
              setMenu(null);
            }}
            className="w-full flex items-center gap-2.5 px-3 py-2 text-left text-slate-800 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <Heart className={`w-3.5 h-3.5 ${menu.track.is_favorite ? 'fill-rose-500 text-rose-500' : ''}`} />
            {menu.track.is_favorite ? 'Retirer des favoris' : 'Ajouter aux favoris'}
          </button>
          {onEditMetadata && (
            <button
              type="button"
              onClick={() => {
                onEditMetadata(menu.track);
                setMenu(null);
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2 text-left text-slate-800 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Edit3 className="w-3.5 h-3.5" />
              Modifier les tags…
            </button>
          )}
          {onRemoveFromPlaylist && (
            <>
              <div className="my-1 border-t border-slate-100 dark:border-slate-800" />
              <button
                type="button"
                onClick={() => {
                  onRemoveFromPlaylist(menu.track);
                  setMenu(null);
                }}
                className="w-full flex items-center gap-2.5 px-3 py-2 text-left text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-500/10"
              >
                <Trash2 className="w-3.5 h-3.5" />
                Retirer de la playlist
              </button>
            </>
          )}
        </div>
      )}
    </>
  );
}
