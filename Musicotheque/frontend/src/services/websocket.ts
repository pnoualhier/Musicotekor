import type { WsEnvelope } from '../types/musicotheque';
import { getWsUrl } from './api';

type EventHandler = (envelope: WsEnvelope) => void;
type StatusHandler = (connected: boolean) => void;

export class MusicothequeWebSocket {
  private socket: WebSocket | null = null;
  private closedByUser = false;
  private retryAttempt = 0;
  private reconnectTimer: number | null = null;
  private pingTimer: number | null = null;
  private eventHandlers = new Set<EventHandler>();
  private statusHandlers = new Set<StatusHandler>();
  private connected = false;

  constructor() {
    // A phone taken out of the pocket: no need to wait for the next attempt.
    document.addEventListener('visibilitychange', () => {
      if (document.visibilityState !== 'visible' || this.reconnectTimer === null) return;
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
      this.connect();
    });
  }

  subscribe(handler: EventHandler): () => void {
    this.eventHandlers.add(handler);
    return () => {
      this.eventHandlers.delete(handler);
    };
  }

  onStatusChange(handler: StatusHandler): () => void {
    this.statusHandlers.add(handler);
    handler(this.connected);
    return () => {
      this.statusHandlers.delete(handler);
    };
  }

  private setConnected(value: boolean): void {
    if (this.connected === value) return;
    this.connected = value;
    this.statusHandlers.forEach((h) => h(value));
  }

  connect(): void {
    this.closedByUser = false;
    if (this.socket && (this.socket.readyState === WebSocket.OPEN || this.socket.readyState === WebSocket.CONNECTING)) {
      return;
    }

    let ws: WebSocket;
    try {
      ws = new WebSocket(getWsUrl());
    } catch {
      this.scheduleReconnect();
      return;
    }
    this.socket = ws;

    ws.onopen = () => {
      this.retryAttempt = 0;
      this.setConnected(true);
      this.startPing();
    };

    ws.onmessage = (event) => {
      try {
        const parsed = JSON.parse(String(event.data)) as WsEnvelope;
        if (parsed && parsed.event && parsed.event !== 'pong') {
          this.eventHandlers.forEach((handler) => handler(parsed));
        }
      } catch {
        // Ignore malformed frame.
      }
    };

    ws.onerror = () => {
      this.setConnected(false);
    };

    ws.onclose = () => {
      this.stopPing();
      this.socket = null;
      this.setConnected(false);
      if (!this.closedByUser) {
        this.scheduleReconnect();
      }
    };
  }

  disconnect(): void {
    this.closedByUser = true;
    this.stopPing();
    if (this.reconnectTimer !== null) {
      window.clearTimeout(this.reconnectTimer);
      this.reconnectTimer = null;
    }
    if (this.socket) {
      this.socket.close(1000, 'Client closing');
      this.socket = null;
    }
    this.setConnected(false);
  }

  private startPing(): void {
    this.stopPing();
    this.pingTimer = window.setInterval(() => {
      if (this.socket && this.socket.readyState === WebSocket.OPEN) {
        this.socket.send('ping');
      }
    }, 20000);
  }

  private stopPing(): void {
    if (this.pingTimer !== null) {
      window.clearInterval(this.pingTimer);
      this.pingTimer = null;
    }
  }

  private scheduleReconnect(): void {
    if (this.reconnectTimer !== null || this.closedByUser) return;
    const delay = Math.min(1000 * Math.pow(1.6, this.retryAttempt), 10000);
    this.retryAttempt += 1;
    this.reconnectTimer = window.setTimeout(() => {
      this.reconnectTimer = null;
      this.connect();
    }, delay);
  }
}

export const wsClient = new MusicothequeWebSocket();
