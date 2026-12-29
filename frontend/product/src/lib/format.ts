import type { CurrencyCode } from "../contracts/types";

export const LOCALE = "en-US";

export function money(minor: number, currency: CurrencyCode): string {
  return new Intl.NumberFormat(LOCALE, { style: "currency", currency }).format(minor / 100);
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
export const count = (value: number) => new Intl.NumberFormat(LOCALE).format(value);
export const dateTime = (iso: string) => new Intl.DateTimeFormat(LOCALE, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }).format(new Date(iso));
export function initials(name: string): string {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((word) => word[0]!.toUpperCase()).join("");
}
