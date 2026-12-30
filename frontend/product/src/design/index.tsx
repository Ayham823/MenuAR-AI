/** The design system: every shared component, built on native elements. */
import { AlertTriangle, Check, CircleAlert, Info, LoaderCircle, SearchX, UtensilsCrossed, X, type LucideIcon } from "lucide-react";
import { createContext, use, useCallback, useEffect, useId, useRef, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from "react";
import { Link, type LinkProps } from "react-router";
import { ServiceError, type ServiceErrorCode } from "../contracts/services";
import { t, type TextKey } from "../i18n";

type Tone = "ok" | "warn" | "bad" | "info" | "plain";
type Look = "primary" | "secondary" | "quiet" | "lime" | "danger" | "night";

const btn = (look: Look, icon?: boolean, extra = "") => `btn ${look} ${icon ? "icon" : ""} ${extra}`;
export function Button({ look = "primary", busy = false, icon = false, className, children, disabled, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { look?: Look; busy?: boolean; icon?: boolean }) {
  return <button type="button" {...rest} className={btn(look, icon, className)} disabled={disabled || busy} aria-busy={busy || undefined}>{busy && <LoaderCircle className="spin" size={18} aria-hidden />}{busy && icon ? null : children}</button>;
}
export const IconButton = ({ label, icon: Icon, look = "quiet", size = 20, ...rest }: Omit<ButtonHTMLAttributes<HTMLButtonElement>, "children"> & { label: string; icon: LucideIcon; look?: Look; size?: number; busy?: boolean }) => <Button {...rest} look={look} icon aria-label={label} title={label}><Icon size={size} aria-hidden /></Button>;
export const LinkButton = ({ look = "primary", className, ...rest }: LinkProps & { look?: Look }) => <Link {...rest} className={btn(look, false, className)} />;

interface FieldShell { label: string; hint?: string | undefined; error?: string | undefined; optional?: boolean }
function useField({ hint, error }: FieldShell) {
  const id = useId();
  return { id, "aria-invalid": error ? true : undefined, "aria-describedby": [hint && `${id}-h`, error && `${id}-e`].filter(Boolean).join(" ") || undefined } as const;
}
function Shell({ id, label, hint, error, optional, children }: FieldShell & { id: string; children: ReactNode }) {
  return <div className="field"><label htmlFor={id}>{label}{optional && <span className="muted"> · {t("common.optional")}</span>}</label>{children}{hint && <span className="hint" id={`${id}-h`}>{hint}</span>}{error && <span className="err" id={`${id}-e`}><CircleAlert size={16} aria-hidden />{error}</span>}</div>;
}
export function TextField({ label, hint, error, optional, prefix, ...rest }: FieldShell & Omit<InputHTMLAttributes<HTMLInputElement>, "prefix"> & { prefix?: ReactNode }) {
  const shell = { label, hint, error, optional: optional ?? false }, field = useField(shell), input = <input className="input" {...rest} {...field} />;
  return <Shell {...shell} id={field.id}>{prefix ? <div className="affix"><span>{prefix}</span>{input}</div> : input}</Shell>;
}
export function TextArea({ label, hint, error, optional, ...rest }: FieldShell & TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const shell = { label, hint, error, optional: optional ?? false }, field = useField(shell);
  return <Shell {...shell} id={field.id}><textarea className="input" {...rest} {...field} /></Shell>;
}
export function Select({ label, hint, error, optional, children, ...rest }: FieldShell & SelectHTMLAttributes<HTMLSelectElement>) {
  const shell = { label, hint, error, optional: optional ?? false }, field = useField(shell);
  return <Shell {...shell} id={field.id}><select className="input" {...rest} {...field}>{children}</select></Shell>;
}
export function Checkbox({ label, hint, ...rest }: { label: string; hint?: string } & InputHTMLAttributes<HTMLInputElement>) {
  return <label className="check"><input type="checkbox" {...rest} /><span><strong>{label}</strong>{hint && <span className="muted small" style={{ display: "block" }}>{hint}</span>}</span></label>;
}
export const ChipToggle = ({ label, icon, ...rest }: { label: string; icon?: ReactNode } & InputHTMLAttributes<HTMLInputElement>) => <label className="chip"><input type="checkbox" {...rest} />{icon}{label}</label>;
export const Switch = ({ label, checked, onChange, showLabel = true, ...rest }: { label: string; checked: boolean; onChange(next: boolean): void; showLabel?: boolean; disabled?: boolean }) => <button type="button" role="switch" className="switch" aria-checked={checked} aria-label={label} onClick={() => onChange(!checked)} {...rest}><i />{showLabel && <span>{label}</span>}</button>;
export function Segmented<T extends string>({ label, value, options, onChange }: { label: string; value: T; options: { value: NoInfer<T>; label: string }[]; onChange(value: NoInfer<T>): void }) {
  const name = useId();
  return <fieldset className="segmented"><legend className="sr">{label}</legend>{options.map((option) => <label key={option.value}><input type="radio" name={name} checked={value === option.value} onChange={() => onChange(option.value)} />{option.label}</label>)}</fieldset>;
}

export const Card = ({ className = "", ...rest }: React.HTMLAttributes<HTMLDivElement>) => <div {...rest} className={`card ${className}`} />;
export const Badge = ({ tone = "plain", children }: { tone?: Tone; children: ReactNode }) => <span className={`badge ${tone}`}>{children}</span>;
const NOTICE = { info: Info, warn: AlertTriangle, bad: CircleAlert, ok: Check, plain: Info };
export function Notice({ tone = "info", children, role }: { tone?: Tone; children: ReactNode; role?: "alert" | "status" }) {
  const Icon = NOTICE[tone];
  return <div className={`notice ${tone}`} role={role}><Icon size={18} aria-hidden /><div>{children}</div></div>;
}
/** Without a value it only shows that work is going on. */
export const Progress = ({ value, label }: { value: number | null; label: string }) => value === null ? <div className="progress waiting" role="progressbar" aria-label={label}><i /></div> : <div className="progress" role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(value * 100)}><i style={{ width: `${Math.min(1, Math.max(0, value)) * 100}%` }} /></div>;

export function EmptyState({ title, detail, icon: Icon = UtensilsCrossed, action, tone = "plain", level: Heading = "h2" }: { title: string; detail?: string; icon?: LucideIcon; action?: ReactNode; tone?: Tone; level?: "h1" | "h2" | "h3" }) {
  return <div className={`state ${tone}`} role={tone === "bad" ? "alert" : undefined}><span className="glyph"><Icon size={26} aria-hidden /></span><Heading style={{ fontSize: "var(--t-xl)" }}>{title}</Heading>{detail && <p>{detail}</p>}{action}</div>;
}
export const NoMatch = ({ title, detail, action }: { title: string; detail: string; action: ReactNode }) => <EmptyState icon={SearchX} title={title} detail={detail} action={action} />;
export function errorText(error: unknown): string {
  const key = `error.${error instanceof ServiceError ? error.code : "unknown"}` as TextKey;
  return t(key);
}
export const ErrorState = ({ error, onRetry }: { error: unknown; onRetry?: () => void }) => <EmptyState tone="bad" icon={AlertTriangle} title={t("error.title")} detail={errorText(error)} action={onRetry && <Button onClick={onRetry}>{t("common.retry")}</Button>} />;
export function Skeletons({ count = 4, height = 88 }: { count?: number; height?: number }) {
  return <div className="stack" role="status"><span className="sr">{t("common.loading")}</span>{Array.from({ length: count }, (_, i) => <div key={i} className="skeleton" style={{ height }} />)}</div>;
}

interface Loadable<T> { data: T | undefined; error: unknown; refetch(): unknown }
/** Shows loading, error or content for one or more queries. */
export function Loaded<T extends readonly Loadable<unknown>[]>({ of, children, skeleton }: { of: readonly [...T]; skeleton?: ReactNode; children(...data: { [K in keyof T]: T[K] extends Loadable<infer D> ? D : never }): ReactNode }) {
  const failed = of.find((query) => query.error && query.data === undefined);
  if (failed) return <ErrorState error={failed.error} onRetry={() => of.forEach((query) => query.error && query.refetch())} />;
  if (of.some((query) => query.data === undefined)) return skeleton ?? <Skeletons />;
  return children(...(of.map((query) => query.data) as never));
}

export function Dialog({ open, title, onClose, children, kind = "" }: { open: boolean; title: string; onClose(): void; children: ReactNode; kind?: "" | "drawer" | "sheet" }) {
  const ref = useRef<HTMLDialogElement>(null), id = useId();
  useEffect(() => {
    const dialog = ref.current;
    if (!dialog || !open) return;
    const before = document.activeElement as HTMLElement | null;
    if (!dialog.open) dialog.showModal();
    return () => { dialog.close(); before?.focus?.(); };
  }, [open]);
  if (!open) return null;
  return <dialog ref={ref} className={`modal ${kind}`} aria-labelledby={id} onCancel={(event) => { event.preventDefault(); onClose(); }} onClick={(event) => { if (event.target === ref.current) onClose(); }}>
    <div className="modal-head"><h2 id={id}>{title}</h2><IconButton label={t("common.close")} icon={X} onClick={onClose} /></div>
    <div className="modal-body">{children}</div>
  </dialog>;
}
export function Confirm({ open, title, detail, confirm, cancel = t("common.cancel"), danger = true, busy = false, onConfirm, onClose }: { open: boolean; title: string; detail: string; confirm: string; cancel?: string; danger?: boolean; busy?: boolean; onConfirm(): void; onClose(): void }) {
  return <Dialog open={open} title={title} onClose={onClose}><p className="muted">{detail}</p><div className="modal-foot"><Button look="secondary" onClick={onClose}>{cancel}</Button><Button look={danger ? "danger" : "primary"} busy={busy} onClick={onConfirm}>{confirm}</Button></div></Dialog>;
}

type Toast = { id: number; text: string; tone: "ok" | "bad" };
const ToastContext = createContext<(text: string, tone?: "ok" | "bad") => void>(() => {});
export const useToast = () => use(ToastContext);
export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]), next = useRef(1);
  const dismiss = useCallback((id: number) => setToasts((all) => all.filter((toast) => toast.id !== id)), []);
  const show = useCallback((text: string, tone: "ok" | "bad" = "ok") => {
    const id = next.current++;
    setToasts((all) => [...all.slice(-2), { id, text, tone }]);
    setTimeout(() => dismiss(id), tone === "bad" ? 8000 : 4500);
  }, [dismiss]);
  return <ToastContext value={show}>{children}<div className="toasts on-night" role="status" aria-live="polite">{toasts.map((toast) => <div key={toast.id} className={`toast ${toast.tone}`}>{toast.tone === "ok" ? <Check size={18} aria-hidden /> : <CircleAlert size={18} aria-hidden />}<span className="grow">{toast.text}</span><IconButton look="night" label={t("common.dismiss")} icon={X} size={16} onClick={() => dismiss(toast.id)} /></div>)}</div></ToastContext>;
}

export function usePageTitle(title: string) {
  useEffect(() => { document.title = `${title} · ${t("app.name")}`; }, [title]);
}
export function PageHead({ title, detail, actions }: { title: string; detail?: ReactNode; actions?: ReactNode }) {
  usePageTitle(title);
  return <header className="row between" style={{ marginBottom: "var(--s5)" }}><div className="grow" style={{ minWidth: 220 }}><h1 tabIndex={-1}>{title}</h1>{detail && <p className="muted" style={{ marginTop: 6 }}>{detail}</p>}</div>{actions && <div className="row">{actions}</div>}</header>;
}
/** Run a service call with busy state and an error toast. */
export function useAction() {
  const [busy, setBusy] = useState(false), toast = useToast();
  /** `words` replaces the general message of an error code where the page knows better. */
  const run = useCallback(async <T,>(work: () => Promise<T>, after?: (result: T) => void, words: Partial<Record<ServiceErrorCode | "unknown", TextKey>> = {}) => {
    setBusy(true);
    try {
      const result = await work();
      after?.(result);
      return result;
    } catch (error) {
      const better = words[error instanceof ServiceError ? error.code : "unknown"];
      toast(better ? t(better) : errorText(error), "bad");
      return undefined;
    } finally {
      setBusy(false);
    }
  }, [toast]);
  return { busy, run };
}
