import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { MusicothequeWebSocket } from '../websocket';

class FakeSocket {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static all: FakeSocket[] = [];
  readyState = 0;
  sent: string[] = [];
  onopen?: () => void;
  onclose?: () => void;
  onerror?: () => void;
  onmessage?: (e: { data: string }) => void;
  constructor(readonly url: string) {
    FakeSocket.all.push(this);
  }
  open() {
    this.readyState = 1;
    this.onopen?.();
  }
  close() {
    this.readyState = 3;
    this.onclose?.();
  }
  send(text: string) {
    this.sent.push(text);
  }
}
const last = () => FakeSocket.all[FakeSocket.all.length - 1];

beforeEach(() => {
  FakeSocket.all = [];
  vi.useFakeTimers();
  vi.stubGlobal('WebSocket', FakeSocket);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe('connexion WebSocket', () => {
  it('reste sur le serveur qui a fourni la page', () => {
    new MusicothequeWebSocket().connect();
    expect(last().url).toBe(`ws://${window.location.host}/ws`);
  });

  it('se reconnecte de moins en moins vite, puis repart de zéro après un succès', () => {
    const client = new MusicothequeWebSocket();
    const states: boolean[] = [];
    client.onStatusChange((s) => states.push(s));
    client.connect();
    last().open();
    last().close();
    vi.advanceTimersByTime(999);
    expect(FakeSocket.all).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(FakeSocket.all).toHaveLength(2);
    last().close();
    vi.advanceTimersByTime(1000);
    expect(FakeSocket.all).toHaveLength(2);
    vi.advanceTimersByTime(600);
    expect(FakeSocket.all).toHaveLength(3);
    last().open();
    last().close();
    vi.advanceTimersByTime(1000);
    expect(FakeSocket.all).toHaveLength(4);
    expect(states).toEqual([false, true, false, true, false]);
  });

  it('transmet les évènements dans l’ordre et ignore les messages illisibles', () => {
    const client = new MusicothequeWebSocket();
    const seen: string[] = [];
    const stop = client.subscribe((e) => seen.push(e.event));
    client.connect();
    last().open();
    for (const data of ['{"event":"a"}', 'pas du JSON', '{"event":"pong"}', 'null', '{"event":"b"}']) last().onmessage?.({ data });
    stop();
    last().onmessage?.({ data: '{"event":"c"}' });
    expect(seen).toEqual(['a', 'b']);
  });

  it('ne se reconnecte pas après une fermeture voulue', () => {
    const client = new MusicothequeWebSocket();
    client.connect();
    last().open();
    vi.advanceTimersByTime(20_000);
    expect(last().sent).toEqual(['ping']);
    client.disconnect();
    vi.advanceTimersByTime(60_000);
    expect(FakeSocket.all).toHaveLength(1);
  });
});
