import { useEffect, useRef, type RefObject } from 'react';

/** On a narrow screen the details come below the list: bring them into view when another item is chosen. */
export function useRevealDetail(selected: number | null): RefObject<HTMLDivElement | null> {
  const detail = useRef<HTMLDivElement>(null);
  const shown = useRef(selected);
  useEffect(() => {
    const before = shown.current;
    shown.current = selected;
    // The first selection is made by the page itself, not by the user.
    if (before === null || selected === null || before === selected || window.innerWidth >= 1024) return;
    detail.current?.scrollIntoView?.({ block: 'start' });
  }, [selected]);
  return detail;
}
