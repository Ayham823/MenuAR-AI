import { useSyncExternalStore } from "react";

interface Connection { saveData?: boolean; effectiveType?: string; downlink?: number }
/** Only what the browser says about itself. Safari and Firefox say nothing, and then nothing is held back. */
export function heavyIsCostly(nav: Navigator & { connection?: Connection; deviceMemory?: number } = navigator): boolean {
  const { connection: link, deviceMemory } = nav;
  return Boolean(link?.saveData) || Boolean(link?.effectiveType && link.effectiveType !== "4g") || (link?.downlink !== undefined && link.downlink > 0 && link.downlink < 2) || (deviceMemory !== undefined && deviceMemory <= 2);
}
const watch = (listener: () => void) => { window.addEventListener("online", listener); window.addEventListener("offline", listener); return () => { window.removeEventListener("online", listener); window.removeEventListener("offline", listener); }; };
export const useOnline = () => useSyncExternalStore(watch, () => navigator.onLine);
