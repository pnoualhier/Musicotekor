// Real figures in Chromium on a synthetic library:
//   E2E_TRACKS=50000 python scripts/e2e_server.py &   then   node e2e/measure.mjs [http://127.0.0.1:18765]
import { chromium } from '@playwright/test';

const base = process.argv[2] ?? 'http://127.0.0.1:18765';
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1360, height: 850 } });
const out = {};
const heap = async () => {
  const session = await page.context().newCDPSession(page);
  await session.send('HeapProfiler.collectGarbage');
  const { usedSize } = await session.send('Runtime.getHeapUsage');
  return Math.round(usedSize / 1e6);
};
await page.goto(base);
await page.getByRole('button', { name: 'Toute la musique' }).first().waitFor();
out.heap_home_mb = await heap();

let t = Date.now();
await page.getByRole('button', { name: 'Toute la musique' }).first().click();
await page.locator('tr[data-index="0"]:not([aria-busy])').waitFor();
out.open_list_ms = Date.now() - t;
out.rows_in_page = await page.locator('tr[data-index]').count();
out.heap_list_mb = await heap();

// One wheel-sized step per frame for 3 s, then jumps across the whole list.
out.scroll = await page.evaluate(async () => {
  const main = document.querySelector('main');
  const gaps = [];
  let last = performance.now();
  const end = last + 3000;
  while (performance.now() < end) {
    main.scrollTop += 120;
    await new Promise(requestAnimationFrame);
    const now = performance.now();
    gaps.push(now - last);
    last = now;
  }
  gaps.sort((a, b) => a - b);
  return { frames_per_s: Math.round(gaps.length / 3), p95_ms: Math.round(gaps[Math.floor(gaps.length * 0.95)]), max_ms: Math.round(gaps.at(-1)) };
});
t = Date.now();
await page.evaluate(() => { const m = document.querySelector('main'); m.scrollTop = m.scrollHeight; });
await page.waitForFunction(() => {
  const rows = [...document.querySelectorAll('tr[data-index]')];
  const count = Number(document.querySelector('[role=grid]').getAttribute('aria-rowcount')) - 1;
  return rows.some((r) => Number(r.dataset.index) === count - 1 && !r.hasAttribute('aria-busy'));
});
out.jump_to_end_ms = Date.now() - t;

const box = page.getByRole('searchbox', { name: 'Filtrer la bibliothèque' });
t = Date.now();
await box.fill('bowie soleil');
await page.waitForFunction(() => /bowie/i.test(document.querySelector('tr[data-index="0"]')?.textContent ?? ''));
out.search_shown_ms = Date.now() - t; // includes the 120 ms typing pause
await box.fill('');
await page.waitForTimeout(600);
await page.locator('tr[data-index="2"]').click();
t = Date.now();
await page.keyboard.press('Control+a');
await page.getByRole('toolbar').waitFor();
out.select_all_ms = Date.now() - t;
out.heap_end_mb = await heap();
if (process.argv[3]) await page.screenshot({ path: process.argv[3] });
console.log(JSON.stringify(out));
await browser.close();
