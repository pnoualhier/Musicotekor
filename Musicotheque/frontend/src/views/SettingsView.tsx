import { useCallback, useEffect, useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  Eye,
  EyeOff,
  FolderPlus,
  HardDrive,
  RefreshCw,
  RotateCcw,
  Square,
  Trash2,
} from 'lucide-react';
import { api } from '../services/api';
import type {
  AppSettings,
  AudioEngineInfo,
  ScanHistoryEntry,
  ScanLocation,
  ScannerProgress,
  WatcherStatus,
} from '../types/musicotheque';
import { availabilityLabel, formatDateTime } from '../utils/format';

interface SettingsViewProps {
  scannerProgress: ScannerProgress | null;
  watcherStatus: WatcherStatus | null;
  activeEngine: string;
  refreshToken: number;
  onLibraryChanged: () => void;
  onNotify: (tone: 'success' | 'warning' | 'error' | 'info', title: string, detail?: string) => void;
}

export function SettingsView({
  scannerProgress,
  watcherStatus,
  activeEngine,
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

  const loadAll = useCallback(async () => {
    try {
      const [locRes, histRes, engRes, setRes] = await Promise.all([
        api.getLocations(),
        api.getScanHistory(20),
        api.getEngines(),
        api.getSettings(),
      ]);
      setLocations(locRes.items);
      setHistory(histRes.items);
      setEngines(engRes.engines);
      setSettings(setRes.settings);
      setConfigPath(setRes.config_path);
      setExcludedText((setRes.settings.excluded_directories ?? []).join(', '));
      setResyncSeconds(setRes.settings.watcher?.resync_interval_seconds ?? 300);
    } catch (err) {
      onNotify('error', 'Erreur chargement paramètres', err instanceof Error ? err.message : undefined);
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
      onNotify('success', 'Dossier ajouté', loc.path);
      await loadAll();
      onLibraryChanged();
      // Trigger immediate scan for the newly added location.
      await api.startScan({ location_ids: [loc.id], full_rebuild: false }).catch(() => undefined);
    } catch (err) {
      onNotify('error', 'Ajout impossible', err instanceof Error ? err.message : undefined);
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
      onNotify('error', 'Mise à jour impossible', err instanceof Error ? err.message : undefined);
    }
  };

  const handleRemoveLocation = async (locId: number) => {
    try {
      await api.deleteLocation(locId);
      setConfirmRemoveId(null);
      onNotify('info', 'Emplacement retiré', 'Les fichiers musicaux originaux ont été conservés intacts.');
      await loadAll();
      onLibraryChanged();
    } catch (err) {
      onNotify('error', 'Suppression impossible', err instanceof Error ? err.message : undefined);
    }
  };

  const handleStartScan = async (fullRebuild: boolean, locationIds?: number[]) => {
    try {
      await api.startScan({ location_ids: locationIds, full_rebuild: fullRebuild });
      onNotify(
        'info',
        fullRebuild ? 'Reconstruction complète lancée' : 'Analyse incrémentale lancée'
      );
    } catch (err) {
      onNotify('warning', 'Scan indisponible', err instanceof Error ? err.message : undefined);
    }
  };

  const handleStopScan = async () => {
    try {
      await api.stopScan();
      onNotify('info', 'Arrêt du scan demandé');
    } catch (err) {
      onNotify('error', 'Erreur arrêt du scan', err instanceof Error ? err.message : undefined);
    }
  };

  const handleSelectEngine = async (engineName: string) => {
    try {
      await api.selectEngine(engineName);
      onNotify('success', 'Moteur audio modifié', engineName);
      await loadAll();
    } catch (err) {
      onNotify('error', 'Changement impossible', err instanceof Error ? err.message : undefined);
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
      onNotify('success', 'Paramètres enregistrés');
      await loadAll();
    } catch (err) {
      onNotify('error', 'Enregistrement impossible', err instanceof Error ? err.message : undefined);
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
      onNotify('error', 'Mise à jour impossible', err instanceof Error ? err.message : undefined);
    }
  };

  const scanRunning = Boolean(scannerProgress?.running);

  return (
    <div className="space-y-8 max-w-5xl">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-slate-100">
          Paramètres de la bibliothèque
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400 mt-1">
          Configuration persistante : <span className="font-mono-tabular text-xs">{configPath || 'config.json'}</span>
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
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
              Indexation et surveillance automatique
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              {watcherStatus?.running
                ? `Surveillance active sur ${watcherStatus.watched_locations.filter((w) => w.active).length} dossier(s)`
                : 'Surveillance automatique inactive'}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {scanRunning ? (
              <button
                type="button"
                onClick={handleStopScan}
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-rose-600 hover:bg-rose-700 text-white text-xs font-semibold whitespace-nowrap"
              >
                <Square className="w-3.5 h-3.5 fill-current" />
                Arrêter le scan
              </button>
            ) : (
              <>
                <button
                  type="button"
                  disabled={locations.length === 0}
                  onClick={() => handleStartScan(false)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold disabled:opacity-40 whitespace-nowrap"
                >
                  <RefreshCw className="w-3.5 h-3.5" />
                  Analyser la bibliothèque
                </button>
                <button
                  type="button"
                  disabled={locations.length === 0}
                  onClick={() => handleStartScan(true)}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-40 whitespace-nowrap"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  Reconstruire l&apos;index
                </button>
              </>
            )}
            <button
              type="button"
              onClick={handleToggleGlobalWatcher}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-800 whitespace-nowrap"
            >
              {settings?.watcher?.enabled ? (
                <>
                  <Eye className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />
                  Surveillance ON
                </>
              ) : (
                <>
                  <EyeOff className="w-3.5 h-3.5" />
                  Surveillance OFF
                </>
              )}
            </button>
          </div>
        </div>

        {scannerProgress && (scanRunning || scannerProgress.phase === 'completed') && (
          <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-[#161A23] px-4 py-3 text-xs space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <span className="font-semibold text-slate-800 dark:text-slate-200">
                {scanRunning ? `Scan en cours (${scannerProgress.phase})` : 'Dernier scan terminé'}
              </span>
              <span className="font-mono-tabular text-slate-500 dark:text-slate-400">
                {scannerProgress.discovered} découverts · {scannerProgress.added} ajoutés · {scannerProgress.updated} maj · {scannerProgress.errors_count} err.
              </span>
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
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Emplacements musicaux
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Retirer un emplacement ne supprime jamais les fichiers originaux sur vos disques.
          </p>
        </div>

        <form onSubmit={handleAddLocation} className="grid grid-cols-1 sm:grid-cols-[minmax(0,2fr)_minmax(0,1fr)_auto] gap-2.5 items-center">
          <input
            type="text"
            value={newPath}
            onChange={(e) => setNewPath(e.target.value)}
            placeholder="Chemin absolu (ex : /home/utilisateur/Musique)"
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-2 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
          <input
            type="text"
            value={newLabel}
            onChange={(e) => setNewLabel(e.target.value)}
            placeholder="Libellé optionnel"
            className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-2 text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
          <button
            type="submit"
            disabled={!newPath.trim() || busy}
            className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-teal-600 hover:bg-teal-700 dark:bg-teal-500 dark:hover:bg-teal-400 text-white dark:text-slate-950 text-xs font-semibold disabled:opacity-40 whitespace-nowrap"
          >
            <FolderPlus className="w-4 h-4" />
            Ajouter
          </button>
        </form>

        <label className="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-400 cursor-pointer">
          <input
            type="checkbox"
            checked={newRemovable}
            onChange={(e) => setNewRemovable(e.target.checked)}
            className="rounded border-slate-300 dark:border-slate-700 accent-teal-600"
          />
          Disque externe / support amovible
        </label>

        {locations.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400 py-6 text-center border border-dashed border-slate-200 dark:border-slate-800 rounded-lg">
            Aucun dossier configuré pour l&apos;instant.
          </p>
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
                    <p className="text-[11px] text-slate-400 dark:text-slate-500 tabular-nums">
                      {loc.track_count} morceaux · Dernier scan : {formatDateTime(loc.last_scanned_at)}
                      {watcherInfo?.active ? ' · Watcher actif' : ''}
                    </p>
                    {(loc.last_error || watcherInfo?.last_error) && (
                      <p className="text-xs text-amber-700 dark:text-amber-400">
                        {loc.last_error || watcherInfo?.last_error}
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
                      {loc.enabled ? 'Actif' : 'Désactivé'}
                    </button>
                    <button
                      type="button"
                      onClick={() => handleToggleLocation(loc, 'watch_enabled')}
                      className="px-2.5 py-1.5 rounded-md border border-slate-200 dark:border-slate-700 text-xs text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 whitespace-nowrap"
                    >
                      {loc.watch_enabled ? 'Surveillé' : 'Non surveillé'}
                    </button>
                    <button
                      type="button"
                      disabled={scanRunning || !loc.enabled}
                      onClick={() => handleStartScan(false, [loc.id])}
                      aria-label="Scanner ce dossier"
                      className="p-1.5 rounded-md border border-slate-200 dark:border-slate-700 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 disabled:opacity-35"
                    >
                      <RefreshCw className="w-3.5 h-3.5" />
                    </button>
                    {confirmRemoveId === loc.id ? (
                      <div className="flex items-center gap-1">
                        <button
                          type="button"
                          onClick={() => handleRemoveLocation(loc.id)}
                          className="px-2 py-1.5 rounded-md bg-rose-600 text-white text-xs font-semibold whitespace-nowrap"
                        >
                          Retirer
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmRemoveId(null)}
                          className="px-2 py-1.5 rounded-md border border-slate-300 dark:border-slate-700 text-xs whitespace-nowrap"
                        >
                          Annuler
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmRemoveId(loc.id)}
                        aria-label="Retirer cet emplacement"
                        className="p-1.5 rounded-md border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-rose-600 dark:hover:text-rose-400"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Audio engine selection */}
      <section className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-3">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
            Moteur de lecture audio
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Moteur actif : <strong className="text-slate-800 dark:text-slate-200">{activeEngine}</strong>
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
                    {eng.display_name}
                  </span>
                  <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400">
                    {isActive ? 'Actif' : eng.available ? 'Disponible' : 'Absent'}
                  </span>
                </div>
                <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">{eng.notes}</p>
              </button>
            );
          })}
        </div>
      </section>

      {/* Exclusions & periodic resync */}
      <form
        onSubmit={handleSaveWatcherSettings}
        className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-4"
      >
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          Exclusions et resynchronisation
        </h2>

        <div className="space-y-1.5">
          <label className="text-xs font-medium text-slate-600 dark:text-slate-300 block">
            Dossiers exclus (séparés par des virgules)
          </label>
          <input
            type="text"
            value={excludedText}
            onChange={(e) => setExcludedText(e.target.value)}
            className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-3 py-2 text-xs font-mono-tabular text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/40"
          />
        </div>

        <div className="space-y-1.5 max-w-xs">
          <label className="text-xs font-medium text-slate-600 dark:text-slate-300 block">
            Intervalle de resynchronisation périodique (secondes, 0 = désactivé)
          </label>
          <input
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
        >
          Enregistrer les préférences
        </button>
      </form>

      {/* Scan history */}
      <section className="rounded-xl border border-slate-200 dark:border-slate-800/90 bg-white dark:bg-[#12151C] p-5 space-y-3">
        <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
          Historique des analyses
        </h2>
        {history.length === 0 ? (
          <p className="text-xs text-slate-500 dark:text-slate-400">Aucune analyse effectuée.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-xs border-collapse">
              <thead>
                <tr className="border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                  <th className="py-2 pr-3 text-left font-medium">Date</th>
                  <th className="py-2 px-2 text-left font-medium">Type</th>
                  <th className="py-2 px-2 text-left font-medium">Statut</th>
                  <th className="py-2 px-2 text-right font-medium">Découverts</th>
                  <th className="py-2 px-2 text-right font-medium">Ajoutés</th>
                  <th className="py-2 px-2 text-right font-medium">Maj</th>
                  <th className="py-2 px-2 text-right font-medium">Absents</th>
                  <th className="py-2 pl-2 text-right font-medium">Erreurs</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 font-mono-tabular">
                {history.map((entry) => (
                  <tr key={entry.id}>
                    <td className="py-2 pr-3 whitespace-nowrap text-slate-700 dark:text-slate-300">
                      {formatDateTime(entry.started_at)}
                    </td>
                    <td className="py-2 px-2 font-sans">{entry.scan_type}</td>
                    <td className="py-2 px-2 font-sans">{entry.status}</td>
                    <td className="py-2 px-2 text-right">{entry.files_discovered}</td>
                    <td className="py-2 px-2 text-right">{entry.files_added}</td>
                    <td className="py-2 px-2 text-right">{entry.files_updated}</td>
                    <td className="py-2 px-2 text-right">{entry.files_missing}</td>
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
