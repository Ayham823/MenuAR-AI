import { useState } from "react";
import { t } from "../i18n";

export type Check = (value: string) => string | undefined;
export const required = (field: string, max = 120): Check => (value) => (!value.trim() ? t("field.required", { field }) : value.length > max ? t("field.tooLong", { max }) : undefined);
export const atMost = (max: number): Check => (value) => (value.length > max ? t("field.tooLong", { max }) : undefined);
export const email: Check = (value) => (/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value.trim()) ? undefined : t("field.email"));

let pressed = false;
if (typeof window !== "undefined") {
  window.addEventListener("pointerdown", () => { pressed = true; }, true);
  for (const end of ["pointerup", "pointercancel"]) window.addEventListener(end, () => { pressed = false; }, true);
}
/** A message that appears while a button is being pressed would move the button and lose the click. */
function afterPress(show: () => void) {
  if (pressed) window.addEventListener("pointerup", () => setTimeout(show), { once: true });
  else setTimeout(show);
}

/** Text fields with checks. Errors appear after a field is left or the form is sent. */
export function useTextForm<K extends string>(initial: Record<K, string>, checks: Partial<Record<K, Check>>) {
  const [values, setValues] = useState(initial), [touched, setTouched] = useState<Partial<Record<K, boolean>>>({});
  const errors = {} as Partial<Record<K, string>>;
  for (const key of Object.keys(checks) as K[]) { const error = checks[key]?.(values[key]); if (error) errors[key] = error; }
  return {
    values, setValues,
    dirty: (Object.keys(initial) as K[]).some((key) => initial[key] !== values[key]),
    set: (key: K, value: string) => setValues((now) => ({ ...now, [key]: value })),
    bind: (key: K) => ({
      name: key, value: values[key], error: touched[key] ? errors[key] : undefined,
      onChange: (event: { target: { value: string } }) => setValues((now) => ({ ...now, [key]: event.target.value })),
      onBlur: () => afterPress(() => setTouched((now) => ({ ...now, [key]: true }))),
    }),
    /** True when valid. Otherwise shows every error and moves focus to the first one. */
    submit(form: HTMLFormElement): boolean {
      setTouched(Object.fromEntries(Object.keys(checks).map((key) => [key, true])) as Record<K, boolean>);
      const first = (Object.keys(checks) as K[]).find((key) => errors[key]);
      if (first) form.querySelector<HTMLElement>(`[name="${first}"]`)?.focus();
      return !first;
    },
  };
}
