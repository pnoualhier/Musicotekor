import { useEffect, useMemo, useState } from 'react';
import {
  ArrowLeft,
  BookMarked,
  Clock,
  Compass,
  ExternalLink,
  FolderHeart,
  Layers,
  Search,
} from 'lucide-react';
import { CultureMediaFrame } from '../../components/culture/CultureMediaFrame';
import { cultureApi } from '../../services/cultureApi';
import type {
  CultureArticle,
  CultureCollection,
  CultureGlossaryTerm,
  CultureGuidedPath,
  CultureTimelineEvent,
} from '../../types/culture';

function safeHref(url: string | null | undefined): string | null {
  if (!url || !/^https?:\/\//i.test(url)) return null;
  return url;
}

function renderSourceItem(src: { label?: string; title?: string; url?: string } | string, idx: number) {
  if (typeof src === 'string') {
    const href = safeHref(src);
    return href ? (
      <a
        key={idx}
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        className="inline-flex items-center gap-1 text-teal-600 dark:text-teal-400 hover:underline"
      >
        {src}
        <ExternalLink className="w-3 h-3" />
      </a>
    ) : (
      <span key={idx}>{src}</span>
    );
  }
  const label = src.label || src.title || src.url || 'Source';
  const href = safeHref(src.url);
  return href ? (
    <a
      key={idx}
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex items-center gap-1 text-teal-600 dark:text-teal-400 hover:underline"
    >
      {label}
      <ExternalLink className="w-3 h-3" />
    </a>
  ) : (
    <span key={idx}>{label}</span>
  );
}

/* ========================= TIMELINE ========================= */

interface TimelineProps {
  allowExternalImages: boolean;
  onError: (msg: string) => void;
}

export function CultureTimelineView({ allowExternalImages, onError }: TimelineProps) {
  const [events, setEvents] = useState<CultureTimelineEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [category, setCategory] = useState('');

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    cultureApi
      .listTimeline()
      .then((res) => {
        if (!cancelled) setEvents(res.items);
      })
      .catch((err) => {
        if (!cancelled) onError(err instanceof Error ? err.message : 'Erreur chargement chronologie');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [onError]);

  const categories = useMemo(
    () => Array.from(new Set(events.map((e) => e.category).filter((c): c is string => Boolean(c)))).sort(),
    [events]
  );

  const visible = useMemo(
    () => (category ? events.filter((e) => e.category === category) : events),
    [events, category]
  );

  if (loading) return <div className="p-6 text-sm text-slate-500">Chargement de la chronologie…</div>;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Clock className="w-4 h-4 text-teal-600 dark:text-teal-400" />
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Frise chronologique ({visible.length})
          </h2>
        </div>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] px-3 py-1.5 text-sm text-slate-800 dark:text-slate-200"
        >
          <option value="">Toutes catégories</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </div>

      {visible.length === 0 ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 text-sm text-slate-500">
          Aucun événement chronologique disponible.
        </div>
      ) : (
        <div className="relative pl-6 border-l-2 border-slate-200 dark:border-slate-800 space-y-5">
          {visible.map((ev) => (
            <article
              key={ev.id}
              className="relative rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-4 flex flex-col sm:flex-row gap-4"
            >
              <span
                className="w-3 h-3 rounded-full bg-teal-600 dark:bg-teal-400 absolute -left-[31px] top-5 ring-4 ring-[#F7F8FA] dark:ring-[#0B0D12]"
                aria-hidden="true"
              />
              {ev.image && (
                <CultureMediaFrame
                  media={ev.image}
                  title={ev.title}
                  kind="timeline"
                  sizeClass="w-20 h-20"
                  allowExternalImages={allowExternalImages}
                />
              )}
              <div className="min-w-0 flex-1 space-y-1.5">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs">
                  {ev.year !== null && (
                    <span className="font-mono-tabular font-bold text-teal-700 dark:text-teal-400 text-sm">
                      {ev.year}
                    </span>
                  )}
                  {ev.period && <span className="text-slate-500 dark:text-slate-400">{ev.period}</span>}
                  {ev.category && (
                    <span className="text-slate-500 dark:text-slate-400">· {ev.category}</span>
                  )}
                </div>
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{ev.title}</h3>
                {ev.sources.length > 0 && (
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400 pt-1">
                    {ev.sources.map((src, idx) => renderSourceItem(src, idx))}
                  </div>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

/* ========================= ENCYCLOPEDIA ========================= */

interface EncyclopediaProps {
  selectedArticleId: number | null;
  onSelectArticle: (id: number | null) => void;
  onOpenArtist: (artistId: number) => void;
  onOpenAlbum: (albumId: number) => void;
  onOpenSong: (songId: number) => void;
  onError: (msg: string) => void;
}

export function CultureEncyclopediaView({
  selectedArticleId,
  onSelectArticle,
  onOpenArtist,
  onOpenAlbum,
  onOpenSong,
  onError,
}: EncyclopediaProps) {
  const [articles, setArticles] = useState<CultureArticle[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [category, setCategory] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    cultureApi
      .listArticles(category || undefined)
      .then((res) => {
        if (!cancelled) {
          setArticles(res.items);
          setCategories(res.categories);
        }
      })
      .catch((err) => {
        if (!cancelled) onError(err instanceof Error ? err.message : 'Erreur chargement encyclopédie');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [category, onError]);

  const activeArticle = useMemo(
    () => (selectedArticleId !== null ? articles.find((a) => a.id === selectedArticleId) ?? null : null),
    [articles, selectedArticleId]
  );

  if (selectedArticleId !== null && activeArticle) {
    return (
      <div className="space-y-6 max-w-4xl">
        <button
          type="button"
          onClick={() => onSelectArticle(null)}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 dark:text-slate-400 hover:text-teal-600 dark:hover:text-teal-400"
        >
          <ArrowLeft className="w-4 h-4" />
          Retour à l’encyclopédie
        </button>

        <article className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-6 space-y-5">
          <header className="space-y-2 border-b border-slate-100 dark:border-slate-800 pb-4">
            <div className="flex flex-wrap items-center gap-2 text-xs text-teal-700 dark:text-teal-400 font-medium">
              {activeArticle.category && <span>{activeArticle.category}</span>}
              {activeArticle.period && <span>· {activeArticle.period}</span>}
              {activeArticle.reading_time && <span>· {activeArticle.reading_time}</span>}
            </div>
            <h2 className="text-2xl font-bold text-slate-900 dark:text-slate-100">{activeArticle.title}</h2>
            {activeArticle.subtitle && (
              <p className="text-sm text-slate-600 dark:text-slate-300">{activeArticle.subtitle}</p>
            )}
          </header>

          {activeArticle.summary && (
            <p className="text-sm text-slate-700 dark:text-slate-200 leading-relaxed whitespace-pre-line">
              {activeArticle.summary}
            </p>
          )}

          {activeArticle.key_dates.length > 0 && (
            <div className="rounded-lg bg-slate-50 dark:bg-slate-900/60 p-4 space-y-2">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Dates clés
              </h3>
              <ul className="space-y-1.5 text-sm text-slate-700 dark:text-slate-300">
                {activeArticle.key_dates.map((kd, idx) =>
                  typeof kd === 'string' ? (
                    <li key={idx}>{kd}</li>
                  ) : (
                    <li key={idx}>
                      {kd.year !== undefined && (
                        <strong className="font-mono-tabular text-teal-700 dark:text-teal-400 mr-2">
                          {kd.year}
                        </strong>
                      )}
                      {kd.label || kd.text || ''}
                    </li>
                  )
                )}
              </ul>
            </div>
          )}

          {activeArticle.sections.map((sec, idx) => (
            <section key={idx} className="space-y-2">
              {(sec.title || sec.heading) && (
                <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">
                  {sec.title || sec.heading}
                </h3>
              )}
              {(sec.content || sec.body || sec.text) && (
                <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed whitespace-pre-line">
                  {sec.content || sec.body || sec.text}
                </p>
              )}
              {sec.paragraphs?.map((p, pIdx) => (
                <p key={pIdx} className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
                  {p}
                </p>
              ))}
            </section>
          ))}

          {(activeArticle.related_artists.length > 0 ||
            activeArticle.related_albums.length > 0 ||
            activeArticle.related_songs.length > 0) && (
            <div className="border-t border-slate-100 dark:border-slate-800 pt-4 space-y-3">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Entités liées dans le catalogue
              </h3>
              <div className="flex flex-wrap gap-2">
                {activeArticle.related_artists.map((ar) => (
                  <button
                    key={`ar-${ar.id}`}
                    type="button"
                    onClick={() => onOpenArtist(ar.id)}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:border-teal-500/60 hover:text-teal-700 dark:hover:text-teal-300"
                  >
                    Artiste : {ar.name}
                  </button>
                ))}
                {activeArticle.related_albums.map((al) => (
                  <button
                    key={`al-${al.id}`}
                    type="button"
                    onClick={() => onOpenAlbum(al.id)}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:border-teal-500/60 hover:text-teal-700 dark:hover:text-teal-300"
                  >
                    Album : {al.title}
                  </button>
                ))}
                {activeArticle.related_songs.map((sg) => (
                  <button
                    key={`sg-${sg.id}`}
                    type="button"
                    onClick={() => onOpenSong(sg.id)}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:border-teal-500/60 hover:text-teal-700 dark:hover:text-teal-300"
                  >
                    Chanson : {sg.title}
                  </button>
                ))}
              </div>
            </div>
          )}

          {activeArticle.sources.length > 0 && (
            <div className="border-t border-slate-100 dark:border-slate-800 pt-4 space-y-1.5">
              <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Sources et références
              </h3>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-500 dark:text-slate-400">
                {activeArticle.sources.map((src, idx) => renderSourceItem(src, idx))}
              </div>
            </div>
          )}
        </article>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <BookMarked className="w-4 h-4 text-teal-600 dark:text-teal-400" />
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
            Encyclopédie musicale ({articles.length})
          </h2>
        </div>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] px-3 py-1.5 text-sm text-slate-800 dark:text-slate-200"
        >
          <option value="">Toutes catégories</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
      </div>

      {loading ? (
        <div className="p-6 text-sm text-slate-500">Chargement des articles…</div>
      ) : articles.length === 0 ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 text-sm text-slate-500">
          Aucun article trouvé.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {articles.map((art) => (
            <button
              key={art.id}
              type="button"
              onClick={() => onSelectArticle(art.id)}
              className="text-left rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] hover:border-teal-500/60 p-5 space-y-2 transition-colors"
            >
              <div className="flex flex-wrap items-center gap-2 text-xs text-teal-700 dark:text-teal-400 font-medium">
                {art.category && <span>{art.category}</span>}
                {art.period && <span>· {art.period}</span>}
                {art.reading_time && <span>· {art.reading_time}</span>}
              </div>
              <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">{art.title}</h3>
              {art.subtitle && (
                <p className="text-xs text-slate-600 dark:text-slate-400 line-clamp-2">{art.subtitle}</p>
              )}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/* ========================= GLOSSARY ========================= */

export function CultureGlossaryView({ onError }: { onError: (msg: string) => void }) {
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState('');
  const [terms, setTerms] = useState<CultureGlossaryTerm[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    const timer = window.setTimeout(() => {
      cultureApi
        .listGlossary({ search: search.trim() || undefined, category: category || undefined })
        .then((res) => {
          if (!cancelled) {
            setTerms(res.items);
            setCategories(res.categories);
          }
        })
        .catch((err) => {
          if (!cancelled) onError(err instanceof Error ? err.message : 'Erreur chargement glossaire');
        })
        .finally(() => {
          if (!cancelled) setLoading(false);
        });
    }, 150);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [search, category, onError]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[220px] max-w-sm">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Rechercher un terme…"
            className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] pl-9 pr-3 py-1.5 text-sm text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
        </div>
        <select
          value={category}
          onChange={(e) => setCategory(e.target.value)}
          className="rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] px-3 py-1.5 text-sm text-slate-800 dark:text-slate-200"
        >
          <option value="">Toutes catégories</option>
          {categories.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <span className="ml-auto text-xs text-slate-500 dark:text-slate-400 tabular-nums">
          {terms.length} terme(s)
        </span>
      </div>

      {loading ? (
        <div className="p-6 text-sm text-slate-500">Chargement du glossaire…</div>
      ) : terms.length === 0 ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 text-sm text-slate-500">
          Aucun terme trouvé.
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {terms.map((t) => (
            <article
              key={t.id}
              className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-5 space-y-2.5"
            >
              <div className="flex items-start justify-between gap-2">
                <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100 flex items-center gap-2">
                  <Layers className="w-4 h-4 text-teal-600 dark:text-teal-400 shrink-0" />
                  {t.term}
                </h3>
                {t.category && (
                  <span className="text-[11px] text-slate-500 dark:text-slate-400 shrink-0">
                    {t.category}
                  </span>
                )}
              </div>
              <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">{t.definition}</p>
              {t.everyday_meaning && (
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  <strong className="text-slate-800 dark:text-slate-200">Sens courant :</strong>{' '}
                  {t.everyday_meaning}
                </p>
              )}
              {t.song_meaning && (
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  <strong className="text-slate-800 dark:text-slate-200">En chanson :</strong>{' '}
                  {t.song_meaning}
                </p>
              )}
              {t.examples.length > 0 && (
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Exemples :{' '}
                  {t.examples
                    .map((ex) =>
                      typeof ex === 'string'
                        ? ex
                        : [ex.title, ex.artist].filter(Boolean).join(' — ')
                    )
                    .filter(Boolean)
                    .join(' · ')}
                </p>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

/* ========================= GUIDED PATHS ========================= */

export function CulturePathsView({ onError }: { onError: (msg: string) => void }) {
  const [paths, setPaths] = useState<CultureGuidedPath[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    cultureApi
      .listGuidedPaths()
      .then((res) => {
        if (!cancelled) {
          setPaths(res.items);
          if (res.items.length > 0) setSelectedId((prev) => prev ?? res.items[0].id);
        }
      })
      .catch((err) => {
        if (!cancelled) onError(err instanceof Error ? err.message : 'Erreur chargement parcours');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [onError]);

  if (loading) return <div className="p-6 text-sm text-slate-500">Chargement des parcours guidés…</div>;
  if (paths.length === 0) {
    return (
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 text-sm text-slate-500">
        Aucun parcours guidé disponible.
      </div>
    );
  }

  const active = paths.find((p) => p.id === selectedId) ?? paths[0];

  return (
    <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
      <div className="space-y-2.5">
        {paths.map((p) => {
          const isSelected = p.id === active.id;
          return (
            <button
              key={p.id}
              type="button"
              onClick={() => setSelectedId(p.id)}
              className={`w-full text-left rounded-xl border p-4 transition-colors ${
                isSelected
                  ? 'border-teal-500 bg-teal-50/70 dark:bg-teal-500/10'
                  : 'border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] hover:border-slate-300 dark:hover:border-slate-700'
              }`}
            >
              <div className="flex items-center gap-2 text-xs text-teal-700 dark:text-teal-400 font-medium">
                <Compass className="w-3.5 h-3.5" />
                <span>{p.theme_label || 'Parcours'}</span>
                {p.duration_label && <span>· {p.duration_label}</span>}
              </div>
              <p className="text-sm font-semibold text-slate-900 dark:text-slate-100 mt-1">{p.title}</p>
              {p.subtitle && (
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 line-clamp-2">{p.subtitle}</p>
              )}
            </button>
          );
        })}
      </div>

      <div className="lg:col-span-2 rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-6 space-y-5">
        <div className="space-y-1">
          <p className="text-xs font-medium text-teal-700 dark:text-teal-400">
            {[active.theme_label, active.duration_label, `${active.steps.length} étape(s)`]
              .filter(Boolean)
              .join(' · ')}
          </p>
          <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100">{active.title}</h2>
          {active.introduction && (
            <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed pt-2">
              {active.introduction}
            </p>
          )}
        </div>

        <ol className="space-y-3">
          {active.steps.map((step, idx) => (
            <li
              key={idx}
              className="rounded-lg border border-slate-200/80 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-4 space-y-1.5"
            >
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-mono-tabular font-bold text-teal-700 dark:text-teal-400">
                  Étape {idx + 1}
                </span>
                {step.period && <span className="text-slate-500 dark:text-slate-400">· {step.period}</span>}
              </div>
              {step.title && (
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{step.title}</h3>
              )}
              {(step.summary || step.body || step.note) && (
                <p className="text-sm text-slate-700 dark:text-slate-300 leading-relaxed">
                  {step.summary || step.body || step.note}
                </p>
              )}
              {step.keyIdea && (
                <p className="text-xs text-slate-600 dark:text-slate-400">
                  <strong className="text-slate-800 dark:text-slate-200">Idée clé :</strong> {step.keyIdea}
                </p>
              )}
              {step.listeningTip && (
                <p className="text-xs text-teal-700 dark:text-teal-400">
                  À écouter : {step.listeningTip}
                </p>
              )}
            </li>
          ))}
        </ol>

        {active.conclusion && (
          <div className="border-t border-slate-100 dark:border-slate-800 pt-4">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400 mb-1">
              Pour aller plus loin
            </h3>
            <p className="text-sm text-slate-600 dark:text-slate-300 leading-relaxed">{active.conclusion}</p>
          </div>
        )}
      </div>
    </div>
  );
}

/* ========================= COLLECTIONS ========================= */

export function CultureCollectionsView({ onError }: { onError: (msg: string) => void }) {
  const [collections, setCollections] = useState<CultureCollection[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    cultureApi
      .listCollections()
      .then((res) => {
        if (!cancelled) setCollections(res.items);
      })
      .catch((err) => {
        if (!cancelled) onError(err instanceof Error ? err.message : 'Erreur chargement collections');
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [onError]);

  if (loading) return <div className="p-6 text-sm text-slate-500">Chargement des collections…</div>;

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-2">
        <FolderHeart className="w-4 h-4 text-teal-600 dark:text-teal-400" />
        <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">
          Collections éditoriales ({collections.length})
        </h2>
      </div>
      <p className="text-xs text-slate-500 dark:text-slate-400">
        Métadonnées des collections importées depuis Chansonor. Les règles de filtrage dynamiques JS
        du site d’origine ne sont pas exécutées côté serveur afin de préserver la sécurité locale.
      </p>
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {collections.map((c) => (
          <article
            key={c.id}
            className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-5 space-y-2"
          >
            <h3 className="text-base font-semibold text-slate-900 dark:text-slate-100">{c.title}</h3>
            {c.subtitle && <p className="text-xs font-medium text-teal-700 dark:text-teal-400">{c.subtitle}</p>}
            {c.description && <p className="text-xs text-slate-600 dark:text-slate-400">{c.description}</p>}
          </article>
        ))}
      </div>
    </div>
  );
}
