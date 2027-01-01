import { useEffect, useState } from 'react';
import type { AppSettings, AudioEngineInfo, PlayerStatus } from '../types/musicotheque';
import { describeNormalization, formatDb } from '../utils/audio';

type PlayerSettings = AppSettings['player'];

interface AudioSettingsProps {
  player: PlayerSettings;
  engine: AudioEngineInfo | undefined;
  status: PlayerStatus | null;
  onChange: (patch: Partial<PlayerSettings>) => void;
}

const hint = 'text-xs text-slate-500 dark:text-slate-400';
const row = 'flex items-center gap-2 text-xs text-slate-700 dark:text-slate-300';

/** Slider saved when released, so that dragging it does not send dozens of requests. */
function Slider(props: {
  label: string; value: number; min: number; max: number; step: number; disabled?: boolean;
  format: (v: number) => string; onCommit: (v: number) => void;
}) {
  const [draft, setDraft] = useState(props.value);
  useEffect(() => setDraft(props.value), [props.value]);
  const commit = () => draft !== props.value && props.onCommit(draft);
  return (
    <label className={`${row} ${props.disabled ? 'opacity-50' : ''}`}>
      <span className="w-32 shrink-0">{props.label}</span>
      <input
        type="range" min={props.min} max={props.max} step={props.step} value={draft} disabled={props.disabled}
        onChange={(e) => setDraft(Number(e.target.value))}
        onMouseUp={commit} onTouchEnd={commit} onKeyUp={commit} onBlur={commit}
        aria-label={props.label} aria-valuetext={props.format(draft)}
        className="w-48 accent-teal-600"
      />
      <span className="tabular-nums w-16">{props.format(draft)}</span>
    </label>
  );
}

export function AudioSettings({ player, engine, status, onChange }: AudioSettingsProps) {
  const canChain = Boolean(engine?.supports_gapless);
  const canFade = Boolean(engine?.supports_crossfade);
  const gainSupport = engine?.gain_support ?? 'none';
  const applied = describeNormalization(status);

  return (
    <div className="space-y-5 pt-2">
      <fieldset className="space-y-2">
        <legend className="text-xs font-semibold text-slate-800 dark:text-slate-200 pb-1">Enchaînement des morceaux</legend>
        <label className={`${row} ${canChain ? '' : 'opacity-50'}`}>
          <input
            type="checkbox" className="accent-teal-600" disabled={!canChain} checked={player.gapless}
            onChange={(e) => onChange({ gapless: e.target.checked })}
          />
          Enchaîner sans blanc
        </label>
        <label className={`${row} ${canFade ? '' : 'opacity-50'}`}>
          <input
            type="checkbox" className="accent-teal-600" disabled={!canFade} checked={player.crossfade_enabled}
            onChange={(e) => onChange({ crossfade_enabled: e.target.checked })}
          />
          Fondu enchaîné
        </label>
        <Slider
          label="Durée du fondu" min={1} max={12} step={1} value={player.crossfade_seconds}
          disabled={!canFade || !player.crossfade_enabled} format={(v) => `${v} s`}
          onCommit={(v) => onChange({ crossfade_seconds: v })}
        />
        {!canFade && (
          <p className={hint}>
            Le moteur {engine?.display_name ?? 'actif'} ne permet pas le fondu enchaîné
            {canChain ? '' : ' ni l’enchaînement sans blanc'}. {canChain ? 'VLC le permet.' : 'VLC permet les deux.'}
          </p>
        )}
        {engine?.name === 'vlc' && (
          <p className={hint}>Avec VLC, un blanc de quelques centièmes de seconde peut rester. mpv enchaîne exactement.</p>
        )}
      </fieldset>

      <fieldset className="space-y-2">
        <legend className="text-xs font-semibold text-slate-800 dark:text-slate-200 pb-1">Normalisation du volume (ReplayGain)</legend>
        <label className={row}>
          <span className="w-32 shrink-0">Mode</span>
          <select
            value={player.normalization} disabled={gainSupport === 'none'}
            onChange={(e) => onChange({ normalization: e.target.value as PlayerSettings['normalization'] })}
            className="rounded-md border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#181C25] px-2.5 py-1"
          >
            <option value="off">Désactivée</option>
            <option value="track">Par morceau</option>
            <option value="album">Par album</option>
          </select>
        </label>
        <Slider
          label="Préampli" min={-12} max={12} step={0.5} value={player.preamp_db}
          disabled={player.normalization === 'off'} format={formatDb} onCommit={(v) => onChange({ preamp_db: v })}
        />
        <label className={`${row} ${player.normalization === 'off' ? 'opacity-50' : ''}`}>
          <input
            type="checkbox" className="accent-teal-600" checked={player.prevent_clipping}
            disabled={player.normalization === 'off'}
            onChange={(e) => onChange({ prevent_clipping: e.target.checked })}
          />
          Éviter la saturation (limite le gain selon la crête du morceau)
        </label>
        <p className={hint} role="status">
          {applied ?? 'Seuls les morceaux qui contiennent déjà des informations ReplayGain sont ajustés. Vos fichiers ne sont pas modifiés.'}
        </p>
      </fieldset>
    </div>
  );
}
