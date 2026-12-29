import { en } from "./en";
import { LOCALE } from "../lib/format";

type Entry = string | { one: string; other: string };
export type TextKey = keyof typeof en;
/** Swap this for a chosen dictionary to localize. Direction-aware CSS is already in place. */
const dictionary: Record<TextKey, Entry> = en;
const plural = new Intl.PluralRules(LOCALE);

export function t(key: TextKey, values: Record<string, string | number> = {}): string {
  const entry = dictionary[key];
  const text = typeof entry === "string" ? entry : plural.select(Number(values.count)) === "one" ? entry.one : entry.other;
  return text.replace(/\{(\w+)\}/g, (whole, name: string) => (name in values ? String(values[name]) : whole));
}
