import { describe, expect, it } from 'vitest';
import type { PlayerStatus } from '../../types/musicotheque';
import { newerStatus } from '../api';

const state = (revision: number | undefined, volume: number) => ({ revision, volume }) as PlayerStatus;

describe('order of the player states', () => {
  it('an answer that took longer does not replace a newer state', () => {
    expect(newerStatus(state(8, 30), state(5, 80))?.volume).toBe(30);
    expect(newerStatus(state(8, 30), state(9, 35))?.volume).toBe(35);
  });
  it('a change shown at once, before the answer, is kept (same revision)', () => {
    expect(newerStatus(state(8, 30), state(8, 40))?.volume).toBe(40);
  });
  it('accepts a first state and servers without revision', () => {
    expect(newerStatus(null, state(1, 50))?.volume).toBe(50);
    expect(newerStatus(state(8, 30), state(undefined, 50))?.volume).toBe(50);
  });
});
