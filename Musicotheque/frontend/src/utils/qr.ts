/**
 * QR code of a short address: version 4 (33 × 33), level M, bytes, up to 62 characters.
 * One fixed version is enough here, and keeps this file small (no library, nothing asked to the Internet).
 */
export const QR_SIZE = 33;
const DATA_BYTES = 64; // two blocks of 32, each followed by 18 correction bytes
const EC_BYTES = 18;
export const QR_MAX_LENGTH = 62;

const EXP = new Uint8Array(512);
const LOG = new Uint8Array(256);
for (let i = 0, x = 1; i < 255; i += 1) {
  EXP[i] = EXP[i + 255] = x;
  LOG[x] = i;
  x = (x << 1) ^ (x & 0x80 ? 0x11d : 0);
}
const times = (a: number, b: number) => (a && b ? EXP[LOG[a] + LOG[b]] : 0);

/** Reed-Solomon remainder of a block. */
function correction(block: number[]): number[] {
  let generator = [1];
  for (let i = 0; i < EC_BYTES; i += 1) {
    const next = new Array<number>(generator.length + 1).fill(0);
    generator.forEach((c, j) => {
      next[j] ^= c;
      next[j + 1] ^= times(c, EXP[i]);
    });
    generator = next;
  }
  const rest = [...block, ...new Array<number>(EC_BYTES).fill(0)];
  for (let i = 0; i < block.length; i += 1) {
    const factor = rest[i];
    generator.forEach((c, j) => (rest[i + j] ^= times(c, factor)));
  }
  return rest.slice(block.length);
}

function codewords(text: string): number[] {
  const bytes = new TextEncoder().encode(text);
  if (bytes.length > QR_MAX_LENGTH) throw new RangeError('Address too long for the QR code');
  const bits: number[] = [];
  const push = (value: number, length: number) => {
    for (let i = length - 1; i >= 0; i -= 1) bits.push((value >> i) & 1);
  };
  push(0b0100, 4);
  push(bytes.length, 8);
  bytes.forEach((b) => push(b, 8));
  push(0, Math.min(4, DATA_BYTES * 8 - bits.length));
  while (bits.length % 8) bits.push(0);
  const data: number[] = [];
  for (let i = 0; i < bits.length; i += 8) data.push(parseInt(bits.slice(i, i + 8).join(''), 2));
  for (let pad = 0xec; data.length < DATA_BYTES; pad ^= 0xec ^ 0x11) data.push(pad);
  const blocks = [data.slice(0, 32), data.slice(32)];
  const checks = blocks.map(correction);
  const mixed = (parts: number[][]) => parts[0].flatMap((value, i) => [value, parts[1][i]]);
  return [...mixed(blocks), ...mixed(checks)];
}

const MASKS: Array<(r: number, c: number) => boolean> = [
  (r, c) => (r + c) % 2 === 0,
  (r) => r % 2 === 0,
  (_, c) => c % 3 === 0,
  (r, c) => (r + c) % 3 === 0,
  (r, c) => (Math.floor(r / 2) + Math.floor(c / 3)) % 2 === 0,
  (r, c) => ((r * c) % 2) + ((r * c) % 3) === 0,
  (r, c) => (((r * c) % 2) + ((r * c) % 3)) % 2 === 0,
  (r, c) => (((r + c) % 2) + ((r * c) % 3)) % 2 === 0,
];

/** How hard to read a drawing is (long runs, blocks, false corners, imbalance). */
function penalty(m: boolean[][]): number {
  let score = 0;
  const lines = [...m, ...m.map((_, c) => m.map((row) => row[c]))];
  for (const line of lines) {
    let run = 1;
    for (let i = 1; i <= line.length; i += 1) {
      if (line[i] === line[i - 1]) run += 1;
      else {
        if (run >= 5) score += run - 2;
        run = 1;
      }
    }
    const text = line.map(Number).join('');
    for (const corner of ['10111010000', '00001011101']) {
      for (let at = text.indexOf(corner); at >= 0; at = text.indexOf(corner, at + 1)) score += 40;
    }
  }
  for (let r = 1; r < QR_SIZE; r += 1)
    for (let c = 1; c < QR_SIZE; c += 1)
      if (m[r][c] === m[r - 1][c] && m[r][c] === m[r][c - 1] && m[r][c] === m[r - 1][c - 1]) score += 3;
  const dark = m.flat().filter(Boolean).length / (QR_SIZE * QR_SIZE);
  return score + Math.floor(Math.abs(dark - 0.5) * 20) * 10;
}

function draw(bits: number[], mask: number): boolean[][] {
  const m = Array.from({ length: QR_SIZE }, () => new Array<boolean | null>(QR_SIZE).fill(null));
  const square = (row: number, col: number, size: number, dark: (distance: number) => boolean) => {
    for (let r = 0; r < size; r += 1)
      for (let c = 0; c < size; c += 1) {
        const half = (size - 1) / 2;
        const y = row + r;
        const x = col + c;
        if (m[y]?.[x] !== undefined) m[y][x] = dark(Math.max(Math.abs(r - half), Math.abs(c - half)));
      }
  };
  for (const [row, col] of [[-1, -1], [-1, QR_SIZE - 8], [QR_SIZE - 8, -1]]) square(row, col, 9, (d) => d !== 2 && d !== 4);
  square(24, 24, 5, (d) => d !== 1);
  for (let i = 8; i < QR_SIZE - 8; i += 1) m[6][i] = m[i][6] = i % 2 === 0;

  // Level M (00) and mask, protected by their own code, written twice.
  let format = mask << 10;
  for (let i = 14; i >= 10; i -= 1) if ((format >> i) & 1) format ^= 0x537 << (i - 10);
  format = ((mask << 10) | format) ^ 0x5412;
  for (let i = 0; i < 15; i += 1) {
    const dark = ((format >> i) & 1) === 1;
    m[i < 6 ? i : i < 8 ? i + 1 : QR_SIZE - 15 + i][8] = dark;
    m[8][i < 8 ? QR_SIZE - 1 - i : i === 8 ? 7 : 14 - i] = dark;
  }
  m[QR_SIZE - 8][8] = true;

  let at = 0;
  for (let right = QR_SIZE - 1, up = true; right > 0; right -= 2, up = !up) {
    if (right === 6) right = 5;
    for (let step = 0; step < QR_SIZE; step += 1) {
      const r = up ? QR_SIZE - 1 - step : step;
      for (const c of [right, right - 1]) {
        if (m[r][c] !== null) continue;
        m[r][c] = (bits[at] === 1) !== MASKS[mask](r, c);
        at += 1;
      }
    }
  }
  return m as boolean[][];
}

/** Rows of modules, true for the dark ones. `mask` is only given by the tests. */
export function qrMatrix(text: string, mask?: number): boolean[][] {
  const bits = codewords(text).flatMap((byte) => Array.from({ length: 8 }, (_, i) => (byte >> (7 - i)) & 1));
  if (mask !== undefined) return draw(bits, mask);
  return MASKS.map((_, i) => draw(bits, i)).reduce((best, next) => (penalty(next) < penalty(best) ? next : best));
}
