import { useEffect, useRef } from 'react';
import { tr } from '../i18n';
import { isPhone } from '../utils/phone';
import {
  BookOpen,
  Compass,
  Disc3,
  FileQuestion,
  Heart,
  Home,
  Info,
  ListMusic,
  Mic2,
  Moon,
  Music2,
  Settings,
  Sun,
  Tag,
} from 'lucide-react';
import type { NavSection, WatcherStatus } from '../types/musicotheque';

interface SidebarProps {
  /** Narrow screens: the menu covers the page when it is open. */
  open?: boolean;
  onClose?: () => void;
  activeSection: NavSection;
  onSelect: (section: NavSection) => void;
  theme: 'dark' | 'light';
  onToggleTheme: () => void;
  wsConnected: boolean;
  watcherStatus: WatcherStatus | null;
  favoritesCount: number;
  playlistsCount: number;
  missingCount: number;
}

const NAV_ITEMS: Array<{ id: NavSection; label: string; icon: typeof Home }> = [
  { id: 'home', label: tr('Accueil'), icon: Home },
  { id: 'music', label: tr('Toute la musique'), icon: Music2 },
  { id: 'artists', label: tr('Artistes'), icon: Mic2 },
  { id: 'albums', label: tr('Albums'), icon: Disc3 },
  { id: 'genres', label: tr('Genres'), icon: Tag },
  { id: 'playlists', label: tr('Playlists'), icon: ListMusic },
  { id: 'favorites', label: tr('Favoris'), icon: Heart },
  { id: 'missing', label: tr('Fichiers absents'), icon: FileQuestion },
  { id: 'culture', label: tr('Culture'), icon: BookOpen },
  { id: 'discovery', label: tr('Discovery'), icon: Compass },
  { id: 'settings', label: tr('Paramètres'), icon: Settings },
  { id: 'system', label: tr('Système'), icon: Info },
];

const COMPUTER_ONLY = new Set<NavSection>(['missing', 'settings', 'system']);

export function Sidebar({
  open = false,
  onClose,
  activeSection,
  onSelect,
  theme,
  onToggleTheme,
  wsConnected,
  watcherStatus,
  favoritesCount,
  playlistsCount,
  missingCount,
}: SidebarProps) {
  const watcherActiveCount = watcherStatus?.watched_locations.filter((w) => w.active).length ?? 0;

  const menu = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!open) return undefined;
    const before = document.activeElement as HTMLElement | null;
    menu.current?.querySelector<HTMLElement>('[aria-current="page"]')?.focus();
    const onKey = (event: KeyboardEvent) => event.key === 'Escape' && onClose?.();
    window.addEventListener('keydown', onKey);
    return () => {
      window.removeEventListener('keydown', onKey);
      before?.focus();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  return (
    <>
    {open && <div aria-hidden="true" onClick={onClose} className="md:hidden fixed inset-0 z-40 bg-slate-950/50" />}
    <aside ref={menu} className={`${open ? 'flex' : 'hidden'} md:flex max-md:fixed max-md:inset-y-0 max-md:left-0 max-md:z-50 w-60 shrink-0 flex-col border-r border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#0F1218] select-none`}>
      <div className="px-5 h-16 flex items-center border-b border-slate-200/80 dark:border-slate-800/70">
        <button
          type="button"
          onClick={() => onSelect('home')}
          className="text-lg font-bold tracking-tight text-slate-900 dark:text-slate-100 whitespace-nowrap"
        >
          Musicothèque
        </button>
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-1" aria-label={tr('Navigation principale')}>
        {NAV_ITEMS.filter((item) => !(isPhone && COMPUTER_ONLY.has(item.id)) && (item.id !== 'missing' || missingCount > 0 || activeSection === 'missing')).map((item) => {
          const Icon = item.icon;
          const active = activeSection === item.id;
          const count =
            item.id === 'favorites'
              ? favoritesCount
              : item.id === 'playlists'
                ? playlistsCount
                : item.id === 'missing'
                  ? missingCount
                  : null;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelect(item.id)}
              aria-current={active ? 'page' : undefined}
              className={`w-full flex items-center justify-between gap-2.5 px-3 py-2 max-md:py-2.5 rounded-lg text-sm font-medium transition-colors whitespace-nowrap ${
                active
                  ? 'bg-teal-50 dark:bg-teal-500/15 text-teal-700 dark:text-teal-300'
                  : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/60 hover:text-slate-900 dark:hover:text-slate-100'
              }`}
            >
              <span className="flex items-center gap-3 min-w-0">
                <Icon className="w-4 h-4 shrink-0" strokeWidth={1.9} />
                <span className="truncate">{item.label}</span>
              </span>
              {count !== null && count > 0 && (
                <span className="text-xs tabular-nums text-slate-400 dark:text-slate-500">
                  {count}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      <div className="px-4 py-3 border-t border-slate-200/80 dark:border-slate-800/70 space-y-2.5">
        <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
          <span className="flex items-center gap-2 min-w-0">
            <span
              className={`w-2 h-2 rounded-full shrink-0 ${
                !wsConnected
                  ? 'bg-rose-500'
                  : watcherStatus?.inotify_warning
                    ? 'bg-amber-500'
                    : watcherStatus?.running
                      ? 'bg-teal-500'
                      : 'bg-slate-400'
              }`}
              aria-hidden="true"
            />
            <span className="truncate">
              {!wsConnected
                ? tr('Backend hors ligne')
                : watcherStatus?.running
                  ? tr('Surveillance ({watcherActiveCount})', { watcherActiveCount })
                  : tr('Surveillance arrêtée')}
            </span>
          </span>
        </div>

        <button
          type="button"
          onClick={onToggleTheme}
          className="w-full flex items-center justify-center gap-2 px-3 py-1.5 rounded-md border border-slate-200 dark:border-slate-700/80 text-xs font-medium text-slate-700 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors whitespace-nowrap"
        >
          {theme === 'dark' ? (
            <>
              <Sun className="w-3.5 h-3.5" />{tr('Thème clair')}</>
          ) : (
            <>
              <Moon className="w-3.5 h-3.5" />{tr('Thème sombre')}</>
          )}
        </button>
      </div>
    </aside>
    </>
  );
}
