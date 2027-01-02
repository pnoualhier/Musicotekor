import { tr, trServer } from '../i18n';
import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  Copy,
  Database,
  Eye,
  EyeOff,
  FolderPlus,
  HardDrive,
  Link2,
  RefreshCw,
  RotateCcw,
  Square,
  Trash2,
} from 'lucide-react';
import { AppearanceSettings } from '../components/AppearanceSettings';
import { PhoneAccess } from '../components/PhoneAccess';
import { AudioSettings } from '../components/AudioSettings';
import { api } from '../services/api';
import type {
  AppSettings,
  AudioEngineInfo,
  BackupEntry,
  CoverCacheStats,
  DuplicateGroup,
  DuplicateMode,
  ScanHistoryEntry,
  ScanLocation,
  PlayerStatus,
  ScannerProgress,
  WatcherStatus,
} from '../types/musicotheque';
import { SHORTCUT_HELP } from '../utils/shortcuts';
import { availabilityLabel, formatFileSize, formatDateTime, formatDuration } from '../utils/format';

interface SettingsViewProps {
  scannerProgress: ScannerProgress | null;
  watcherStatus: WatcherStatus | null;
  activeEngine: string;
  playerStatus: PlayerStatus | null;
  onOpenEqualizer: () => void;
  refreshToken: number;
  onLibraryChanged: () => void;
  onNotify: (tone: 'success' | 'warning' | 'error' | 'info', title: string, detail?: string) => void;
}

const SCAN_WORDS: Record<string, string> = {
  full_rebuild: tr('complète'), incremental: tr('incrémentale'), starting: tr('démarrage'), discovering: tr('recherche des fichiers'),
  indexing: tr('lecture des fichiers'), scanning: tr('en cours'), running: tr('en cours'), completed: tr('terminée'),
  cancelled: tr('annulée'), failed: tr('échouée'),
};

export function SettingsView({
  scannerProgress,
  watcherStatus,
  activeEngine,
  playerStatus,
  onOpenEqualizer,
  refreshToken,
  onLibraryChanged,
  onNotify,
}: SettingsViewProps) {
  const [locations, setLocations] = useState<ScanLocation[]>([]);
  const [history, setHistory] = useState<ScanHistoryEntry[]>([]);
  const [engines, setEngines] = useState<AudioEngineInfo[]>([]);
  const [settings, setSettings] = useState<AppSettings | null>(null);
  const [configPath, setConfigPath] = useState('');
  const [newPath, setNewPath] = useState('');
  const [newLabel, setNewLabel] = useState('');
  const [newRemovable, setNewRemovable] = useState(false);
  const [excludedText, setExcludedText] = useState('');
  const [resyncSeconds, setResyncSeconds] = useState(300);
  const [busy, setBusy] = useState(false);
  const [confirmRemoveId, setConfirmRemoveId] = useState<number | null>(null);
  const [relinkId, setRelinkId] = useState<number | null>(null);
  const [relinkPath, setRelinkPath] = useState('');
  const [backups, setBackups] = useState<BackupEntry[]>([]);
  const [backupsDir, setBackupsDir] = useState('');
  const [confirmRestoreFile, setConfirmRestoreFile] = useState<string | null>(null);
  const [coverCache, setCoverCache] = useState<CoverCacheStats | null>(null);
  const [dupMode, setDupMode] = useState<DuplicateMode>('metadata');
  const [dupGroups, setDupGroups] = useState<DuplicateGroup[] | null>(null);
  const [dupLoading, setDupLoading] = useState(false);

  const loadAll = useCallback(async () => {
    try {
      const [locRes, histRes, engRes, setRes, bkpRes, cacheRes] = await Promise.all([
        api.getLocations(),
        api.getScanHistory(20),
        api.getEngines(),
        api.getSettings(),
        api.getBackups().catch(() => ({ backups_dir: '', items: [] })),
        api.getCoverCacheStats().catch(() => null),
      ]);
      setLocations(locRes.items);
      setHistory(histRes.items);
      setEngines(engRes.engines);
      setSettings(setRes.settings);
      setConfigPath(setRes.config_path);
      setExcludedText((setRes.settings.excluded_directories ?? []).join(', '));
      setResyncSeconds(setRes.settings.watcher?.resync_interval_seconds ?? 300);
      setBackups(bkpRes.items);
      setBackupsDir(bkpRes.backups_dir);
      setCoverCache(cacheRes);
    } catch (err) {
      onNotify('error', tr('Erreur chargement paramètres'), err instanceof Error ? err.message : undefined);
    }
  }, [onNotify]);

  useEffect(() => {
    loadAll();
  }, [loadAll, refreshToken]);

  const handleAddLocation = async (e: FormEvent) => {
    e.preventDefault();
    const cleaned = newPath.trim();
    if (!cleaned) return;
    setBusy(true);
    try {
      const loc = await api.addLocation({
        path: cleaned,
        label: newLabel.trim() || undefined,
        watch_enabled: true,
        is_removable: newRemovable,
      });
      setNewPath('');
      setNewLabel('');
      setNewRemovable(false);
      onNotify('success', tr('Dossier ajouté'), loc.path);
      await loadAll();
      onLibraryChanged();
      // Trigger immediate scan for the newly added location.
      await api.startScan({ location_ids: [loc.id], full_rebuild: false }).catch(() => undefined);
    } catch (err) {
      onNotify('error', tr('Ajout impossible'), err instanceof Error ? err.message : undefined);
    } finally {
      setBusy(false);
    }
  };

  const handleToggleLocation = async (loc: ScanLocation, field: 'enabled' | 'watch_enabled') => {
    try {
      await api.updateLocation(loc.id, { [field]: !loc[field] });
      await loadAll();
      onLibraryChanged();
    } catch (err) {
      onNotify('error', tr('Mise à jour impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleRemoveLocation = async (locId: number) => {
    try {
      await api.deleteLocation(locId);
      setConfirmRemoveId(null);
      onNotify('info', tr('Emplacement retiré'), tr('Les fichiers musicaux originaux ont été conservés intacts.'));
      await loadAll();
      onLibraryChanged();
    } catch (err) {
      onNotify('error', tr('Suppression impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleStartScan = async (fullRebuild: boolean, locationIds?: number[]) => {
    try {
      await api.startScan({ location_ids: locationIds, full_rebuild: fullRebuild });
      onNotify(
        'info',
        fullRebuild ? tr('Reconstruction complète lancée') : tr('Analyse incrémentale lancée')
      );
    } catch (err) {
      onNotify('warning', tr('Scan indisponible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleStopScan = async () => {
    try {
      await api.stopScan();
      onNotify('info', tr('Arrêt du scan demandé'));
    } catch (err) {
      onNotify('error', tr('Erreur arrêt du scan'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleSelectEngine = async (engineName: string) => {
    try {
      await api.selectEngine(engineName);
      onNotify('success', tr('Moteur audio modifié'), engineName);
      await loadAll();
    } catch (err) {
      onNotify('error', tr('Changement impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleSaveWatcherSettings = async (e: FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    const dirs = excludedText
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);
    try {
      await api.updateSettings({
        excluded_directories: dirs,
        watcher: {
          ...settings.watcher,
          resync_interval_seconds: Math.max(0, Number(resyncSeconds) || 0),
        },
      });
      onNotify('success', tr('Paramètres enregistrés'));
      await loadAll();
    } catch (err) {
      onNotify('error', tr('Enregistrement impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleToggleGlobalWatcher = async () => {
    if (!settings) return;
    try {
      await api.updateSettings({
        watcher: {
          ...settings.watcher,
          enabled: !settings.watcher.enabled,
        },
      });
      await loadAll();
      onLibraryChanged();
    } catch (err) {
      onNotify('error', tr('Mise à jour impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleToggleRestoreQueue = async () => {
    if (!settings) return;
    try {
      await api.updateSettings({
        player: {
          ...settings.player,
          restore_queue: !settings.player.restore_queue,
        },
      });
      await loadAll();
      onNotify(
        'success',
        !settings.player.restore_queue
          ? tr('Restauration de file activée')
          : tr('Restauration de file désactivée')
      );
    } catch (err) {
      onNotify('error', tr('Mise à jour impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleAudioSettings = async (patch: Partial<AppSettings['player']>) => {
    try {
      const res = await api.updateSettings({ player: patch as AppSettings['player'] });
      setSettings(res.settings);
    } catch (err) {
      onNotify('error', tr('Réglage non enregistré'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleRelinkLocation = async (locId: number) => {
    const cleaned = relinkPath.trim();
    if (!cleaned) return;
    try {
      const res = await api.relinkLocation(locId, cleaned);
      setRelinkId(null);
      setRelinkPath('');
      onNotify(
        'success',
        tr('Disque relié'),
        tr('{tracks_remapped} piste(s) remappée(s), {tracks_present_after_relink} présente(s).', { tracks_remapped: res.tracks_remapped ?? 0, tracks_present_after_relink: res.tracks_present_after_relink ?? 0 })
      );
      await loadAll();
      onLibraryChanged();
    } catch (err) {
      onNotify('error', tr('Reliaison impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleCreateBackup = async () => {
    try {
      const res = await api.createBackup('manual');
      onNotify('success', tr('Sauvegarde créée'), res.filename);
      await loadAll();
    } catch (err) {
      onNotify('error', tr('Sauvegarde impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleRestoreBackup = async (filename: string) => {
    try {
      const res = await api.restoreBackup(filename, true);
      setConfirmRestoreFile(null);
      onNotify(
        'success',
        tr('Base restaurée'),
        res.safety_backup ? tr('Instantané de sécurité : {safety_backup}', { safety_backup: res.safety_backup }) : res.restored_from
      );
      await loadAll();
      onLibraryChanged();
    } catch (err) {
      onNotify('error', tr('Restauration impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const [rebuildingIndex, setRebuildingIndex] = useState(false);
  const handleRebuildIndex = async () => {
    setRebuildingIndex(true);
    try {
      const { indexed } = await api.rebuildSearchIndex();
      onNotify('success', tr('Index de recherche reconstruit'), tr('{indexed} morceaux', { indexed }));
    } catch (err) {
      onNotify('error', tr('Reconstruction impossible'), err instanceof Error ? err.message : undefined);
    } finally {
      setRebuildingIndex(false);
    }
  };

  const handlePurgeCoverCache = async (removeAll = false) => {
    try {
      const res = await api.purgeCoverCache(removeAll);
      onNotify(
        'info',
        tr('Cache des pochettes nettoyé'),
        tr('{removed_files} fichier(s) retiré(s) ({freed_bytes} libérés).', { removed_files: res.removed_files, freed_bytes: formatFileSize(res.freed_bytes) })
      );
      await loadAll();
    } catch (err) {
      onNotify('error', tr('Nettoyage impossible'), err instanceof Error ? err.message : undefined);
    }
  };

  const handleScanDuplicates = async (mode: DuplicateMode = dupMode) => {
    setDupMode(mode);
    setDupLoading(true);
    try {
      const res = await api.getDuplicates(mode);
      setDupGroups(res.groups);
    } catch (err) {
      onNotify('error', tr('Analyse doublons impossible'), err instanceof Error ? err.message : undefined);
    } finally {
      setDupLoading(false);
    }
  };

  const scanRunning = Boolean(scannerProgress?.running);

  return (
    <div className="space-y-8 max-w-5xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">{tr('Paramètres de la bibliothèque')}</h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">{tr('Configuration persistante :')}{' '}<span className="font-mono-tabular text-xs">{configPath || 'config.json'}</span>
        </p>
      </div>

      {/* Watcher alert if inotify limit hit */}
      {watcherStatus?.inotify_warning && (
        <div className="flex items-start gap-3 rounded-lg border border-amber-300 dark:border-amber-800/70 bg-amber-50 dark:bg-amber-500/10 p-4 text-xs text-amber-800 dark:text-amber-300">
          <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
          <p className="leading-relaxed">{watcherStatus.inotify_warning}</p>
        </div>
      )}

      {/* Scanner actions & progress */}
      <section className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Indexation et surveillance automatique')}</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              {watcherStatus?.running
                ? tr('Surveillance active sur {v} dossier(s)', { v: watcherStatus.watched_locations.filter((w) => w.active).length })
                : tr('Surveillance automatique inactive')}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {scanRunning ? (
              <button
                type="button"
                onClick={handleStopScan}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold whitespace-nowrap"
              >
                <Square className="w-3.5 h-3.5 fill-current" />{tr('Arrêter le scan')}</button>
            ) : (
              <>
                <button
                  type="button"
                  disabled={locations.length === 0}
                  onClick={() => handleStartScan(false)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold disabled:opacity-40 whitespace-nowrap"
                >
                  <RefreshCw className="w-3.5 h-3.5" />{tr('Analyser la bibliothèque')}</button>
                <button
                  type="button"
                  disabled={locations.length === 0}
                  onClick={() => handleStartScan(true)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap"
                >
                  <RotateCcw className="w-3.5 h-3.5" />{tr('Reconstruire l\'index')}</button>
              </>
            )}
            <button
              type="button"
              onClick={handleToggleGlobalWatcher}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 whitespace-nowrap"
            >
              {settings?.watcher?.enabled ? (
                <>
                  <Eye className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />{tr('Surveillance ON')}</>
              ) : (
                <>
                  <EyeOff className="w-3.5 h-3.5" />{tr('Surveillance OFF')}</>
              )}
            </button>
          </div>
        </div>

        {scannerProgress && (scanRunning || scannerProgress.phase === 'completed') && (
          <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#161A23] px-4 py-3 text-xs space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-slate-800 dark:text-slate-200">
                {scanRunning ? tr('Scan en cours ({phase})', { phase: SCAN_WORDS[scannerProgress.phase] ?? scannerProgress.phase }) : tr('Dernier scan terminé')}
              </span>
              <span className="font-mono-tabular text-slate-500 dark:text-slate-400">{tr('{discovered} découverts · {added} ajoutés · {updated} maj · {skipped} ignorés{v} · {errors_count} err.', { discovered: scannerProgress.discovered, added: scannerProgress.added, updated: scannerProgress.updated, skipped: scannerProgress.skipped ?? 0, v: scannerProgress.duration_seconds ? ` · ${scannerProgress.duration_seconds.toFixed(1)}s` : '', errors_count: scannerProgress.errors_count })}</span>
            </div>
            {scanRunning && scannerProgress.current_path && (
              <p className="font-mono-tabular text-[11px] text-slate-500 dark:text-slate-400 truncate">
                {scannerProgress.current_path}
              </p>
            )}
          </div>
        )}
      </section>

      {/* Locations CRUD */}
      <section className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Emplacements musicaux')}</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{tr('Retirer un emplacement ne supprime jamais les fichiers originaux sur vos disques.')}</p>
        </div>

        <form onSubmit={handleAddLocation} className="grid grid-cols-1 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto] gap-2.5 items-center">
          <input
            type="text"
            value={newPath}
            onChange={(e) => setNewPath(e.target.value)}
            placeholder={tr('Chemin absolu (ex : /home/utilisateur/Musique)')}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-2 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
          <input
            type="text"
            value={newLabel}
            onChange={(e) => setNewLabel(e.target.value)}
            placeholder={tr('Libellé optionnel')}
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-2 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
          <button
            type="submit"
            disabled={!newPath.trim() || busy}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold disabled:opacity-40 whitespace-nowrap"
          >
            <FolderPlus className="w-4 h-4" />{tr('Ajouter')}</button>
        </form>

        <label className="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400 cursor-pointer">
          <input
            type="checkbox"
            checked={newRemovable}
            onChange={(e) => setNewRemovable(e.target.checked)}
            className="rounded border-slate-300 dark:border-slate-700 accent-teal-600"
          />{tr('Disque externe / support amovible')}</label>

        {locations.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400 py-6 text-center border border-dashed border-slate-200 dark:border-slate-800 rounded-lg">{tr('Aucun dossier configuré pour l\'instant.')}</p>
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-slate-800/80 border border-slate-200 dark:border-slate-800 rounded-lg overflow-hidden">
            {locations.map((loc) => {
              const watcherInfo = watcherStatus?.watched_locations.find((w) => w.location_id === loc.id);
              return (
                <div key={loc.id} className="p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div className="min-w-0 space-y-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <HardDrive className="w-4 h-4 text-slate-400 shrink-0" />
                      <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                        {loc.label || loc.path}
                      </span>
                      <span
                        className={`text-xs font-medium ${
                          loc.status === 'present'
                            ? 'text-teal-600 dark:text-teal-400'
                            : 'text-amber-600 dark:text-amber-400'
                        }`}
                      >
                        · {availabilityLabel(loc.status)}
                      </span>
                    </div>
                    <p className="font-mono-tabular text-xs text-slate-500 dark:text-slate-400 truncate">
                      {loc.path}
                    </p>
                    <p className="text-[11px] text-slate-400 dark:text-slate-500 tabular-nums">{tr('{track_count} morceaux · Dernier scan : {last_scanned_at}{v}', { track_count: loc.track_count, last_scanned_at: formatDateTime(loc.last_scanned_at), v: watcherInfo?.active ? tr(' · Watcher actif') : '' })}</p>
                    {(loc.last_error || watcherInfo?.last_error) && (
                      <p className="text-xs text-amber-700 dark:text-amber-400">
                        {trServer(loc.last_error || watcherInfo?.last_error)}
                      </p>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => handleToggleLocation(loc, 'enabled')}
                      className={`px-2.5 py-1.5 rounded-md border text-xs font-medium whitespace-nowrap ${
                        loc.enabled
                          ? 'border-teal-500/40 text-teal-700 dark:text-teal-300 bg-teal-50 dark:bg-teal-500/10'
                          : 'border-slate-300 dark:border-slate-700 text-slate-500'
                      }`}
                    >
                      {loc.enabled ? tr('Actif') : tr('Désactivé')}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleToggleLocation(loc, 'watch_enabled')}
                      className="px-2.5 py-1.5 rounded-md border border-slate-200 dark:border-slate-700 text-xs text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 whitespace-nowrap"
                    >
                      {loc.watch_enabled ? tr('Surveillé') : tr('Non surveillé')}
                    </button>
                    <button
                      type="button"
                      disabled={scanRunning || !loc.enabled}
                      onClick={() => handleStartScan(false, [loc.id])}
                      aria-label={tr('Scanner ce dossier')}
                      title={tr('Rescanner ce dossier')}
                      className="p-1.5 rounded-md border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35"
                    >
                      <RefreshCw className="w-3.5 h-3.5" />
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setRelinkId(relinkId === loc.id ? null : loc.id);
                        setRelinkPath(loc.path);
                      }}
                      aria-label={tr('Relier ce disque à un nouveau chemin')}
                      title={tr('Relier ce disque (point de montage modifié)')}
                      className="p-1.5 rounded-md border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
                    >
                      <Link2 className="w-3.5 h-3.5" />
                    </button>
                    {confirmRemoveId === loc.id ? (
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleRemoveLocation(loc.id)}
                          className="px-2 py-1.5 rounded-md bg-rose-600 text-white text-xs font-semibold whitespace-nowrap"
                        >{tr('Retirer')}</button>
                        <button
                          type="button"
                          onClick={() => setConfirmRemoveId(null)}
                          className="px-2 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 text-xs whitespace-nowrap"
                        >{tr('Annuler')}</button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmRemoveId(loc.id)}
                        aria-label={tr('Retirer cet emplacement')}
                        className="p-1.5 rounded-md border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-rose-600 dark:hover:text-rose-400"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                  {relinkId === loc.id && (
                    <div className="w-full sm:col-span-full mt-2 pt-2 border-t border-slate-100 dark:border-slate-800 flex flex-wrap items-center gap-2">
                      <input
                        type="text"
                        value={relinkPath}
                        onChange={(e) => setRelinkPath(e.target.value)}
                        placeholder={tr('Nouveau chemin absolu du disque monté')}
                        className="flex-1 min-w-[220px] rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2.5 py-1.5 text-xs font-mono-tabular"
                      />
                      <button
                        type="button"
                        onClick={() => handleRelinkLocation(loc.id)}
                        className="px-3 py-1.5 rounded-md bg-teal-600 hover:bg-teal-700 text-white text-xs font-semibold"
                      >{tr('Relier sans perdre les liens')}</button>
                      <button
                        type="button"
                        onClick={() => setRelinkId(null)}
                        className="px-2.5 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 text-xs"
                      >{tr('Annuler')}</button>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      <section aria-labelledby="appearance-title" className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-4">
        <h2 id="appearance-title" className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Apparence')}</h2>
        <AppearanceSettings onError={(detail) => onNotify('error', tr('Préférence non enregistrée'), detail)} />
      </section>

      <section aria-labelledby="phone-title" className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-4">
        <h2 id="phone-title" className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Accès depuis le téléphone')}</h2>
        <PhoneAccess onError={(detail) => onNotify('error', tr('Accès depuis le téléphone'), detail)} />
      </section>

      {/* Audio engine selection */}
      <section className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Moteur de lecture audio')}</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{tr('Moteur actif :')}{' '}<strong className="text-slate-800 dark:text-slate-200">{activeEngine}</strong>
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
          {engines.map((eng) => {
            const isActive = eng.name === activeEngine;
            return (
              <button
                key={eng.name}
                type="button"
                disabled={!eng.available || isActive}
                onClick={() => handleSelectEngine(eng.name)}
                className={`text-left rounded-lg border px-4 py-3 transition-colors ${
                  isActive
                    ? 'border-teal-500 bg-teal-50/70 dark:bg-teal-500/10'
                    : eng.available
                      ? 'border-slate-200 dark:border-slate-800 hover:border-teal-500/50'
                      : 'border-slate-200/70 dark:border-slate-800/50 opacity-50 cursor-not-allowed'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-sm font-medium text-slate-900 dark:text-slate-100">
                    {trServer(eng.display_name)}
                  </span>
                  <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                    {isActive ? tr('Actif') : eng.available ? tr('Disponible') : tr('Absent')}
                  </span>
                </div>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{trServer(eng.notes)}</p>
              </button>
            );
          })}
        </div>

        <label className="flex items-center gap-2 pt-2 text-xs text-slate-700 dark:text-slate-300 cursor-pointer">
          <input
            type="checkbox"
            checked={Boolean(settings?.player?.restore_queue)}
            onChange={handleToggleRestoreQueue}
            className="accent-teal-600"
          />{tr('Restaurer automatiquement la file de lecture au démarrage (sans lancer la lecture)')}</label>

        {settings && (
          <AudioSettings
            player={settings.player}
            engine={engines.find((e) => e.name === activeEngine)}
            status={playerStatus}
            onChange={handleAudioSettings}
            onOpenEqualizer={onOpenEqualizer}
          />
        )}
      </section>

      <section className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Raccourcis clavier')}</h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{tr('Actifs partout, sauf dans un champ de saisie, un menu, une liste ou une fenêtre ouverte.')}</p>
        </div>
        <dl className="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-1.5 text-xs">
          {SHORTCUT_HELP.map(({ keys, label }) => (
            <div key={keys} className="flex items-center justify-between gap-3">
              <dt className="text-slate-600 dark:text-slate-300">{label}</dt>
              <dd>
                <kbd className="whitespace-nowrap rounded border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-800 px-1.5 py-0.5 font-mono-tabular text-slate-800 dark:text-slate-200">
                  {keys}
                </kbd>
              </dd>
            </div>
          ))}
        </dl>
      </section>

      {/* SQLite Backups & Cover Cache */}
      <section className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Database className="w-4 h-4 text-teal-600 dark:text-teal-400" />{tr('Sauvegardes de la base locale et cache des pochettes')}</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5 font-mono-tabular break-all">
              {backupsDir || tr('Répertoire backups/')}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleCreateBackup}
              className="px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold whitespace-nowrap"
            >{tr('Créer une sauvegarde')}</button>
            <button
              type="button"
              onClick={() => handlePurgeCoverCache(false)}
              className="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 whitespace-nowrap"
            >{tr('Purger pochettes inutilisées')}</button>
            <button
              type="button"
              disabled={rebuildingIndex}
              onClick={handleRebuildIndex}
              className="px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 whitespace-nowrap disabled:opacity-40"
            >{tr('Reconstruire l’index de recherche')}</button>
          </div>
        </div>

        {coverCache && (
          <p className="text-xs text-slate-500 dark:text-slate-400 tabular-nums">{tr('Cache pochettes : {items} image(s) · {size_bytes}', { items: coverCache.items, size_bytes: formatFileSize(coverCache.size_bytes) })}</p>
        )}

        {backups.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">{tr('Aucune sauvegarde disponible.')}</p>
        ) : (
          <div className="divide-y divide-slate-100 dark:divide-slate-800/70 border border-slate-200 dark:border-slate-800 rounded-lg overflow-hidden text-xs">
            {backups.map((bkp) => (
              <div key={bkp.filename} className="px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="font-mono-tabular font-medium text-slate-800 dark:text-slate-200 truncate">
                    {bkp.filename}
                  </p>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400 tabular-nums">
                    {formatDateTime(bkp.created_at)} · {formatFileSize(bkp.size_bytes)}
                  </p>
                </div>
                {confirmRestoreFile === bkp.filename ? (
                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={() => handleRestoreBackup(bkp.filename)}
                      className="px-2.5 py-1 rounded-md bg-amber-600 text-white font-semibold"
                    >{tr('Confirmer restauration')}</button>
                    <button
                      type="button"
                      onClick={() => setConfirmRestoreFile(null)}
                      className="px-2 py-1 rounded-md border border-slate-300 dark:border-slate-700"
                    >{tr('Annuler')}</button>
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => setConfirmRestoreFile(bkp.filename)}
                    className="px-2.5 py-1 rounded-md border border-slate-300 dark:border-slate-700 text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800"
                  >{tr('Restaurer')}</button>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Duplicates detection (strictly read-only) */}
      <section className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100 flex items-center gap-2">
              <Copy className="w-4 h-4 text-teal-600 dark:text-teal-400" />{tr('Détection des doublons (lecture seule)')}</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{tr('Aucun fichier n\'est jamais supprimé automatiquement.')}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label={tr('Méthode de détection des doublons')}
              value={dupMode}
              onChange={(e) => setDupMode(e.target.value as DuplicateMode)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2.5 py-1.5 text-xs"
            >
              <option value="metadata">{tr('Métadonnées exactes')}</option>
              <option value="probable">{tr('Doublons probables (±2 s)')}</option>
              <option value="size">{tr('Taille identique')}</option>
              <option value="exact">{tr('Empreinte SHA-256')}</option>
            </select>
            <button
              type="button"
              disabled={dupLoading}
              onClick={() => handleScanDuplicates(dupMode)}
              className="px-3.5 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40"
            >
              {dupLoading ? tr('Analyse…') : tr('Analyser')}
            </button>
          </div>
        </div>

        {dupGroups !== null && (
          dupGroups.length === 0 ? (
            <p className="text-xs text-slate-500 dark:text-slate-400">{tr('Aucun doublon détecté avec ce critère.')}</p>
          ) : (
            <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1">
              {dupGroups.map((group, idx) => (
                <div
                  key={`${group.key || group.hash || idx}`}
                  className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#161A23] p-3 space-y-1.5 text-xs"
                >
                  <div className="font-semibold text-slate-800 dark:text-slate-200">{tr('Groupe {v} · {count} fichiers', { v: idx + 1, count: group.count })}</div>
                  {group.tracks.map((tr) => (
                    <div key={tr.id} className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                      <span className="truncate max-w-md text-slate-700 dark:text-slate-300">
                        {tr.artist ? `${tr.artist} — ` : ''}{tr.title}
                        <span className="font-mono-tabular text-slate-400 ml-2">{tr.file_path}</span>
                      </span>
                      <span className="font-mono-tabular text-slate-500 shrink-0">
                        {tr.file_format.toUpperCase()} · {formatDuration(tr.duration_seconds)} · {formatFileSize(tr.file_size)}
                      </span>
                    </div>
                  ))}
                </div>
              ))}
            </div>
          )
        )}
      </section>

      {/* Exclusions & periodic resync */}
      <form
        onSubmit={handleSaveWatcherSettings}
        className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-4"
      >
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Exclusions et resynchronisation')}</h2>

        <div className="space-y-1.5">
          <label htmlFor="excluded-folders" className="text-xs font-medium text-slate-600 dark:text-slate-300 block">{tr('Dossiers exclus (séparés par des virgules)')}</label>
          <input
            id="excluded-folders"
            type="text"
            value={excludedText}
            onChange={(e) => setExcludedText(e.target.value)}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-2 text-xs font-mono-tabular text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
        </div>

        <div className="space-y-1.5 max-w-xs">
          <label htmlFor="resync-seconds" className="text-xs font-medium text-slate-600 dark:text-slate-300 block">{tr('Intervalle de resynchronisation périodique (secondes, 0 = désactivé)')}</label>
          <input
            id="resync-seconds"
            type="number"
            min={0}
            max={86400}
            value={resyncSeconds}
            onChange={(e) => setResyncSeconds(Number(e.target.value))}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-2 text-xs font-mono-tabular text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
        </div>

        <button
          type="submit"
          className="px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold"
        >{tr('Enregistrer les préférences')}</button>
      </form>

      {/* Scan history */}
      <section className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-3">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{tr('Historique des analyses')}</h2>
        {history.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">{tr('Aucune analyse effectuée.')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                  <th className="py-2 pr-3 text-left font-medium">{tr('Date')}</th>
                  <th className="py-2 px-2 text-left font-medium">{tr('Type')}</th>
                  <th className="py-2 px-2 text-left font-medium">{tr('Statut')}</th>
                  <th className="py-2 px-2 text-right font-medium">{tr('Découverts')}</th>
                  <th className="py-2 px-2 text-right font-medium">{tr('Ajoutés')}</th>
                  <th className="py-2 px-2 text-right font-medium">{tr('Maj')}</th>
                  <th className="py-2 px-2 text-right font-medium">{tr('Ignorés')}</th>
                  <th className="py-2 px-2 text-right font-medium">{tr('Absents')}</th>
                  <th className="py-2 px-2 text-right font-medium">{tr('Durée')}</th>
                  <th className="py-2 pl-2 text-right font-medium">{tr('Erreurs')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-mono-tabular">
                {history.map((entry) => (
                  <tr key={entry.id}>
                    <td className="py-2 pr-3 whitespace-nowrap text-slate-700 dark:text-slate-300">
                      {formatDateTime(entry.started_at)}
                    </td>
                    <td className="py-2 px-2 font-sans">{SCAN_WORDS[entry.scan_type] ?? entry.scan_type}</td>
                    <td className="py-2 px-2 font-sans">{SCAN_WORDS[entry.status] ?? entry.status}</td>
                    <td className="py-2 px-2 text-right">{entry.files_discovered}</td>
                    <td className="py-2 px-2 text-right">{entry.files_added}</td>
                    <td className="py-2 px-2 text-right">{entry.files_updated}</td>
                    <td className="py-2 px-2 text-right">{entry.files_skipped ?? 0}</td>
                    <td className="py-2 px-2 text-right">{entry.files_missing}</td>
                    <td className="py-2 px-2 text-right">
                      {entry.duration_seconds != null ? `${entry.duration_seconds.toFixed(1)}s` : '—'}
                    </td>
                    <td className="py-2 pl-2 text-right text-amber-600 dark:text-amber-400">
                      {entry.errors_count > 0 ? entry.errors_count : '0'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
