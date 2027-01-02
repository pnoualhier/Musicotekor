import { useCallback, useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react';

const OVERSCAN = 10;
/** Shorter lists are rendered whole: nothing to gain, and text search in the page keeps working. */
export const VIRTUAL_THRESHOLD = 150;

function scrollParent(element: HTMLElement | null): HTMLElement {
  for (let el = element; el; el = el.parentElement) {
    if (/(auto|scroll)/.test(getComputedStyle(el).overflowY)) return el;
  }
  return document.documentElement;
}

/** Window of rows to render in a <tbody> scrolled by one of its ancestors. Rows share one height. */
export function useVirtualRows(count: number, wrapper: RefObject<HTMLElement | null>, body: RefObject<HTMLElement | null>) {
  const enabled = count > VIRTUAL_THRESHOLD;
  const rowHeight = useRef(45);
  const [range, setRange] = useState({ start: 0, end: Math.min(count, 40), height: 45 });

  const measure = useCallback(() => {
    const tbody = body.current;
    if (!enabled || !tbody) return;
    const row = tbody.querySelector<HTMLElement>('tr[data-index]');
    if (row?.offsetHeight) rowHeight.current = row.offsetHeight;
    const parent = scrollParent(wrapper.current?.parentElement ?? null);
    const top = parent.getBoundingClientRect().top - tbody.getBoundingClientRect().top;
    const height = parent.clientHeight || window.innerHeight;
    const first = Math.max(0, Math.floor(top / rowHeight.current) - OVERSCAN);
    const start = Math.min(first, Math.max(0, count - 1));
    const end = Math.max(start + 1, Math.min(count, Math.ceil((top + height) / rowHeight.current) + OVERSCAN));
    const focused = document.activeElement?.closest<HTMLElement>('tr[data-index]');
    if (focused && tbody.contains(focused)) {
      const index = Number(focused.dataset.index);
      // The focused row is about to leave the document: the table keeps the focus for it.
      if (index < start || index >= end) tbody.closest('table')?.focus({ preventScroll: true });
    }
    setRange((prev) => (prev.start === start && prev.end === end && prev.height === rowHeight.current ? prev : { start, end, height: rowHeight.current }));
  }, [body, count, enabled, wrapper]);

  useLayoutEffect(measure, [measure]);

  useEffect(() => {
    if (!enabled) return;
    const parent = scrollParent(wrapper.current?.parentElement ?? null);
    let frame = 0;
    const schedule = () => {
      if (!frame) {
        frame = requestAnimationFrame(() => {
          frame = 0;
          measure();
        });
      }
    };
    parent.addEventListener('scroll', schedule, { passive: true });
    window.addEventListener('resize', schedule);
    const observer = new ResizeObserver(schedule);
    observer.observe(parent);
    return () => {
      cancelAnimationFrame(frame);
      parent.removeEventListener('scroll', schedule);
      window.removeEventListener('resize', schedule);
      observer.disconnect();
    };
  }, [enabled, measure, wrapper]);

  const scrollToRow = useCallback(
    (index: number) => {
      const tbody = body.current;
      if (!tbody) return;
      if (!enabled) {
        tbody.querySelector(`tr[data-index="${index}"]`)?.scrollIntoView({ block: 'nearest' });
        return;
      }
      const parent = scrollParent(wrapper.current?.parentElement ?? null);
      const rowTop = tbody.getBoundingClientRect().top - parent.getBoundingClientRect().top + index * rowHeight.current;
      const below = rowTop + rowHeight.current - (parent.clientHeight || window.innerHeight);
      if (rowTop < 0) parent.scrollTop += rowTop;
      else if (below > 0) parent.scrollTop += below;
      measure();
    },
    [body, enabled, measure, wrapper]
  );

  return {
    enabled,
    start: enabled ? Math.min(range.start, Math.max(0, count - 1)) : 0,
    end: enabled ? Math.min(Math.max(range.end, 1), count) : count,
    rowHeight: range.height,
    scrollToRow,
  };
}
