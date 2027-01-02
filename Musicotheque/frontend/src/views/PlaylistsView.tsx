import { tr, trn, trServer } from '../i18n';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Check, FileDown, FileUp, Pencil, Play, Plus, Shuffle, Trash2, X } from 'lucide-react';
import { PlaylistExportDialog } from '../components/PlaylistExportDialog';
import { PlaylistImportDialog } from '../components/PlaylistImportDialog';
import { TrackTable } from '../components/TrackTable';
import { api } from '../services/api';
import type { PlaylistDetail, PlaylistSummary, Track } from '../types/musicotheque';
import { useRevealDetail } from '../utils/useRevealDetail';

interface PlaylistsViewProps {
  playlists: PlaylistSummary[];
  initialPlaylistId?: number | null;
  refreshToken: number;
  currentTrackId: number | null;
  isPlaying: boolean;
  onPlaylistsChanged: () => void;
  onPlayTrack: (track: Track, context: Track[]) => void;
  onPlayAll: (tracks: Track[], shuffle: boolean) => void;
  onToggleFavorite: (track: Track) => void;
  onAddToQueue: (track: Track) => void;
  onOpenPlaylistPicker: (track: Track) => void;
  onNotify: (tone: 'success' | 'error' | 'info', title: string, detail?: string) => void;
}

export function PlaylistsView({
  playlists,
  initialPlaylistId = null,
  refreshToken,
  currentTrackId,
  isPlaying,
  onPlaylistsChanged,
  onPlayTrack,
  onPlayAll,
  onToggleFavorite,
  onAddToQueue,
  onOpenPlaylistPicker,
  onNotify,
}: PlaylistsViewProps) {
  const [selectedId, setSelectedId] = useState<number | null>(initialPlaylistId);
  const detailRef = useRevealDetail(selectedId);
  const listedIdsRef = useRef<Set<number>>(new Set());
  const [detail, setDetail] = useState<PlaylistDetail | null>(null);
  const [newName, setNewName] = useState('');
  const [editing, setEditing] = useState(false);
  const [editName, setEditName] = useState('');
  const [editDesc, setEditDesc] = useState('');
  const [importing, setImporting] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null);

  useEffect(() => {
    if (initialPlaylistId) setSelectedId(initialPlaylistId);
  }, [initialPlaylistId]);

  useEffect(() => {
    if (playlists.length === 0) {
      setSelectedId(null);
      setDetail(null);
      return;
    }
    // A playlist just created or imported is not in the list yet: only fall back to the first
    // one when the selected playlist was listed before and has disappeared.
    const wasListed = selectedId !== null && listedIdsRef.current.has(selectedId);
    listedIdsRef.current = new Set(playlists.map((p) => p.id));
    if (!selectedId || (wasListed && !listedIdsRef.current.has(selectedId))) {
      setSelectedId(playlists[0].id);
    }
  }, [playlists, selectedId]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    api
      .getPlaylistDetail(selectedId)
      .then((res) => {
        if (!cancelled) {
          setDetail(res);
          setEditName(res.name);
          setEditDesc(res.description || '');
        }
      })
      .catch((err) => {
        if (!cancelled) onNotify('error', tr('Erreur chargement playlist'), err instanceof Error ? err.message : undefined);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, refreshToken, onNotify]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = newName.trim();
    if (!cleaned) return;
    try {
      const created = await api.createPlaylist(cleaned);
      setNewName('');
      setSelectedId(created.id);
      onPlaylistsChanged();
      onNotify('success', tr('Playlist créée'), created.name);
    } catch (err) {
      onNotify('error', tr('Création impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleRename = async (e: FormEvent) => {
    e.preventDefault();
    if (!detail || !editName.trim()) return;
    try {
      await api.updatePlaylist(detail.id, { name: editName.trim(), description: editDesc.trim() });
      setEditing(false);
      onPlaylistsChanged();
      const updated = await api.getPlaylistDetail(detail.id);
      setDetail(updated);
      onNotify('success', tr('Playlist mise à jour'), updated.name);
    } catch (err) {
      onNotify('error', tr('Modification impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleDelete = async (playlistId: number) => {
    try {
      await api.deletePlaylist(playlistId);
      setConfirmDeleteId(null);
      onPlaylistsChanged();
      onNotify('info', tr('Playlist supprimée'), tr('Aucun fichier audio n’a été supprimé.'));
    } catch (err) {
      onNotify('error', tr('Suppression impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleRemoveTrack = async (_track: Track, index: number) => {
    if (!detail) return;
    try {
      await api.removePlaylistEntry(detail.id, detail.tracks[index].position);
      const updated = await api.getPlaylistDetail(detail.id);
      setDetail(updated);
      onPlaylistsChanged();
    } catch (err) {
      onNotify('error', tr('Retrait impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleMove = async (index: number, direction: 'up' | 'down') => {
    if (!detail) return;
    const orderedIds = detail.tracks.map((entry) => entry.track.id);
    const targetIdx = direction === 'up' ? index - 1 : index + 1;
    if (targetIdx < 0 || targetIdx >= orderedIds.length) return;
    const nextIds = [...orderedIds];
    const [moved] = nextIds.splice(index, 1);
    nextIds.splice(targetIdx, 0, moved);

    try {
      await api.reorderPlaylist(detail.id, nextIds);
      const updated = await api.getPlaylistDetail(detail.id);
      setDetail(updated);
    } catch (err) {
      onNotify('error', tr('Réorganisation impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const tracks = detail?.tracks.map((entry) => entry.track) ?? [];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">{tr('Playlists')}</h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">{tr('Playlists locales enregistrées dans SQLite. La suppression d\'une playlist ne modifie jamais vos fichiers audio.')}</p>
        </div>
        <button
          type="button"
          onClick={() => setImporting(true)}
          className="computer-only inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 whitespace-nowrap"
        >
          <FileUp className="w-3.5 h-3.5" />{tr('Importer…')}</button>
      </div>

      {importing && (
        <PlaylistImportDialog
          onClose={() => setImporting(false)}
          onImported={(report) => {
            if (report.playlist) setSelectedId(report.playlist.id);
            onPlaylistsChanged();
            onNotify(
              'success',
              tr('Playlist importée : {name}', { name: report.name }),
              tr('{matched} morceau(x) sur {total_entries}', { matched: report.matched, total_entries: report.total_entries })
            );
          }}
        />
      )}
      {exporting && detail && (
        <PlaylistExportDialog
          playlist={detail}
          onClose={() => setExporting(false)}
          onExported={(path, _exported, skipped) =>
            onNotify(
              'success',
              tr('Playlist exportée'),
              skipped > 0 ? tr('{path} ({skipped} morceau(x) au nom incompatible ignoré(s))', { path, skipped }) : path
            )
          }
        />
      )}

      <div className="grid grid-cols-1 lg:grid-cols-[280px_minmax(0,1fr)] gap-6 items-start">
        <div className="rounded-lg border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] overflow-hidden">
          <form onSubmit={handleCreate} className="computer-only p-2.5 border-b border-slate-200 dark:border-slate-800 flex gap-1.5">
            <input
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder={tr('Nouvelle playlist…')}
              className="flex-1 min-w-0 rounded-md border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-[#181C25] px-2.5 py-1.5 text-xs text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
            />
            <button
              type="submit"
              disabled={!newName.trim()}
              aria-label={tr('Créer une playlist')}
              className="p-1.5 rounded-md bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 disabled:opacity-40"
            >
              <Plus className="w-4 h-4" />
            </button>
          </form>

          <div className="max-h-[60vh] overflow-y-auto divide-y divide-slate-100 dark:divide-slate-800/60">
            {playlists.length === 0 ? (
              <p className="px-4 py-8 text-xs text-slate-500 dark:text-slate-400 text-center">{tr('Aucune playlist pour le moment.')}</p>
            ) : (
              playlists.map((pl) => {
                const active = pl.id === selectedId;
                return (
                  <button
                    key={pl.id}
                    type="button"
                    onClick={() => {
                      setSelectedId(pl.id);
                      setEditing(false);
                      setConfirmDeleteId(null);
                    }}
                    className={`w-full text-left px-3.5 py-2.5 transition-colors ${
                      active
                        ? 'bg-teal-50 dark:bg-teal-500/15 text-teal-800 dark:text-teal-200'
                        : 'text-slate-800 dark:text-slate-200 hover:bg-slate-50 dark:hover:bg-slate-800/45'
                    }`}
                  >
                    <p className="text-sm font-medium truncate">{pl.name}</p>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums mt-0.5">
                      {trn(pl.track_count, '{n} morceau', '{n} morceaux', { n: pl.track_count })}
                    </p>
                  </button>
                );
              })
            )}
          </div>
        </div>

        <div ref={detailRef} className="space-y-4 min-w-0 scroll-mt-4">
          {detail ? (
            <>
              <div className="flex flex-wrap items-start justify-between gap-4">
                {editing ? (
                  <form onSubmit={handleRename} className="flex-1 min-w-[240px] space-y-2">
                    <input
                      type="text"
                      value={editName}
                      onChange={(e) => setEditName(e.target.value)}
                      className="w-full rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 text-sm font-semibold text-slate-900 dark:text-slate-100"
                    />
                    <input
                      type="text"
                      value={editDesc}
                      onChange={(e) => setEditDesc(e.target.value)}
                      placeholder={tr('Description optionnelle…')}
                      className="w-full rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-1.5 text-xs text-slate-700 dark:text-slate-300"
                    />
                    <div className="flex items-center gap-2">
                      <button
                        type="submit"
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md bg-teal-600 text-white text-xs font-semibold"
                      >
                        <Check className="w-3.5 h-3.5" />{tr('Enregistrer')}</button>
                      <button
                        type="button"
                        onClick={() => setEditing(false)}
                        className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 text-xs text-slate-600 dark:text-slate-300"
                      >
                        <X className="w-3.5 h-3.5" />{tr('Annuler')}</button>
                    </div>
                  </form>
                ) : (
                  <div className="min-w-0">
                    <h2 className="text-xl font-bold text-slate-900 dark:text-slate-100 truncate">
                      {detail.name}
                    </h2>
                    {detail.description && (
                      <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{trServer(detail.description)}</p>
                    )}
                    <p className="text-xs text-slate-400 dark:text-slate-500 tabular-nums mt-1">
                      {trn(tracks.length, '{n} morceau', '{n} morceaux', { n: tracks.length })}
                    </p>
                  </div>
                )}

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={tracks.length === 0}
                    onClick={() => onPlayAll(tracks, false)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold disabled:opacity-40 whitespace-nowrap"
                  >
                    <Play className="w-3.5 h-3.5 fill-current" />{tr('Lire')}</button>
                  <button
                    type="button"
                    disabled={tracks.length === 0}
                    onClick={() => onPlayAll(tracks, true)}
                    className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap"
                  >
                    <Shuffle className="w-3.5 h-3.5" />{tr('Aléatoire')}</button>
                  <button
                    type="button"
                    disabled={tracks.length === 0}
                    onClick={() => setExporting(true)}
                    className="computer-only inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap"
                  >
                    <FileDown className="w-3.5 h-3.5" />{tr('Exporter…')}</button>
                  {!editing && (
                    <button
                      type="button"
                      onClick={() => setEditing(true)}
                      aria-label={tr('Renommer')}
                      className="computer-only p-2 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                    >
                      <Pencil className="w-3.5 h-3.5" />
                    </button>
                  )}
                  {confirmDeleteId === detail.id ? (
                    <div className="flex items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => handleDelete(detail.id)}
                        className="px-2.5 py-1.5 rounded-lg bg-rose-600 text-white text-xs font-semibold whitespace-nowrap"
                      >{tr('Confirmer')}</button>
                      <button
                        type="button"
                        onClick={() => setConfirmDeleteId(null)}
                        className="px-2.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-xs whitespace-nowrap"
                      >{tr('Annuler')}</button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmDeleteId(detail.id)}
                      aria-label={tr('Supprimer la playlist')}
                      className="computer-only p-2 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-rose-600 dark:hover:text-rose-400 hover:border-rose-300 dark:hover:border-rose-800"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>

              <TrackTable
                tracks={tracks}
                showIndex
                currentTrackId={currentTrackId}
                isPlaying={isPlaying}
                onPlayTrack={onPlayTrack}
                onToggleFavorite={onToggleFavorite}
                onAddToQueue={onAddToQueue}
                onOpenPlaylistPicker={onOpenPlaylistPicker}
                onRemoveFromPlaylist={handleRemoveTrack}
                onMoveInPlaylist={handleMove}
                emptyTitle={tr('Playlist vide')}
                emptyDescription={tr('Utilisez le menu d\'un morceau dans votre bibliothèque pour l\'ajouter ici.')}
              />
            </>
          ) : (
            <div className="rounded-lg border border-dashed border-slate-300 dark:border-slate-800 py-14 text-center">
              <p className="text-sm font-medium text-slate-700 dark:text-slate-300">{tr('Créez ou sélectionnez une playlist')}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
