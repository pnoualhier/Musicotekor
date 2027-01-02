import { tr, locale } from '../../i18n';
import {
  BookMarked,
  Clock,
  Compass,
  Disc3,
  Download,
  FolderHeart,
  GitCompare,
  Layers,
  Mic2,
  Music2,
  RefreshCw,
  Sparkles,
} from 'lucide-react';
import { parseServerDate, percent } from '../../utils/format';
import type { CultureStats, CultureTab } from '../../types/culture';

interface CultureHomeViewProps {
  stats: CultureStats | null;
  loading: boolean;
  importing: boolean;
  onImport: () => void;
  onRunMatching: () => void;
  matching: boolean;
  onNavigateTab: (tab: CultureTab, preset?: { analyzedOnly?: boolean; localOnly?: boolean }) => void;
}

function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = parseServerDate(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(locale(), { dateStyle: 'medium', timeStyle: 'short' });
}

export function CultureHomeView({
  stats,
  loading,
  importing,
  onImport,
  onRunMatching,
  matching,
  onNavigateTab,
}: CultureHomeViewProps) {
  if (loading && !stats) {
    return (
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 text-sm text-slate-500 dark:text-slate-400">{tr('Chargement du catalogue culturel…')}</div>
    );
  }

  if (!stats || !stats.catalog_loaded) {
    return (
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 max-w-2xl">
        <div className="flex items-start gap-4">
          <div className="p-3 rounded-xl bg-teal-50 dark:bg-teal-500/15 text-teal-600 dark:text-teal-400 shrink-0">
            <BookMarked className="w-6 h-6" />
          </div>
          <div className="space-y-3">
            <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">{tr('Catalogue Chansonor non encore importé')}</h2>
            <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">{tr('Importez le catalogue éditorial local de Chansonor dans la base Musicothèque pour explorer artistes, albums, chansons, analyses, encyclopédie, glossaire, chronologie et parcours guidés — reliés directement à vos fichiers audio locaux en lecture seule.')}</p>
            <p className="text-xs text-slate-500 dark:text-slate-400">{tr('Aucune parole protégée n’est importée, aucune image externe n’est téléchargée automatiquement et vos fichiers audio ne sont jamais modifiés.')}</p>
            <button
              type="button"
              onClick={onImport}
              disabled={importing}
              className="computer-only inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 text-white text-sm font-medium transition-colors"
            >
              {importing ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
              {importing ? tr('Importation en cours…') : tr('Importer le catalogue Chansonor')}
            </button>
          </div>
        </div>
      </div>
    );
  }

  const statCards: Array<{
    label: string;
    value: number;
    sub: string;
    icon: typeof Mic2;
    tab: CultureTab;
    preset?: { analyzedOnly?: boolean; localOnly?: boolean };
  }> = [
    { label: tr('Artistes'), value: stats.artists, sub: tr('{regions} régions', { regions: stats.regions.length }), icon: Mic2, tab: 'artists' },
    { label: tr('Albums'), value: stats.albums, sub: tr('Discographie de référence'), icon: Disc3, tab: 'albums' },
    { label: tr('Chansons'), value: stats.songs, sub: tr('{matched_songs} présentes en local', { matched_songs: stats.matched_songs }), icon: Music2, tab: 'songs' },
    {
      label: tr('Analyses détaillées'),
      value: stats.songs_with_analysis,
      sub: tr('Sans paroles protégées'),
      icon: Sparkles,
      tab: 'songs',
      preset: { analyzedOnly: true },
    },
    { label: tr('Articles'), value: stats.articles, sub: tr('Encyclopédie musicale'), icon: BookMarked, tab: 'encyclopedia' },
    { label: tr('Termes'), value: stats.glossary_terms, sub: tr('Glossaire thématique'), icon: Layers, tab: 'glossary' },
    { label: tr('Événements'), value: stats.timeline_events, sub: tr('Chronologie historique'), icon: Clock, tab: 'timeline' },
    { label: tr('Parcours guidés'), value: stats.guided_paths, sub: tr('{collections} collections', { collections: stats.collections }), icon: Compass, tab: 'paths' },
  ];

  const last = stats.last_import;
  const localRatio = stats.songs > 0 ? Math.round((stats.matched_songs / stats.songs) * 100) : 0;

  return (
    <div className="space-y-6">
      {/* Intro & actions */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1 max-w-2xl">
          <h2 className="text-lg font-semibold text-slate-900 dark:text-slate-100">{tr('Espace Culture musicale · Chansonor')}</h2>
          <p className="text-sm text-slate-600 dark:text-slate-400">{tr('Le catalogue culturel reste consultable hors ligne indépendamment de vos fichiers. Les titres présents sur vos disques peuvent être lancés directement dans le lecteur Musicothèque.')}</p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onRunMatching}
            disabled={matching}
            className="computer-only inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-60 transition-colors"
          >
            <GitCompare className={`w-3.5 h-3.5 ${matching ? 'animate-spin' : ''}`} />
            {matching ? tr('Analyse des liens…') : tr('Actualiser les correspondances')}
          </button>
          <button
            type="button"
            onClick={onImport}
            disabled={importing}
            className="computer-only inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 text-white text-xs font-medium transition-colors"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${importing ? 'animate-spin' : ''}`} />
            {importing ? tr('Mise à jour…') : tr('Réimporter Chansonor')}
          </button>
        </div>
      </div>

      {/* Stat cards */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3.5">
        {statCards.map((card) => {
          const Icon = card.icon;
          return (
            <button
              key={card.label}
              type="button"
              onClick={() => onNavigateTab(card.tab, card.preset)}
              className="text-left rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] hover:border-teal-500/60 dark:hover:border-teal-500/50 p-4 transition-colors group"
            >
              <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                <span className="text-xs font-medium">{card.label}</span>
                <Icon className="w-4 h-4 group-hover:text-teal-600 dark:group-hover:text-teal-400 transition-colors" />
              </div>
              <p className="mt-2 text-2xl font-bold tabular-nums text-slate-900 dark:text-slate-100">
                {card.value.toLocaleString(locale())}
              </p>
              <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400 truncate">{card.sub}</p>
            </button>
          );
        })}
      </div>

      {/* Local linkage + import summary */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-5 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Rapprochement avec la bibliothèque locale')}</h3>
            <button
              type="button"
              onClick={() => onNavigateTab('matches')}
              className="computer-only text-xs font-medium text-teal-600 dark:text-teal-400 hover:underline"
            >{tr('Gérer les liens')}</button>
          </div>
          <div className="space-y-2">
            <div className="flex items-center justify-between text-xs text-slate-600 dark:text-slate-300">
              <span>{tr('Chansons reliées à un fichier local')}</span>
              <span className="font-mono-tabular font-semibold">
                {stats.matched_songs} / {stats.songs} ({percent(localRatio)})
              </span>
            </div>
            <div className="h-2 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
              <div
                className="h-full bg-teal-600 dark:bg-teal-500 rounded-full transition-all"
                style={{ width: `${Math.min(100, Math.max(0, localRatio))}%` }}
              />
            </div>
          </div>
          <div className="grid grid-cols-3 gap-2 pt-1 text-center">
            <div className="rounded-lg bg-slate-50 dark:bg-slate-900/70 p-2.5">
              <p className="text-lg font-bold tabular-nums text-emerald-700 dark:text-emerald-400">
                {stats.certain_links}
              </p>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">{tr('Certains')}</p>
            </div>
            <div className="rounded-lg bg-slate-50 dark:bg-slate-900/70 p-2.5">
              <p className="text-lg font-bold tabular-nums text-sky-700 dark:text-sky-400">
                {stats.probable_links}
              </p>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">{tr('Probables')}</p>
            </div>
            <div className="rounded-lg bg-slate-50 dark:bg-slate-900/70 p-2.5">
              <p className="text-lg font-bold tabular-nums text-amber-700 dark:text-amber-400">
                {stats.ambiguous_links}
              </p>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">{tr('Ambigus')}</p>
            </div>
          </div>
          {stats.ambiguous_links > 0 && (
            <button
              type="button"
              onClick={() => onNavigateTab('matches')}
              className="computer-only w-full rounded-lg border border-amber-300 dark:border-amber-700/70 bg-amber-50 dark:bg-amber-500/10 px-3 py-2 text-xs text-amber-800 dark:text-amber-200 font-medium text-left hover:bg-amber-100 dark:hover:bg-amber-500/20"
            >{tr('{ambiguous_links} correspondance(s) ambiguë(s) en attente de validation manuelle →', { ambiguous_links: stats.ambiguous_links })}</button>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Traçabilité & dernier import')}</h3>
            <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400">{tr('{reusable_media_records} / {media_records} médias réutilisables', { reusable_media_records: stats.reusable_media_records, media_records: stats.media_records })}</span>
          </div>
          {last ? (
            <div className="space-y-3 text-xs">
              <div className="flex items-center justify-between text-slate-500 dark:text-slate-400">
                <span>{tr('Source : {source_project}', { source_project: last.source_project })}</span>
                <span className="tabular-nums">{formatDate(last.finished_at || last.started_at)}</span>
              </div>
              <div className="grid grid-cols-3 gap-2">
                <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 px-3 py-2">
                  <p className="text-slate-500 dark:text-slate-400">{tr('Ajoutés')}</p>
                  <p className="text-sm font-semibold tabular-nums text-slate-900 dark:text-slate-100">{last.inserted}</p>
                </div>
                <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 px-3 py-2">
                  <p className="text-slate-500 dark:text-slate-400">{tr('Mis à jour')}</p>
                  <p className="text-sm font-semibold tabular-nums text-slate-900 dark:text-slate-100">{last.updated}</p>
                </div>
                <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 px-3 py-2">
                  <p className="text-slate-500 dark:text-slate-400">{tr('Inchangés')}</p>
                  <p className="text-sm font-semibold tabular-nums text-slate-900 dark:text-slate-100">{last.unchanged}</p>
                </div>
                <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 px-3 py-2">
                  <p className="text-slate-500 dark:text-slate-400">{tr('Incomplets')}</p>
                  <p className="text-sm font-semibold tabular-nums text-amber-700 dark:text-amber-400">{last.incomplete}</p>
                </div>
                <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 px-3 py-2">
                  <p className="text-slate-500 dark:text-slate-400">{tr('Rejetés')}</p>
                  <p className="text-sm font-semibold tabular-nums text-rose-700 dark:text-rose-400">{last.rejected}</p>
                </div>
                <div className="rounded-lg border border-slate-200/80 dark:border-slate-800 px-3 py-2">
                  <p className="text-slate-500 dark:text-slate-400">{tr('Ambigus')}</p>
                  <p className="text-sm font-semibold tabular-nums text-slate-700 dark:text-slate-300">{last.ambiguous}</p>
                </div>
              </div>
            </div>
          ) : (
            <p className="text-xs text-slate-500 dark:text-slate-400">{tr('Aucun rapport d’import disponible.')}</p>
          )}
        </div>
      </div>

      {/* Shortcuts */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
        <button
          type="button"
          onClick={() => onNavigateTab('songs', { localOnly: true })}
          className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] hover:border-teal-500/50 p-4 text-left flex items-start gap-3"
        >
          <Music2 className="w-5 h-5 text-teal-600 dark:text-teal-400 shrink-0 mt-0.5" />
          <span>
            <span className="block text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Chansons écoutables en local')}</span>
            <span className="block text-xs text-slate-500 dark:text-slate-400 mt-0.5">{tr('Filtrer le catalogue sur les titres déjà présents sur vos disques.')}</span>
          </span>
        </button>
        <button
          type="button"
          onClick={() => onNavigateTab('timeline')}
          className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] hover:border-teal-500/50 p-4 text-left flex items-start gap-3"
        >
          <Clock className="w-5 h-5 text-teal-600 dark:text-teal-400 shrink-0 mt-0.5" />
          <span>
            <span className="block text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Frise chronologique')}</span>
            <span className="block text-xs text-slate-500 dark:text-slate-400 mt-0.5">{tr('Explorer les {timeline_events} repères historiques de la chanson francophone.', { timeline_events: stats.timeline_events })}</span>
          </span>
        </button>
        <button
          type="button"
          onClick={() => onNavigateTab('collections')}
          className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] hover:border-teal-500/50 p-4 text-left flex items-start gap-3"
        >
          <FolderHeart className="w-5 h-5 text-teal-600 dark:text-teal-400 shrink-0 mt-0.5" />
          <span>
            <span className="block text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Collections éditoriales')}</span>
            <span className="block text-xs text-slate-500 dark:text-slate-400 mt-0.5">{tr('Consulter les {collections} sélections thématiques du catalogue.', { collections: stats.collections })}</span>
          </span>
        </button>
      </div>
    </div>
  );
}
