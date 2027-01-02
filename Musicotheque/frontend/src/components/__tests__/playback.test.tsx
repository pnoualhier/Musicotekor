import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { api } from '../../services/api';
import { makeStatus, makeTrack } from '../../test/factories';
import type { AppSettings, AudioEngineInfo, LyricsResponse } from '../../types/musicotheque';
import { describeNormalization, formatDb } from '../../utils/audio';
import { positionNow } from '../../utils/playbackPosition';
import { AudioSettings } from '../AudioSettings';
import { LyricsPanel, activeLine } from '../LyricsPanel';
import { PlayerBar } from '../PlayerBar';
import { TrackDetailsDialog } from '../TrackDetailsDialog';

const lyrics = (patch: Partial<LyricsResponse> = {}): LyricsResponse => ({
  track_id: 1, found: true, synced: true, source: 'lrc', metadata: {}, warnings: [],
  lines: [{ time: 10, text: 'Première' }, { time: 20, text: 'Deuxième' }, { time: 30, text: '' }], ...patch,
});

afterEach(() => {
  vi.useRealTimers();
});

describe('position de lecture', () => {
  it('avance seulement pendant la lecture et ne dépasse pas la durée', () => {
    const at = makeStatus({ position_seconds: 30, duration_seconds: 60, received_at: 1000 });
    expect(positionNow(at, 6000)).toBe(35);
    expect(positionNow({ ...at, state: 'paused' }, 6000)).toBe(30);
    expect(positionNow(at, 999_000)).toBe(60);
  });
});

describe('paroles', () => {
  it('trouve la ligne active', () => {
    const { lines } = lyrics();
    expect([0, 10, 19.9, 20, 500].map((t) => activeLine(lines, t))).toEqual([-1, 0, 0, 1, 2]);
  });

  it('suit la position réelle du lecteur et permet de s’y déplacer', async () => {
    vi.spyOn(api, 'getLyrics').mockResolvedValue(lyrics());
    const onSeek = vi.fn();
    const props = { onClose: vi.fn(), onSeek, onResync: vi.fn() };
    const { rerender } = render(<LyricsPanel {...props} status={makeStatus({ state: 'paused', position_seconds: 12 })} />);
    expect(await screen.findByText('Première')).toHaveAttribute('aria-current', 'true');
    rerender(<LyricsPanel {...props} status={makeStatus({ state: 'paused', position_seconds: 21 })} />);
    await waitFor(() => expect(screen.getByText('Deuxième')).toHaveAttribute('aria-current', 'true'));
    expect(screen.getByText('Première')).not.toHaveAttribute('aria-current');
    await userEvent.click(screen.getByText('Première'));
    expect(onSeek).toHaveBeenCalledWith(10);
  });

  it('change de paroles avec le morceau et ignore une réponse en retard', async () => {
    let answerFirst: (value: LyricsResponse) => void = () => undefined;
    vi.spyOn(api, 'getLyrics').mockImplementation((id) =>
      id === 1
        ? new Promise((resolve) => { answerFirst = resolve; })
        : Promise.resolve(lyrics({ synced: false, source: 'tag', lines: [{ time: null, text: 'Texte simple' }] }))
    );
    const props = { onClose: vi.fn(), onSeek: vi.fn(), onResync: vi.fn() };
    const { rerender } = render(<LyricsPanel {...props} status={makeStatus()} />);
    rerender(<LyricsPanel {...props} status={makeStatus({ current_track: makeTrack(2) })} />);
    expect(await screen.findByText('Texte simple')).toBeInTheDocument();
    await act(async () => answerFirst(lyrics()));
    expect(screen.queryByText('Première')).not.toBeInTheDocument();
    expect(screen.getByText(/Non synchronisées/)).toBeInTheDocument();
  });

  it('signale clairement l’absence de paroles', async () => {
    vi.spyOn(api, 'getLyrics').mockResolvedValue(lyrics({ found: false, synced: false, source: null, lines: [] }));
    render(<LyricsPanel status={makeStatus()} onClose={vi.fn()} onSeek={vi.fn()} onResync={vi.fn()} />);
    expect(await screen.findByText('Pas de paroles pour ce morceau')).toBeInTheDocument();
  });
});

describe('ReplayGain', () => {
  it('distingue morceau et album dans les détails', async () => {
    vi.spyOn(api, 'getTrackReplayGain').mockResolvedValue({ track_gain_db: -6.5, track_peak: 0.98, album_gain_db: null, album_peak: null });
    vi.spyOn(api, 'getLyrics').mockResolvedValue(lyrics({ found: false }));
    render(<TrackDetailsDialog track={makeTrack(1)} onClose={vi.fn()} />);
    expect(await screen.findByText('−6,5 dB, crête 0,98')).toBeInTheDocument();
    expect(screen.getByText('Absent')).toBeInTheDocument();
  });

  it('explique ce qui est réellement appliqué', () => {
    const gain = { mode: 'track', gain_db: -3, applied: true, limited: false, reason: 'applied' };
    expect(formatDb(2)).toBe('+2,0 dB');
    expect(describeNormalization(makeStatus({ normalization: gain }))).toContain('−3,0 dB appliqué');
    expect(describeNormalization(makeStatus({ normalization: { ...gain, applied: false, reason: 'no_tag' } }))).toContain('aucune information');
    expect(describeNormalization(makeStatus({ normalization: { ...gain, mode: 'off' } }))).toBeNull();
  });
});

describe('réglages audio', () => {
  const player = {
    gapless: true, crossfade_enabled: true, crossfade_seconds: 4, normalization: 'off', preamp_db: 0, prevent_clipping: true,
  } as AppSettings['player'];
  const engine = (patch: Partial<AudioEngineInfo>): AudioEngineInfo => ({
    name: 'vlc', display_name: 'VLC', supports_seek: true, supports_live_pause: true, notes: '',
    supports_gapless: true, supports_crossfade: true, gain_support: 'full', ...patch,
  });

  it('désactive ce que le moteur ne sait pas faire, avec une explication', () => {
    render(<AudioSettings onOpenEqualizer={vi.fn()} player={player} status={null} onChange={vi.fn()} engine={engine({ name: 'mpv', display_name: 'MPV', supports_crossfade: false })} />);
    expect(screen.getByLabelText('Fondu enchaîné')).toBeDisabled();
    expect(screen.getByLabelText('Enchaîner sans blanc')).toBeEnabled();
    expect(screen.getByText(/ne permet pas le fondu enchaîné/)).toBeInTheDocument();
  });

  it('enregistre la durée du fondu une seule fois, au relâchement', async () => {
    const onChange = vi.fn();
    render(<AudioSettings onOpenEqualizer={vi.fn()} player={player} status={null} onChange={onChange} engine={engine({})} />);
    const slider = screen.getByLabelText('Durée du fondu');
    fireEvent.change(slider, { target: { value: '7' } });
    fireEvent.change(slider, { target: { value: '9' } });
    expect(onChange).not.toHaveBeenCalled();
    fireEvent.mouseUp(slider);
    expect(onChange).toHaveBeenCalledExactlyOnceWith({ crossfade_seconds: 9 });
    await userEvent.selectOptions(screen.getByLabelText('Mode'), 'album');
    expect(onChange).toHaveBeenLastCalledWith({ normalization: 'album' });
  });
});

describe('barre de lecture', () => {
  const handlers = () => ({
    onToggleQueue: vi.fn(), onToggleLyrics: vi.fn(), onOpenEqualizer: vi.fn(), onPlayPause: vi.fn(), onStop: vi.fn(), onNext: vi.fn(), onPrevious: vi.fn(),
    onSeek: vi.fn(), onVolumeChange: vi.fn(), onToggleMute: vi.fn(), onToggleShuffle: vi.fn(), onCycleRepeat: vi.fn(), onToggleFavorite: vi.fn(),
  });

  it('relie chaque bouton à sa commande', async () => {
    const h = handlers();
    render(<PlayerBar status={makeStatus()} queueOpen={false} lyricsOpen {...h} />);
    for (const [name, spy] of [
      ['Pause', h.onPlayPause], ['Suivant', h.onNext], ['Précédent', h.onPrevious], ['Arrêt', h.onStop],
      ['Couper le son', h.onToggleMute], ['Paroles', h.onToggleLyrics], ["File d'attente, 3 morceaux", h.onToggleQueue],
    ] as const) {
      await userEvent.click(screen.getByRole('button', { name }));
      expect(spy).toHaveBeenCalledTimes(1);
    }
    expect(screen.getByRole('button', { name: 'Paroles' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('la barre de progression se pilote au clavier', async () => {
    const h = handlers();
    render(<PlayerBar status={makeStatus({ state: 'paused', position_seconds: 100 })} queueOpen={false} lyricsOpen={false} {...h} />);
    const slider = screen.getByLabelText('Position de lecture');
    expect(slider).toHaveAttribute('aria-valuetext', '1:40 sur 3:00');
    slider.focus();
    await userEvent.keyboard('{ArrowRight}{PageUp}{End}{Home}{ArrowLeft}');
    expect(h.onSeek.mock.calls.map(([v]) => v)).toEqual([105, 135, 180, 0, 0]);
  });
});
