import { useCallback, useLayoutEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router";

/**
 * Filters kept in the page's address. The router reports a change only after it has drawn the page again. Until then this
 * hook holds the newest state itself: otherwise the second of two quick changes would undo the first, and a search box
 * would lose letters.
 */
export function useAddress() {
  const [drawn, setParams] = useSearchParams(), [own, setOwn] = useState<URLSearchParams | null>(null), params = own ?? drawn, latest = useRef(params);
  useLayoutEffect(() => { // Not later: a letter typed in between would be undone.
    if (!own) { latest.current = drawn; return; }
    if (own.toString() === drawn.toString()) { setOwn((now) => (now === own ? null : now)); return; }
    const timer = setTimeout(() => setOwn(null), 2000); // Another page change, such as the back button, came in between.
    return () => clearTimeout(timer);
  }, [own, drawn]);
  const replace = useCallback((next: URLSearchParams) => { latest.current = next; setOwn(next); setParams(next, { replace: true, preventScrollReset: true }); }, [setParams]);
  const edit = useCallback((change: (next: URLSearchParams) => void) => { const next = new URLSearchParams(latest.current); change(next); replace(next); }, [replace]);
  return { params, edit, clear: useCallback(() => replace(new URLSearchParams()), [replace]) };
}
