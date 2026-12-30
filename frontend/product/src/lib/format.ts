import type { CurrencyCode } from "../contracts/types";

export const LOCALE = "en-US";

export function money(minor: number, currency: CurrencyCode): string {
  return new Intl.NumberFormat(LOCALE, { style: "currency", currency }).format(minor / 100);
}
/** A plain amount such as "12.5" or "12,5". Undefined when it is not one, null when it is empty. */
export function parseAmount(text: string): number | null | undefined {
  const value = text.trim().replace(",", ".");
  return !value ? null : /^\d{1,5}(\.\d)?$/.test(value) ? Number(value) : undefined;
}
/** "12.5" -> 1250. Null when the text is not a valid price. */
export function parsePrice(text: string): number | null {
  const match = /^(\d{1,6})(?:[.,](\d{1,2}))?$/.exec(text.trim());
  return match ? Number(match[1]) * 100 + Number((match[2] ?? "").padEnd(2, "0")) : null;
}
export function slugify(text: string): string {
  return text.normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 48);
}
export const megabytes = (bytes: number) => `${(bytes / 1e6).toFixed(1)} MB`;
/** "3.3 s". For arithmetic such as size over speed, never for something that was timed. */
export const seconds = (value: number) => `${value.toFixed(1)} s`;
/** Metres to "24.1 × 22.0 × 6.4 cm": length, width, height. */
export const centimetres = (metres: readonly number[]) => `${metres.map((side) => (side * 100).toFixed(1)).join(" × ")} cm`;
export const count = (value: number) => new Intl.NumberFormat(LOCALE).format(value);
export const dateTime = (iso: string) => new Intl.DateTimeFormat(LOCALE, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(iso));
export function initials(name: string): string {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0]!.toUpperCase()).join("");
}
/** "45 s", "3 min 20 s" or "1 h 5 min". */
export function duration(ms: number): string {
  const seconds = Math.round(ms / 1000), minutes = Math.floor(seconds / 60);
  return minutes < 1 ? `${seconds} s` : minutes < 60 ? `${minutes} min ${seconds % 60} s` : `${Math.floor(minutes / 60)} h ${minutes % 60} min`;
}
