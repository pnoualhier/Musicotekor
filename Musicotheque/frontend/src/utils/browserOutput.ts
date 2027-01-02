import { getApiBaseUrl } from '../services/api';
import type { PlayerStatus } from '../types/musicotheque';

/** What this page can tell the server about the sound. */
export type OutputEvent = 'progress' | 'waiting' | 'paused' | 'ended' | 'blocked' | 'error';

export interface OutputLink {
  claim: (client: string, unplayable: string[]) => Promise<unknown>;
  report: (body: { client: string; load: number; seek: number; event: OutputEvent; position: number; duration: number | null }) => Promise<unknown>;
  release: (client: string) => void;
}

const FORMATS: Record<string, string[]> = {
  '.mp3': ['audio/mpeg'],
  '.flac': ['audio/flac'],
  '.ogg': ['audio/ogg; codecs="vorbis"'],
  '.oga': ['audio/ogg; codecs="vorbis"'],
  '.opus': ['audio/ogg; codecs="opus"'],
  '.wav': ['audio/wav'],
  '.m4a': ['audio/mp4; codecs="mp4a.40.2"'],
  '.aac': ['audio/aac', 'audio/mp4; codecs="mp4a.40.2"'],
  '.wma': ['audio/x-ms-wma'],
};

export function unplayableFormats(audio: Pick<HTMLAudioElement, 'canPlayType'>): string[] {
  return Object.keys(FORMATS).filter((ext) => FORMATS[ext].every((type) => audio.canPlayType(type) === ''));
}

/** Nothing to hear: playing it during a touch lets this element play later without one (phones require it). */
const SILENCE = `data:audio/wav;base64,${btoa(
  `RIFF\x84\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x40\x1f\x00\x00\x40\x1f\x00\x00\x01\x00\x08\x00data\x60\x00\x00\x00${'\x80'.repeat(96)}`
)}`;

const REPORT_EVERY_MS = 900;
// A page in the background leaves the sound to one that is being looked at.
const BACKGROUND_CLAIM_MS = 700;

/**
 * Plays in this page what the Core player asks for when the chosen engine is « browser ».
 *
 * It decides nothing: `sync` receives every state of the player and applies it to one `<audio>` element,
 * and what happens to the sound (end of the track, error, pause made by the browser) is reported to the
 * server, which owns the queue, the history and the counters.
 */
export class BrowserOutput {
  readonly client = Array.from(crypto.getRandomValues(new Uint8Array(12)), (b) => b.toString(16).padStart(2, '0')).join('');

  private status: PlayerStatus | null = null;
  private load: number | null = null;
  private seek = 0;
  /** The sound must be heard: a pause that this page did not ask for is the browser's. */
  private wanted = false;
  /** End or failure of the current load, told again until the server has moved on. */
  private outcome: 'ended' | 'error' | null = null;
  private lastReport = 0;
  private claimTimer: number | undefined;
  private claiming = false;
  private readonly timer: number;

  constructor(
    private readonly audio: HTMLAudioElement,
    private readonly link: OutputLink,
    /** On a phone the sound only comes when it is asked for. */
    private readonly onRequestOnly = false
  ) {
    audio.preload = 'auto';
    audio.addEventListener('playing', () => this.report('progress'));
    audio.addEventListener('timeupdate', () => this.beat()); // not slowed down in the background, unlike timers
    audio.addEventListener('pause', () => {
      if (this.wanted && !audio.ended && this.outcome === null) this.report('paused');
    });
    audio.addEventListener('ended', () => this.finish('ended'));
    audio.addEventListener('error', () => {
      if (this.load !== null) this.finish('error');
    });
    this.timer = window.setInterval(() => this.beat(), 1000);
  }

  get active(): boolean {
    return this.status?.engine.name === 'browser' && this.status.output?.client === this.client;
  }

  sync(status: PlayerStatus | null): void {
    this.status = status;
    const output = status?.engine.name === 'browser' ? status.output : null;
    if (!status || !output) return this.silence();
    if (output.client === null) {
      this.silence();
      if (this.onRequestOnly || output.device) return;
      if (this.claimTimer === undefined && !this.claiming) {
        this.claimTimer = window.setTimeout(() => {
          this.claimTimer = undefined;
          const now = this.status;
          if (now?.engine.name === 'browser' && now.output?.client === null) void this.takeOver();
        }, document.hasFocus() ? 0 : BACKGROUND_CLAIM_MS);
      }
      return;
    }
    if (output.client !== this.client || !status.current_track || !['playing', 'paused'].includes(status.state)) return this.silence();

    const audio = this.audio;
    if (output.load !== this.load) {
      this.wanted = false;
      this.load = output.load;
      this.seek = output.seek;
      this.outcome = null;
      audio.src = `${getApiBaseUrl()}/api/library/tracks/${status.current_track.id}/stream`;
      audio.currentTime = output.position;
    } else if (output.seek !== this.seek) {
      this.seek = output.seek;
      this.outcome = null;
      audio.currentTime = output.position;
    }
    audio.volume = Math.max(0, Math.min(1, (status.volume / 100) * output.gain));
    audio.muted = Boolean(status.muted);
    this.wanted = status.state === 'playing' && this.outcome === null;
    if (!this.wanted) audio.pause();
    else if (audio.paused) {
      const load = this.load;
      audio.play().catch((err: unknown) => {
        // The other refusals come with an `error` event, or mean that something newer was asked for.
        if (err instanceof DOMException && err.name === 'NotAllowedError' && load === this.load) this.report('blocked');
      });
    }
  }

  /** To call during a click or a touch, before `takeOver`. */
  unlock(): void {
    if (this.load !== null) return;
    this.audio.src = SILENCE;
    this.audio.play().catch(() => undefined);
  }

  /** The sound comes out of this page from now on. */
  async takeOver(): Promise<void> {
    if (this.claiming) return;
    this.claiming = true;
    try {
      await this.link.claim(this.client, unplayableFormats(this.audio));
    } finally {
      this.claiming = false;
    }
  }

  /** The page is being closed or left. */
  leave(): void {
    if (!this.active) return;
    this.link.release(this.client);
    this.silence();
  }

  dispose(): void {
    window.clearInterval(this.timer);
    window.clearTimeout(this.claimTimer);
    this.silence();
  }

  private silence(): void {
    this.wanted = false;
    this.outcome = null;
    if (this.load === null) return;
    this.load = null;
    this.audio.pause();
    this.audio.removeAttribute('src');
    this.audio.load();
  }

  private finish(outcome: 'ended' | 'error'): void {
    this.wanted = false;
    this.outcome = outcome;
    this.report(outcome);
  }

  private beat(): void {
    if (!this.active || this.load === null || this.status?.state !== 'playing') return;
    if (performance.now() - this.lastReport < REPORT_EVERY_MS) return;
    this.report(this.outcome ?? (this.audio.paused || this.audio.readyState < 3 ? 'waiting' : 'progress'));
  }

  private report(event: OutputEvent): void {
    if (!this.active || this.load === null) return;
    this.lastReport = performance.now();
    const { currentTime, duration } = this.audio;
    void this.link
      .report({
        client: this.client,
        load: this.load,
        seek: this.seek,
        event,
        position: currentTime,
        duration: Number.isFinite(duration) && duration > 0 ? duration : null,
      })
      .catch(() => undefined); // told again by the next beat
  }
}
