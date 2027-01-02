import { tr } from '../i18n';
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type MouseEvent, type ReactNode } from 'react';
import {
  AlertTriangle,
  ArrowDown,
  ArrowUp,
  ChevronDown,
  ChevronUp,
  Edit3,
  Heart,
  Info,
  ListPlus,
  MoreHorizontal,
  Play,
  Star,
  Trash2,
  Volume2,
  X,
} from 'lucide-react';
import { useAppearance } from '../utils/appearance';
import { AlbumArtwork } from './AlbumArtwork';
import { StarRating } from './StarRating';
import { TrackDetailsDialog } from './TrackDetailsDialog';
import type { Track } from '../types/musicotheque';
import { availabilityLabel, formatDuration } from '../utils/format';
import { isPhone } from '../utils/phone';
import { useTrackActions } from '../utils/trackActions';
import { useVirtualRows } from '../utils/virtualRows';

interface TrackTableProps {
  /** With `ids`, rows not loaded yet may be undefined. */
  tracks: Array<Track | undefined>;
  /** Ids of the whole list, when it is loaded progressively (see useTrackList). */
  ids?: number[];
  onVisibleRange?: (start: number, end: number) => void;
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
  onRemoveFromPlaylist?: (track: Track, index: number) => void;
  onMoveInPlaylist?: (index: number, direction: 'up' | 'down') => void;
  showIndex?: boolean;
  label?: string;
  emptyTitle?: string;
  emptyDescription?: string;
}

interface ContextMenuState {
  track: Track;
  index: number;
  x: number;
  y: number;
}

interface Column {
  key: string;
  label: string;
  className: string;
  /** Long lists only: a fixed width in rem, or a share of what the fixed ones leave. The title takes the rest. */
  rem?: number;
  share?: number;
}

/** Columns appear according to the width of the table itself (a side panel may be open) and to the preferences. */
const TITLE: Column = { key: 'title', label: tr('Titre'), className: 'text-left' };
const COLUMNS: Column[] = [
  { key: 'artist', label: tr('Artiste'), className: 'text-left hidden @lg:table-cell', share: 0.24 },
  { key: 'album', label: tr('Album'), className: 'text-left hidden @2xl:table-cell', share: 0.26 },
  { key: 'genre', label: tr('Genre'), className: 'text-left hidden @4xl:table-cell', share: 0.14 },
  { key: 'year', label: tr('Année'), className: 'text-right w-16 hidden @5xl:table-cell', rem: 4 },
  { key: 'rating', label: tr('Note'), className: 'text-left w-28 hidden @xl:table-cell', rem: 7 },
  { key: 'play_count', label: tr('Lectures'), className: 'text-right w-20 hidden @5xl:table-cell', rem: 5 },
  { key: 'duration_seconds', label: tr('Durée'), className: 'text-right w-20 hidden @md:table-cell', rem: 5 },
  { key: 'file_format', label: tr('Format'), className: 'text-right w-20 hidden @md:table-cell', rem: 5 },
];
/** First column (number) and last one (buttons). */
const EDGES_REM = 10;

const SORTABLE = ['title', 'year', 'rating', 'play_count', 'duration_seconds', 'file_format'];

/** Follow selected tracks by id when the list changes (sort, refresh, reordering). */
export function remapSelection(previous: number[], next: number[], selected: Set<number>): Set<number> {
  const wanted = new Map<number, number>();
  selected.forEach((index) => wanted.set(previous[index], (wanted.get(previous[index]) ?? 0) + 1));
  const result = new Set<number>();
  next.forEach((id, index) => {
    const left = wanted.get(id) ?? 0;
    if (left === 0) return;
    result.add(index);
    wanted.set(id, left - 1);
  });
  return result;
}

const plural = (n: number) => tr('{n} morceaux', { n });

export function TrackTable({
  tracks,
  ids: givenIds,
  onVisibleRange,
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
  label = tr('Morceaux'),
  emptyTitle = tr('Aucun morceau trouvé'),
  emptyDescription = tr('Ajoutez un dossier musical dans Paramètres ou modifiez votre recherche.'),
}: TrackTableProps) {
  const { columns: wanted, density, covers_in_lists: covers } = useAppearance();
  const actions = useTrackActions();
  const ids = useMemo(() => givenIds ?? tracks.map((t) => t?.id ?? 0), [givenIds, tracks]);
  const count = ids.length;

  const wrapperRef = useRef<HTMLDivElement>(null);
  const bodyRef = useRef<HTMLTableSectionElement>(null);
  const { enabled: virtual, start, end, rowHeight, scrollToRow } = useVirtualRows(count, wrapperRef, bodyRef);

  const [menu, setMenu] = useState<ContextMenuState | null>(null);
  const [details, setDetails] = useState<Track | null>(null);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [activeRow, setActive] = useState(0);
  const active = Math.min(activeRow, Math.max(0, count - 1));
  const anchor = useRef(0);
  const focusActive = useRef(false);

  const shownIds = useRef(ids);
  useLayoutEffect(() => {
    const previous = shownIds.current;
    if (previous === ids) return;
    shownIds.current = ids;
    setSelected((prev) => (prev.size === 0 ? prev : remapSelection(previous, ids, prev)));
  }, [ids]);

  useEffect(() => onVisibleRange?.(start, end), [onVisibleRange, start, end]);

  useLayoutEffect(() => {
    if (!focusActive.current) return;
    const row = bodyRef.current?.querySelector<HTMLElement>(`tr[data-index="${active}"]`);
    if (!row) return;
    focusActive.current = false;
    row.focus({ preventScroll: true });
  }, [active, start, end]);

  const closeMenu = (giveFocusBack = true) => {
    if (menu && giveFocusBack) {
      bodyRef.current?.querySelector<HTMLElement>(`tr[data-index="${menu.index}"]`)?.focus({ preventScroll: true });
    }
    setMenu(null);
  };

  useEffect(() => {
    if (!menu) return;
    const close = () => setMenu(null);
    window.addEventListener('click', close);
    window.addEventListener('resize', close);
    return () => {
      window.removeEventListener('click', close);
      window.removeEventListener('resize', close);
    };
  }, [menu]);

  const openMenu = (track: Track, index: number, x: number, y: number) => {
    // An action on a row outside the selection is about that row only.
    if (selected.size > 0 && !selected.has(index)) setSelected(new Set());
    setActive(index);
    const safeX = Math.min(x, window.innerWidth - 220);
    const safeY = Math.min(y, window.innerHeight - 330);
    setMenu({ track, index, x: Math.max(8, safeX), y: Math.max(8, safeY) });
  };

  if (count === 0) {
    return (
      <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-800 py-14 px-6 text-center">
        <p className="text-sm font-semibold text-slate-800 dark:text-slate-200">{emptyTitle}</p>
        <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-md mx-auto">
          {emptyDescription}
        </p>
      </div>
    );
  }

  const play = (index: number) => {
    const track = tracks[index];
    if (givenIds && actions) actions.playIds(ids, index);
    else if (track) onPlayTrack(track, tracks.filter((t): t is Track => Boolean(t)));
  };
  const selectedIds = () => [...selected].sort((a, b) => a - b).map((index) => ids[index]);
  const selectRange = (to: number) => {
    const [from, until] = anchor.current < to ? [anchor.current, to] : [to, anchor.current];
    setSelected(new Set(Array.from({ length: until - from + 1 }, (_, i) => from + i)));
  };
  const toggle = (index: number) => {
    anchor.current = index;
    setSelected((prev) => {
      const next = new Set(prev);
      if (!next.delete(index)) next.add(index);
      return next;
    });
  };

  const onRowClick = (event: MouseEvent, index: number) => {
    if ((event.target as Element).closest('button, [role="slider"]')) return;
    setActive(index);
    if (isPhone) return play(index); // one touch plays, as in every music application of a phone
    if (event.shiftKey) selectRange(index);
    else if (event.ctrlKey || event.metaKey) toggle(index);
    else {
      anchor.current = index;
      setSelected(new Set([index]));
    }
  };

  const onKeyDown = (event: KeyboardEvent) => {
    if (event.altKey || event.metaKey) return;
    const onButton = (event.target as Element).closest('button') !== null;
    const page = Math.max(1, Math.floor(window.innerHeight / rowHeight) - 4);
    const moves: Record<string, number> = {
      ArrowDown: active + 1,
      ArrowUp: active - 1,
      PageDown: active + page,
      PageUp: active - page,
      Home: 0,
      End: count - 1,
    };
    if (event.key in moves) {
      const target = Math.max(0, Math.min(count - 1, moves[event.key]));
      if (event.shiftKey) selectRange(target);
      else if (!event.ctrlKey) anchor.current = target;
      focusActive.current = true;
      setActive(target);
      scrollToRow(target);
      if (target === active) {
        focusActive.current = false;
        bodyRef.current?.querySelector<HTMLElement>(`tr[data-index="${target}"]`)?.focus({ preventScroll: true });
      }
    } else if (event.ctrlKey && event.key.toLowerCase() === 'a') {
      setSelected(new Set(ids.keys()));
    } else if (event.ctrlKey && event.key === ' ') {
      toggle(active);
    } else if (event.key === 'Escape' && selected.size > 0) {
      setSelected(new Set());
    } else if (event.key === 'Enter' && !onButton) {
      play(active);
    } else {
      return;
    }
    event.preventDefault();
    event.stopPropagation();
  };

  const many = selected.size > 1 && actions !== null;
  const bulkMenu = many && menu !== null && selected.has(menu.index);
  const columns = [TITLE, ...COLUMNS.filter((c) => wanted.includes(c.key))];
  const compact = density === 'compact';
  const pad = compact ? 'py-0.5' : 'py-2';
  const cell = `${pad} px-3`;
  const fixedRem = columns.reduce((sum, c) => sum + (c.rem ?? 0), EDGES_REM);
  const widthOf = (col: Column) => (virtual && col.share ? { width: `calc((100cqw - ${fixedRem}rem) * ${col.share})` } : undefined);
  const plain = `${cell} text-slate-600 dark:text-slate-400`;
  /** Content of a column other than the title. */
  const cells: Record<string, (track: Track, tab: number) => ReactNode> = {
    artist: (track) => <td key="artist" className={`${cell} text-slate-600 dark:text-slate-300 hidden @lg:table-cell max-w-[200px] truncate`}>{track.artist || '—'}</td>,
    album: (track) => <td key="album" className={`${plain} hidden @2xl:table-cell max-w-[220px] truncate`}>{track.album || '—'}</td>,
    genre: (track) => <td key="genre" className={`${plain} hidden @4xl:table-cell max-w-[140px] truncate`}>{track.genre || '—'}</td>,
    year: (track) => <td key="year" className={`${plain} text-right text-xs font-mono-tabular hidden @5xl:table-cell`}>{track.year ?? '—'}</td>,
    rating: (track, tab) => (
      <td key="rating" className={`${cell} hidden @xl:table-cell whitespace-nowrap`}>
        {actions && (
          <StarRating
            label={tr('Note : {title}', { title: track.title })} value={track.rating ?? null} tabIndex={tab}
            onChange={(rating) => actions.rate(track.id, rating)}
          />
        )}
      </td>
    ),
    play_count: (track) => <td key="play_count" className={`${plain} text-right text-xs font-mono-tabular hidden @5xl:table-cell`}>{track.play_count}</td>,
    duration_seconds: (track) => <td key="duration" className={`${plain} text-right text-xs font-mono-tabular hidden @md:table-cell`}>{formatDuration(track.duration_seconds)}</td>,
    file_format: (track) => <td key="format" className={`${plain} text-right text-xs font-mono-tabular hidden @md:table-cell uppercase`}>{track.file_format}</td>,
  };

  return (
    <>
      <div
        ref={wrapperRef}
        className="@container w-full overflow-x-auto rounded-lg border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C]"
      >
        <table
          role="grid"
          aria-label={label}
          aria-rowcount={count + 1}
          aria-multiselectable="true"
          tabIndex={-1}
          onKeyDown={onKeyDown}
          className={`w-full border-collapse text-sm focus:outline-none ${virtual ? 'table-fixed' : ''}`}
        >
          <thead>
            <tr aria-rowindex={1} className="border-b border-slate-200 dark:border-slate-800 text-xs font-medium text-slate-500 dark:text-slate-400">
              <th className={`${virtual ? 'w-16' : 'w-10'} py-2.5 pl-3 pr-1 text-center`}>
                {showIndex ? '#' : <span className="sr-only">{tr('Lecture')}</span>}
              </th>
              {columns.map((col) => {
                const canSort = Boolean(onSort && SORTABLE.includes(col.key));
                const sorted = canSort && sortBy === col.key;
                return (
                  <th
                    key={col.key}
                    aria-sort={sorted ? (sortDir === 'asc' ? 'ascending' : 'descending') : undefined}
                    style={widthOf(col)}
                    className={`py-2.5 px-3 font-medium ${col.className}`}
                  >
                    {canSort ? (
                      <button
                        type="button"
                        onClick={() => onSort?.(col.key)}
                        className="inline-flex items-center gap-1 hover:text-slate-900 dark:hover:text-slate-100 transition-colors whitespace-nowrap"
                      >
                        {col.label}
                        {sorted &&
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
              <th className="w-24 py-2.5 pr-3 pl-2 text-right">
                <span className="sr-only">{tr('Actions')}</span>
              </th>
            </tr>
          </thead>
          <tbody ref={bodyRef} className="divide-y divide-slate-100 dark:divide-slate-800/60">
            {/* No colSpan in these rows: counting the hidden columns would add a phantom one, taken from the title. */}
            {start > 0 && (
              <tr aria-hidden="true">
                <td style={{ height: start * rowHeight, padding: 0 }} />
              </tr>
            )}
            {Array.from({ length: end - start }, (_, offset) => {
              const idx = start + offset;
              const track = tracks[idx];
              const isActive = idx === active;
              const isSelected = selected.has(idx);
              const rowProps = {
                'data-index': idx,
                'aria-rowindex': idx + 2,
                'aria-selected': isSelected,
                tabIndex: isActive ? 0 : -1,
                onClick: (e: MouseEvent) => onRowClick(e, idx),
              };
              if (!track) {
                return (
                  <tr key={`${ids[idx]}-${idx}`} {...rowProps} aria-busy="true" style={{ height: rowHeight }}>
                    <td />
                    <td className={cell}>
                      <span className="block h-3 w-40 rounded bg-slate-200 dark:bg-slate-800" />
                      <span className="sr-only">{tr('Chargement…')}</span>
                    </td>
                  </tr>
                );
              }
              const isCurrent = track.id === currentTrackId;
              const unavailable = track.availability !== 'present';
              const number = showIndex ? idx + 1 : track.track_number ?? idx + 1;
              const buttonTab = isActive ? 0 : -1;
              return (
                <tr
                  key={`${track.id}-${idx}`}
                  {...rowProps}
                  aria-current={isCurrent ? 'true' : undefined}
                  onDoubleClick={() => play(idx)}
                  onContextMenu={(e) => {
                    e.preventDefault();
                    const box = e.currentTarget.getBoundingClientRect();
                    // Opened from the keyboard, the event has no useful pointer position.
                    if (e.clientX || e.clientY) openMenu(track, idx, e.clientX, e.clientY);
                    else openMenu(track, idx, box.left + 60, box.bottom);
                  }}
                  className={`group transition-colors select-none focus:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-teal-500 ${
                    isSelected
                      ? 'bg-teal-100/70 dark:bg-teal-500/20'
                      : isCurrent
                        ? 'bg-teal-50/70 dark:bg-teal-500/10'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-800/45'
                  }`}
                >
                  <td className={`${pad} pl-3 pr-1 text-center tabular-nums`}>
                    <button
                      type="button"
                      tabIndex={buttonTab}
                      onClick={() => play(idx)}
                      // The visible number belongs to the name: « click 3 » works with voice control.
                      aria-label={`${isCurrent && isPlaying ? '' : `${number} `}${tr('Lire {title}', { title: track.title })}`}
                      className="min-w-7 h-7 inline-flex items-center justify-center rounded-md text-slate-500 dark:text-slate-400 hover:bg-slate-200/70 dark:hover:bg-slate-700/70 hover:text-teal-600 dark:hover:text-teal-400 transition-colors"
                    >
                      {isCurrent && isPlaying ? (
                        <Volume2 className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />
                      ) : (
                        <>
                          <span className="text-xs group-hover:hidden">{number}</span>
                          <Play className="w-3.5 h-3.5 hidden group-hover:block fill-current" />
                        </>
                      )}
                    </button>
                  </td>
                  <td className={`${cell} ${virtual ? '' : 'min-w-[180px] max-w-[340px]'}`}>
                    <div className="flex items-center gap-2 min-w-0">
                      {covers && (
                        <span aria-hidden="true" className="shrink-0">
                          <AlbumArtwork albumId={track.album_id} title={track.album} subtitle={track.artist} size="xs" className={compact ? '!w-7 !h-7' : ''} />
                        </span>
                      )}
                      <span
                        className={`truncate font-medium ${
                          isCurrent
                            ? 'text-teal-700 dark:text-teal-300'
                            : unavailable
                              ? 'text-slate-500 dark:text-slate-400'
                              : 'text-slate-900 dark:text-slate-100'
                        }`}
                        title={track.title}
                      >
                        {track.title}
                      </span>
                      {track.personal_tags?.slice(0, 2).map((tag) => (
                        <span
                          key={tag}
                          className="hidden @3xl:inline shrink-0 rounded-full border border-slate-300 dark:border-slate-700 px-1.5 text-[11px] leading-4 text-slate-600 dark:text-slate-300"
                        >
                          {tag}
                        </span>
                      ))}
                      {unavailable && (
                        <span
                          className="inline-flex items-center gap-1 text-[11px] font-medium text-amber-700 dark:text-amber-400 shrink-0"
                          title={tr('Statut : {availability}', { availability: availabilityLabel(track.availability) })}
                        >
                          <AlertTriangle className="w-3 h-3" aria-hidden="true" />
                          <span className="sr-only sm:not-sr-only">{availabilityLabel(track.availability)}</span>
                        </span>
                      )}
                    </div>
                    <div className="@lg:hidden text-xs text-slate-500 dark:text-slate-400 truncate mt-0.5">
                      {track.artist || tr('Artiste inconnu')}
                      {track.album ? ` · ${track.album}` : ''}
                    </div>
                  </td>
                  {columns.slice(1).map((col) => cells[col.key](track, buttonTab))}
                  <td className={`${pad} pr-3 pl-1 text-right whitespace-nowrap`}>
                    <div className="inline-flex items-center justify-end gap-0.5">
                      {onMoveInPlaylist && !isPhone && (
                        <>
                          <button
                            type="button"
                            tabIndex={buttonTab}
                            disabled={idx === 0}
                            onClick={() => onMoveInPlaylist(idx, 'up')}
                            aria-label={tr('Monter {title}', { title: track.title })}
                            className="p-1 rounded text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 disabled:opacity-25"
                          >
                            <ChevronUp className="w-3.5 h-3.5" />
                          </button>
                          <button
                            type="button"
                            tabIndex={buttonTab}
                            disabled={idx === count - 1}
                            onClick={() => onMoveInPlaylist(idx, 'down')}
                            aria-label={tr('Descendre {title}', { title: track.title })}
                            className="p-1 rounded text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 disabled:opacity-25"
                          >
                            <ChevronDown className="w-3.5 h-3.5" />
                          </button>
                        </>
                      )}
                      <button
                        type="button"
                        tabIndex={buttonTab}
                        onClick={() => onToggleFavorite(track)}
                        aria-label={`${track.is_favorite ? tr('Retirer des favoris') : tr('Ajouter aux favoris')} : ${track.title}`}
                        className={`p-1.5 rounded transition-colors ${
                          track.is_favorite ? 'text-rose-500' : 'text-slate-500 dark:text-slate-400 hover:text-rose-500'
                        }`}
                      >
                        <Heart className={`w-3.5 h-3.5 ${track.is_favorite ? 'fill-current' : ''}`} />
                      </button>
                      <button
                        type="button"
                        tabIndex={buttonTab}
                        onClick={(e) => {
                          e.stopPropagation();
                          const rect = e.currentTarget.getBoundingClientRect();
                          openMenu(track, idx, rect.left - 170, rect.bottom + 4);
                        }}
                        aria-label={tr('Actions : {title}', { title: track.title })}
                        aria-haspopup="menu"
                        aria-expanded={menu?.index === idx}
                        className="p-1.5 rounded text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 hover:bg-slate-200/60 dark:hover:bg-slate-700/60 transition-colors"
                      >
                        <MoreHorizontal className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
              );
            })}
            {end < count && (
              <tr aria-hidden="true">
                <td style={{ height: (count - end) * rowHeight, padding: 0 }} />
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {many && actions && (
        <div
          role="toolbar"
          aria-label={tr('Actions sur la sélection')}
          className="sticky bottom-2 z-20 mt-3 flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-2 shadow-lg text-xs"
        >
          <span role="status" className="font-medium text-slate-800 dark:text-slate-200 tabular-nums mr-auto">{tr('{size} sélectionnés', { size: plural(selected.size) })}</span>
          {[
            { label: tr('Lire'), icon: Play, run: () => actions.playIds(selectedIds(), 'inOrder') },
            { label: tr('Ajouter à la file'), icon: ListPlus, run: () => actions.addIdsToQueue(selectedIds()) },
            { label: tr('Ajouter à une playlist…'), icon: ListPlus, run: () => actions.pickPlaylistForIds(selectedIds()) },
            { label: tr('Note et tags…'), icon: Star, run: () => actions.editPersonal(selectedIds(), tr('{size} sélectionnés', { size: plural(selected.size) })) },
            { label: tr('Désélectionner'), icon: X, run: () => setSelected(new Set()) },
          ].map(({ label: text, icon: Icon, run }) => (
            <button
              key={text}
              type="button"
              onClick={run}
              className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
            >
              <Icon className="w-3.5 h-3.5" />
              {text}
            </button>
          ))}
        </div>
      )}

      {details && <TrackDetailsDialog track={details} onClose={() => setDetails(null)} />}
      {menu && (
        <TrackMenu
          label={bulkMenu ? tr('Actions sur {size}', { size: plural(selected.size) }) : tr('Actions : {title}', { title: menu.track.title })}
          x={menu.x}
          y={menu.y}
          onClose={closeMenu}
          items={
            bulkMenu && actions
              ? [
                  { label: tr('Lire {title}', { title: plural(selected.size) }), icon: Play, run: () => actions.playIds(selectedIds(), 'inOrder') },
                  { label: tr('Ajouter à la file'), icon: ListPlus, run: () => actions.addIdsToQueue(selectedIds()) },
                  {
                    label: tr('Ajouter à une playlist…'),
                    icon: ListPlus,
                    run: () => actions.pickPlaylistForIds(selectedIds()),
                  },
                  {
                    label: tr('Note et tags…'),
                    icon: Star,
                    run: () => actions.editPersonal(selectedIds(), tr('{size} sélectionnés', { size: plural(selected.size) })),
                  },
                ]
              : [
                  { label: tr('Lire maintenant'), icon: Play, run: () => play(menu.index) },
                  { label: tr('Ajouter à la file'), icon: ListPlus, run: () => onAddToQueue(menu.track) },
                  ...(isPhone ? [] : [{ label: tr('Ajouter à une playlist…'), icon: ListPlus, run: () => onOpenPlaylistPicker(menu.track) }]),
                  {
                    label: menu.track.is_favorite ? tr('Retirer des favoris') : tr('Ajouter aux favoris'),
                    icon: Heart,
                    run: () => onToggleFavorite(menu.track),
                  },
                  ...(actions
                    ? [{
                        label: tr('Note, tags et annotation…'),
                        icon: Star,
                        run: () => actions.editPersonal([menu.track.id], menu.track.title),
                      }]
                    : []),
                  { label: tr('Détails du morceau…'), icon: Info, run: () => setDetails(menu.track) },
                  ...(onEditMetadata && !isPhone
                    ? [{ label: tr('Modifier les tags…'), icon: Edit3, run: () => onEditMetadata(menu.track) }]
                    : []),
                  ...(onRemoveFromPlaylist && !isPhone
                    ? [
                        {
                          label: tr('Retirer de la playlist'),
                          icon: Trash2,
                          danger: true,
                          run: () => onRemoveFromPlaylist(menu.track, menu.index),
                        },
                      ]
                    : []),
                ]
          }
        />
      )}
    </>
  );
}

interface MenuItem {
  label: string;
  icon: typeof Play;
  run: () => void;
  danger?: boolean;
}

interface TrackMenuProps {
  label: string;
  x: number;
  y: number;
  items: MenuItem[];
  onClose: (giveFocusBack?: boolean) => void;
}

/** Context menu: arrows move, Enter activates, Escape or Tab closes and gives the focus back. */
function TrackMenu({ label, x, y, items, onClose }: TrackMenuProps) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => ref.current?.querySelector<HTMLElement>('[role="menuitem"]')?.focus(), []);

  const onKeyDown = (event: KeyboardEvent) => {
    const buttons = Array.from(ref.current?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? []);
    const index = buttons.indexOf(document.activeElement as HTMLElement);
    const last = buttons.length - 1;
    if (event.key === 'ArrowDown') buttons[index === last ? 0 : index + 1]?.focus();
    else if (event.key === 'ArrowUp') buttons[index <= 0 ? last : index - 1]?.focus();
    else if (event.key === 'Home') buttons[0]?.focus();
    else if (event.key === 'End') buttons[last]?.focus();
    else if (event.key === 'Escape' || event.key === 'Tab') onClose();
    else return;
    event.preventDefault();
    event.stopPropagation();
  };

  return (
    <div
      ref={ref}
      role="menu"
      aria-label={label}
      onKeyDown={onKeyDown}
      onClick={(e) => e.stopPropagation()}
      className="fixed z-50 w-52 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#181C25] py-1 shadow-xl text-xs"
      style={{ left: x, top: y }}
    >
      {items.map(({ label: text, icon: Icon, run, danger }) => (
        <button
          key={text}
          type="button"
          role="menuitem"
          tabIndex={-1}
          onClick={() => {
            // Focus goes back to the row first, so that a dialog opened next returns there too.
            onClose();
            run();
          }}
          className={`w-full flex items-center gap-2.5 px-3 py-2 text-left focus:outline-none ${
            danger
              ? 'mt-1 border-t border-slate-100 dark:border-slate-800 text-rose-600 dark:text-rose-400 hover:bg-rose-50 focus:bg-rose-50 dark:hover:bg-rose-500/10 dark:focus:bg-rose-500/10'
              : 'text-slate-800 dark:text-slate-200 hover:bg-slate-100 focus:bg-slate-100 dark:hover:bg-slate-800 dark:focus:bg-slate-800'
          }`}
        >
          <Icon className="w-3.5 h-3.5" />
          {text}
        </button>
      ))}
    </div>
  );
}
