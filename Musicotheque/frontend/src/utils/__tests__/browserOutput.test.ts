import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { PlayerStatus } from '../../types/musicotheque';
import { BrowserOutput, unplayableFormats } from '../browserOutput';

/** An `<audio>` element that only remembers what it is told. */
class FakeAudio extends EventTarget {
  src = '';
  preload = '';
  currentTime = 0;
  duration = NaN;
  volume = 1;
  muted = false;
  paused = true;
  ended = false;
  readyState = 4;
  refuse: string | null = null;
  play = vi.fn(async () => {
    if (this.refuse) throw new DOMException('', this.refuse);
    this.paused = false;
  });
  pause = vi.fn(() => {
    if (this.paused) return;
    this.paused = true;
    this.dispatchEvent(new Event('pause'));
  });
  load = vi.fn();
  canPlayType = vi.fn(() => 'maybe');
  removeAttribute = vi.fn(() => void (this.src = ''));
}

let audio: FakeAudio;
let output: BrowserOutput;
const link = { claim: vi.fn(async () => undefined), report: vi.fn(async () => undefined), release: vi.fn() };
const events = () => (link.report.mock.calls as unknown as Array<[{ event: string }]>).map(([body]) => body.event);

const status = (changes: Record<string, unknown> = {}, out: Record<string, unknown> = {}) =>
  ({
    state: 'playing',
    volume: 80,
    muted: false,
    current_track: { id: 7 },
    engine: { name: 'browser' },
    output: { client: output.client, load: 1, seek: 0, position: 0, gain: 1, ...out },
    ...changes,
  }) as unknown as PlayerStatus;

beforeEach(() => {
  vi.useFakeTimers();
  vi.clearAllMocks();
  audio = new FakeAudio();
  output = new BrowserOutput(audio as unknown as HTMLAudioElement, link);
});
afterEach(() => {
  output.dispose();
  vi.useRealTimers();
});

describe('BrowserOutput', () => {
  it('applies the state of the player, and nothing twice', () => {
    output.sync(status({ volume: 50 }, { position: 12, gain: 0.5 }));
    expect(audio.src).toContain('/api/library/tracks/7/stream');
    expect([audio.currentTime, audio.volume, audio.paused]).toEqual([12, 0.25, false]);
    audio.currentTime = 20;
    output.sync(status());
    expect([audio.currentTime, audio.play.mock.calls.length]).toEqual([20, 1]);
    output.sync(status({}, { seek: 1, position: 33 }));
    expect(audio.currentTime).toBe(33);
    output.sync(status({ state: 'paused' }, { seek: 1 }));
    expect(audio.paused).toBe(true);
    expect(events()).not.toContain('paused'); // the player asked for it
    output.sync(status({ state: 'stopped' }, { load: 2 }));
    expect(audio.src).toBe('');
  });

  it('tells the end until the player has moved on, and does not start the track again', () => {
    output.sync(status());
    audio.ended = audio.paused = true;
    audio.dispatchEvent(new Event('pause'));
    audio.dispatchEvent(new Event('ended'));
    output.sync(status()); // a state sent before the server knew
    expect(audio.play).toHaveBeenCalledTimes(1);
    vi.advanceTimersByTime(2100);
    expect(events()).toEqual(['ended', 'ended', 'ended']);
    audio.ended = false;
    output.sync(status({ current_track: { id: 8 } }, { load: 2 }));
    expect([audio.src.includes('/8/'), audio.paused]).toEqual([true, false]);
  });

  it('reports a pause made by the browser and a refused start', async () => {
    output.sync(status());
    audio.pause();
    expect(events()).toEqual(['paused']);
    audio.refuse = 'NotAllowedError';
    output.sync(status({}, { load: 2 }));
    await vi.advanceTimersByTimeAsync(0);
    expect(events()).toEqual(['paused', 'blocked']);
  });

  it('stays silent when another page or another engine plays', () => {
    output.sync(status());
    output.sync(status({}, { client: 'another-page' }));
    expect([audio.paused, audio.src]).toEqual([true, '']);
    output.sync(status({ engine: { name: 'vlc' }, output: null }));
    vi.advanceTimersByTime(3000);
    expect([link.report.mock.calls.length, link.claim.mock.calls.length]).toEqual([0, 0]);
    output.leave();
    expect(link.release).not.toHaveBeenCalled();
  });

  it('takes the sound when no page has it, once, later when it is in the background', () => {
    const focus = vi.spyOn(document, 'hasFocus').mockReturnValue(false);
    output.sync(status({}, { client: null }));
    output.sync(status({}, { client: null }));
    vi.advanceTimersByTime(500);
    expect(link.claim).not.toHaveBeenCalled();
    vi.advanceTimersByTime(300);
    expect(link.claim).toHaveBeenCalledTimes(1);
    focus.mockRestore();
  });

  it('lists the formats the browser refuses', () => {
    expect(unplayableFormats({ canPlayType: (type) => (type.includes('mpeg') ? 'maybe' : '') })).not.toContain('.mp3');
    expect(unplayableFormats({ canPlayType: (type) => (type.includes('mp4') ? 'probably' : '') })).toEqual(['.mp3', '.flac', '.ogg', '.oga', '.opus', '.wav', '.wma']);
  });
});
