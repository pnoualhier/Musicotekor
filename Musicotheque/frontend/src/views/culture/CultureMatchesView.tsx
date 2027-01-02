import { tr } from '../../i18n';
import { percent } from '../../utils/format';
import { useEffect, useState } from 'react';
import { Check, Download, GitCompare, Link2, RefreshCw, Trash2, X } from 'lucide-react';
import { api } from '../../services/api';
import { cultureApi } from '../../services/cultureApi';
import type { CultureMatchRow, CultureSongSummary, CultureStats } from '../../types/culture';
import type { Track } from '../../types/musicotheque';

interface CultureMatchesViewProps {
  stats: CultureStats | null;
  importing: boolean;
  matching: boolean;
  onImport: () => void;
  onRunMatching: () => void;
  onOpenSong: (songId: number) => void;
  onChanged: () => void;
  onNotify: (tone: 'info' | 'success' | 'warning' | 'error', title: string, detail?: string) => void;
  onError: (msg: string) => void;
  refreshToken: number;
}

const FILTERS: Array<{ id: string; label: string }> = [
  { id: 'all', label: tr('Tous') },
  { id: 'ambiguous', label: tr('Ambigus') },
  { id: 'probable', label: tr('Probables') },
  { id: 'certain', label: tr('Certains') },
  { id: 'manual_confirmed', label: tr('Confirmés') },
  { id: 'manual_rejected', label: tr('Rejetés') },
];

const BADGE_MAP: Record<CultureMatchRow['confidence_level'], string> = {
  certain: 'text-emerald-700 dark:text-emerald-400',
  probable: 'text-sky-700 dark:text-sky-400',
  ambiguous: 'text-amber-700 dark:text-amber-400',
  manual_confirmed: 'text-teal-700 dark:text-teal-400',
  manual_rejected: 'text-rose-700 dark:text-rose-400',
};

const LABEL_MAP: Record<CultureMatchRow['confidence_level'], string> = {
  certain: tr('Certain'),
  probable: tr('Probable'),
  ambiguous: tr('Ambigu'),
  manual_confirmed: tr('Validé'),
  manual_rejected: tr('Rejeté'),
};

export function CultureMatchesView({
  stats,
  importing,
  matching,
  onImport,
  onRunMatching,
  onOpenSong,
  onChanged,
  onNotify,
  onError,
  refreshToken,
}: CultureMatchesViewProps) {
  const [confidence, setConfidence] = useState('ambiguous');
  const [rows, setRows] = useState<CultureMatchRow[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);

  // Manual link builder
  const [songQuery, setSongQuery] = useState('');
  const [songCandidates, setSongCandidates] = useState<CultureSongSummary[]>([]);
  const [selectedSong, setSelectedSong] = useState<CultureSongSummary | null>(null);

  const [trackQuery, setTrackQuery] = useState('');
  const [trackCandidates, setTrackCandidates] = useState<Track[]>([]);
  const [selectedTrack, setSelectedTrack] = useState<Track | null>(null);

  const [versionLabel, setVersionLabel] = useState('');
  const [notes, setNotes] = useState('');
  const [savingLink, setSavingLink] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    cultureApi
      .listMatches({
        confidence: confidence === 'all' ? undefined : confidence,
        limit: 100,
      })
      .then((res) => {
        if (!cancelled) {
          setRows(res.items);
          setTotal(res.total);
        }
      })
      .catch((err) => {
        if (!cancelled) onError(err instanceof Error ? err.message : tr('Erreur chargement correspondances'));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [confidence, onError, refreshToken]);

  useEffect(() => {
    const q = songQuery.trim();
    if (!q || selectedSong?.title === q) {
      setSongCandidates([]);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      cultureApi
        .listSongs({ search: q, limit: 6 })
        .then((res) => {
          if (!cancelled) setSongCandidates(res.items);
        })
        .catch(() => {
          if (!cancelled) setSongCandidates([]);
        });
    }, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [songQuery, selectedSong]);

  useEffect(() => {
    const q = trackQuery.trim();
    if (!q || selectedTrack?.title === q) {
      setTrackCandidates([]);
      return;
    }
    let cancelled = false;
    const timer = window.setTimeout(() => {
      api
        .getTracks({ search: q, sort_by: 'relevance', limit: 6 })
        .then((res) => {
          if (!cancelled) setTrackCandidates(res.items);
        })
        .catch(() => {
          if (!cancelled) setTrackCandidates([]);
        });
    }, 180);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [trackQuery, selectedTrack]);

  const handleDecision = async (linkId: number, level: 'manual_confirmed' | 'manual_rejected') => {
    try {
      await cultureApi.updateMatch(linkId, level);
      onNotify('success', level === 'manual_confirmed' ? tr('Lien confirmé') : tr('Lien rejeté'));
      onChanged();
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Erreur mise à jour lien'));
    }
  };

  const handleDelete = async (linkId: number) => {
    try {
      await cultureApi.deleteMatch(linkId);
      onNotify('info', tr('Lien supprimé'));
      onChanged();
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Erreur suppression lien'));
    }
  };

  const handleCreateManual = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSong || !selectedTrack) return;
    setSavingLink(true);
    try {
      await cultureApi.createManualLink(
        selectedSong.id,
        selectedTrack.id,
        versionLabel.trim() || undefined,
        notes.trim() || undefined
      );
      onNotify('success', tr('Lien manuel créé'), `${selectedSong.title} ↔ ${selectedTrack.title}`);
      setSelectedSong(null);
      setSelectedTrack(null);
      setSongQuery('');
      setTrackQuery('');
      setVersionLabel('');
      setNotes('');
      onChanged();
    } catch (err) {
      onError(err instanceof Error ? err.message : tr('Création du lien impossible'));
    } finally {
      setSavingLink(false);
    }
  };

  const last = stats?.last_import;

  return (
    <div className="space-y-6">
      {/* Import & matching actions */}
      <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1">
          <h2 className="text-base font-semibold text-slate-900 dark:text-slate-100">{tr('Import Chansonor et rapprochement local')}</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400">{tr('Les liens validés ou rejetés manuellement sont préservés lors des réanalyses automatiques. Les correspondances ambiguës ne sont jamais confirmées automatiquement.')}</p>
          {last && (
            <p className="text-xs text-slate-600 dark:text-slate-300 tabular-nums pt-1">{tr('Dernier import : {inserted} ajouté(s) · {updated} mis à jour · {unchanged} inchangé(s) · {incomplete} incomplet(s) · {rejected} rejeté(s)', { inserted: last.inserted, updated: last.updated, unchanged: last.unchanged, incomplete: last.incomplete, rejected: last.rejected })}</p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={onRunMatching}
            disabled={matching}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-60"
          >
            <GitCompare className={`w-3.5 h-3.5 ${matching ? 'animate-spin' : ''}`} />
            {matching ? tr('Analyse…') : tr('Relancer le matching')}
          </button>
          <button
            type="button"
            onClick={onImport}
            disabled={importing}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-60 text-white text-xs font-medium"
          >
            {importing ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
            {importing ? tr('Import…') : tr('Réimporter Chansonor')}
          </button>
        </div>
      </div>

      {/* Manual link form */}
      <form
        onSubmit={handleCreateManual}
        className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-5 space-y-4"
      >
        <div className="flex items-center gap-2">
          <Link2 className="w-4 h-4 text-teal-600 dark:text-teal-400" />
          <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Associer manuellement une chanson culturelle à un fichier local')}</h3>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="space-y-1.5 relative">
            <label className="text-xs font-medium text-slate-600 dark:text-slate-400">{tr('Chanson culturelle (Chansonor)')}</label>
            <input
              type="search"
              value={songQuery}
              onChange={(e) => {
                setSongQuery(e.target.value);
                setSelectedSong(null);
              }}
              placeholder={tr('Rechercher une œuvre…')}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0F1218] px-3 py-1.5 text-sm text-slate-900 dark:text-slate-100"
            />
            {songCandidates.length > 0 && !selectedSong && (
              <div className="absolute left-0 right-0 z-20 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#151922] shadow-lg divide-y divide-slate-100 dark:divide-slate-800 max-h-48 overflow-y-auto">
                {songCandidates.map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => {
                      setSelectedSong(s);
                      setSongQuery(s.title);
                      setSongCandidates([]);
                    }}
                    className="w-full px-3 py-2 text-left text-xs hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    <span className="block font-medium text-slate-900 dark:text-slate-100">{s.title}</span>
                    <span className="text-slate-500">{[s.artist_name, s.year].filter(Boolean).join(' · ')}</span>
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="space-y-1.5 relative">
            <label className="text-xs font-medium text-slate-600 dark:text-slate-400">{tr('Fichier audio local (Musicothèque)')}</label>
            <input
              type="search"
              value={trackQuery}
              onChange={(e) => {
                setTrackQuery(e.target.value);
                setSelectedTrack(null);
              }}
              placeholder={tr('Rechercher un fichier local…')}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0F1218] px-3 py-1.5 text-sm text-slate-900 dark:text-slate-100"
            />
            {trackCandidates.length > 0 && !selectedTrack && (
              <div className="absolute left-0 right-0 z-20 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-[#151922] shadow-lg divide-y divide-slate-100 dark:divide-slate-800 max-h-48 overflow-y-auto">
                {trackCandidates.map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => {
                      setSelectedTrack(t);
                      setTrackQuery(t.title);
                      setTrackCandidates([]);
                    }}
                    className="w-full px-3 py-2 text-left text-xs hover:bg-slate-50 dark:hover:bg-slate-800"
                  >
                    <span className="block font-medium text-slate-900 dark:text-slate-100">{t.title}</span>
                    <span className="text-slate-500">{[t.artist, t.album].filter(Boolean).join(' · ')}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 items-end">
          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-600 dark:text-slate-400">{tr('Version (optionnel)')}</label>
            <input
              type="text"
              value={versionLabel}
              onChange={(e) => setVersionLabel(e.target.value)}
              placeholder={tr('Ex. Live, Remaster, Démo')}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0F1218] px-3 py-1.5 text-sm text-slate-900 dark:text-slate-100"
            />
          </div>
          <div className="space-y-1">
            <label className="text-xs font-medium text-slate-600 dark:text-slate-400">{tr('Note (optionnel)')}</label>
            <input
              type="text"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder={tr('Justification du rapprochement')}
              className="w-full rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#0F1218] px-3 py-1.5 text-sm text-slate-900 dark:text-slate-100"
            />
          </div>
          <button
            type="submit"
            disabled={!selectedSong || !selectedTrack || savingLink}
            className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 disabled:opacity-50 text-white text-xs font-medium"
          >
            {savingLink ? tr('Enregistrement…') : tr('Créer la liaison manuelle')}
          </button>
        </div>
      </form>

      {/* Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1.5">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              onClick={() => setConfidence(f.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${
                confidence === f.id
                  ? 'bg-teal-600 text-white'
                  : 'border border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
        <span className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">{tr('{total} lien(s)', { total })}</span>
      </div>

      {/* List */}
      {loading ? (
        <div className="p-6 text-sm text-slate-500">{tr('Chargement…')}</div>
      ) : rows.length === 0 ? (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] p-8 text-sm text-slate-500 dark:text-slate-400">{tr('Aucune correspondance dans cette catégorie.')}</div>
      ) : (
        <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#12161F] divide-y divide-slate-100 dark:divide-slate-800/80">
          {rows.map((row) => (
            <div
              key={row.id}
              className="px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs"
            >
              <div className="min-w-0 flex-1 space-y-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => row.culture_song && onOpenSong(row.culture_song.id)}
                    className="font-semibold text-slate-900 dark:text-slate-100 hover:text-teal-600 dark:hover:text-teal-400 truncate"
                  >
                    {row.culture_song?.title || tr('Chanson #{culture_song_id}', { culture_song_id: row.culture_song_id })}
                  </button>
                  <span className="text-slate-400">↔</span>
                  <span className="font-medium text-slate-800 dark:text-slate-200 truncate">
                    {row.track?.title || tr('Piste #{track_id}', { track_id: row.track_id })}
                  </span>
                  <span className={`font-semibold ${BADGE_MAP[row.confidence_level]}`}>
                    {LABEL_MAP[row.confidence_level]} ({percent(Math.round(row.score * 100))})
                  </span>
                </div>
                <p className="text-slate-500 dark:text-slate-400 truncate">
                  {[
                    row.culture_song?.artist_name,
                    row.track?.artist ? `local: ${row.track.artist}` : null,
                    row.track?.album,
                    row.version_label,
                    row.match_method,
                  ]
                    .filter(Boolean)
                    .join(' · ')}
                </p>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                {row.confidence_level !== 'manual_confirmed' && (
                  <button
                    type="button"
                    onClick={() => handleDecision(row.id, 'manual_confirmed')}
                    aria-label={tr('Confirmer')}
                    className="p-1.5 rounded bg-emerald-600/10 text-emerald-700 dark:text-emerald-400 hover:bg-emerald-600/20"
                  >
                    <Check className="w-3.5 h-3.5" />
                  </button>
                )}
                {row.confidence_level !== 'manual_rejected' && (
                  <button
                    type="button"
                    onClick={() => handleDecision(row.id, 'manual_rejected')}
                    aria-label={tr('Rejeter')}
                    className="p-1.5 rounded bg-amber-600/10 text-amber-700 dark:text-amber-400 hover:bg-amber-600/20"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => handleDelete(row.id)}
                  aria-label={tr('Supprimer le lien')}
                  className="p-1.5 rounded text-slate-400 hover:text-rose-600 hover:bg-rose-500/10"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
