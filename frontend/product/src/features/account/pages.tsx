import { ArrowRight, Camera, QrCode, Rotate3d } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { ServiceError } from "../../contracts/services";
import type { CurrencyCode, ThemeId } from "../../contracts/types";
import { Button, ChipToggle, LinkButton, Loaded, Notice, Progress, Select, TextArea, TextField, useAction, usePageTitle, useToast } from "../../design";
import { t, type TextKey } from "../../i18n";
import { email, required, atMost, useTextForm } from "../../lib/form";
import { initials, slugify } from "../../lib/format";
import { keys, useAccountChange, useServices } from "../../services";
import { useAccount, useRestaurant } from "../../services/hooks";
import { useQueryClient } from "@tanstack/react-query";
import { ThemePicker } from "../../design/brand";
import "./account.css";

export const Wordmark = () => <span className="wordmark"><img src={`${import.meta.env.BASE_URL}icon.svg`} alt="" width={34} height={34} />{t("app.name")}</span>;

export function Landing() {
  const demo = useServices().kind === "mock";
  usePageTitle(t("landing.title"));
  const steps: [typeof Camera, TextKey, TextKey][] = [[Camera, "landing.step1", "landing.step1Detail"], [Rotate3d, "landing.step2", "landing.step2Detail"], [QrCode, "landing.step3", "landing.step3Detail"]];
  return <div className="landing on-night">
    <header className="landing-top"><Wordmark /><Link className="btn night" to="/sign-in">{t("auth.signIn")}</Link></header>
    <main id="main">
      <section className="landing-hero">
        <div className="landing-copy"><h1>{t("landing.title")}</h1><p>{t("landing.lead")}</p><div className="row"><LinkButton look="lime" to="/studio">{t("landing.start")}<ArrowRight size={18} aria-hidden /></LinkButton>{demo && <LinkButton look="night" to="/m/copper-fig">{t("landing.sample")}</LinkButton>}</div></div>
        <div className="landing-dish"><img src={`${import.meta.env.BASE_URL}demo/images/pancakes-poster.webp`} width={800} height={800} alt="" /><i className="corner a" /><i className="corner b" /><i className="corner c" /><i className="corner d" /></div>
      </section>
      <ol className="landing-steps">{steps.map(([Icon, title, detail]) => <li key={title}><Icon size={26} aria-hidden /><h2>{t(title)}</h2><p>{t(detail)}</p></li>)}</ol>
      <p className="landing-note">{t(demo ? "landing.note" : "landing.noteReal")}</p>
    </main>
  </div>;
}

function Entry({ title, picture, children }: { title: string; picture: string; children: ReactNode }) {
  usePageTitle(title);
  return <div className="entry"><main id="main"><Link to="/" className="entry-home"><Wordmark /></Link><h1>{title}</h1>{children}</main><img src={`${import.meta.env.BASE_URL}demo/images/${picture}.webp`} alt="" /></div>;
}

function AccountForm({ mode }: { mode: "signIn" | "signUp" }) {
  const services = useServices(), refresh = useAccountChange(), go = useNavigate(), [params] = useSearchParams(), { busy, run } = useAction(), up = mode === "signUp";
  const form = useTextForm({ name: "", email: "", password: "" }, { ...(up ? { name: required(t("auth.name")) } : {}), email, password: (value) => (value.length >= 8 ? undefined : t("field.password")) });
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.submit(event.currentTarget)) return;
    const input = { ...form.values, email: form.values.email.trim() };
    await run(() => (up ? services.account.signUp(input) : services.account.signIn(input)), async () => {
      await refresh();
      const next = params.get("next");
      go(up ? "/onboarding" : next?.startsWith("/studio") || next?.startsWith("/capture/") ? next : "/studio", { replace: true });
    }, up ? { conflict: "auth.taken" } : { unauthorized: "auth.wrong" });
  }
  return <form className="stack" noValidate onSubmit={submit}>
    {services.kind === "mock" && <Notice tone="warn">{t("auth.demo")}</Notice>}
    {up && <TextField label={t("auth.name")} autoComplete="name" {...form.bind("name")} />}
    <TextField label={t("auth.email")} type="email" autoComplete="email" inputMode="email" {...form.bind("email")} />
    <TextField label={t("auth.password")} type="password" autoComplete={services.kind === "mock" ? "off" : up ? "new-password" : "current-password"} {...form.bind("password")} />
    <Button type="submit" busy={busy}>{t(up ? "auth.signUp" : "auth.signIn")}</Button>
    {services.kind === "mock" && <Button look="secondary" onClick={() => form.setValues({ name: "Demo owner", email: "owner@example.com", password: "demo-only" })}>{t("auth.useDemo")}</Button>}
    <Link to={up ? "/sign-in" : "/sign-up"}>{t(up ? "auth.toSignIn" : "auth.toSignUp")}</Link>
  </form>;
}
export const SignIn = () => <Entry title={t("auth.signInTitle")} picture="burger"><AccountForm mode="signIn" /></Entry>;
export const SignUp = () => <Entry title={t("auth.signUpTitle")} picture="bowl"><AccountForm mode="signUp" /></Entry>;

const tail = () => crypto.getRandomValues(new Uint32Array(1))[0]!.toString(36).slice(0, 5);
const STARTERS = ["Starters", "Mains", "Burgers", "Pizza", "Salads", "Desserts", "Drinks"];

export function Onboarding() {
  const account = useAccount(), restaurant = useRestaurant();
  return <Entry title={t("onboarding.title")} picture="pizza"><Loaded of={[account, restaurant]}>{(who, place) => (!who ? <Navigate to="/sign-in" replace /> : place.onboarded ? <Navigate to="/studio" replace /> : <Steps />)}</Loaded></Entry>;
}
function Steps() {
  const services = useServices(), client = useQueryClient(), go = useNavigate(), toast = useToast(), { busy, run } = useAction(), [step, setStep] = useState(1), head = useRef<HTMLHeadingElement>(null);
  const form = useTextForm({ name: "", cuisine: "", address: "", description: "", tagline: "" }, { name: required(t("brand.name"), 60), description: atMost(280), tagline: atMost(60) });
  const [currency, setCurrency] = useState<CurrencyCode>("USD"), [theme, setTheme] = useState<ThemeId>("aubergine"), [picked, setPicked] = useState<string[]>(["Starters", "Mains", "Drinks"]);
  useEffect(() => { if (step > 1) head.current?.focus(); }, [step]);
  async function next(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.submit(event.currentTarget)) return;
    if (step < 3) return setStep(step + 1);
    const { tagline, ...basics } = form.values;
    await run(async () => {
      const existing = new Set((await services.menu.categories()).map((c) => c.name));
      for (const name of STARTERS) if (picked.includes(name) && !existing.has(name)) await services.menu.createCategory(name);
      // Another restaurant may use the address, and a name without Latin letters gives none.
      const base = slugify(basics.name) || "menu", save = (slug: string) => services.restaurant.save({ ...basics, name: basics.name.trim(), slug, phone: "", hours: "", currency, branding: { theme, monogram: initials(basics.name), tagline, coverImageUrl: null } });
      return save(base === "menu" ? `menu-${tail()}` : base).catch((error: unknown) => { if (error instanceof ServiceError && error.code === "conflict") return save(`${base.slice(0, 40)}-${tail()}`); throw error; });
    }, async (saved) => {
      client.setQueryData(keys.restaurant, saved);
      await client.invalidateQueries();
      toast(t("onboarding.done"));
      go("/studio", { replace: true });
    });
  }
  return <form className="stack" noValidate onSubmit={next}>
    <div className="stack" style={{ "--gap": "8px" } as React.CSSProperties}><span className="small muted">{t("onboarding.step", { current: step, total: 3 })}</span><Progress value={step / 3} label={t("onboarding.step", { current: step, total: 3 })} /></div>
    <h2 ref={head} tabIndex={-1}>{t(step === 1 ? "onboarding.basics" : step === 2 ? "onboarding.look" : "onboarding.menu")}</h2>
    {step === 1 && <><TextField label={t("brand.name")} {...form.bind("name")} /><TextField label={t("brand.cuisine")} optional {...form.bind("cuisine")} /><TextField label={t("brand.address")} optional {...form.bind("address")} /><Select label={t("brand.currency")} value={currency} onChange={(event) => setCurrency(event.target.value as CurrencyCode)}>{["USD", "EUR", "GBP", "ILS"].map((code) => <option key={code}>{code}</option>)}</Select></>}
    {step === 2 && <><ThemePicker value={theme} onChange={setTheme} /><TextField label={t("brand.tagline")} optional {...form.bind("tagline")} /><TextArea label={t("brand.description")} optional {...form.bind("description")} /></>}
    {step === 3 && <fieldset className="stack"><legend className="muted" style={{ marginBottom: 12 }}>{t("onboarding.menuHint")}</legend><div className="chips">{STARTERS.map((name) => <ChipToggle key={name} label={name} checked={picked.includes(name)} onChange={(event) => setPicked((now) => (event.target.checked ? [...now, name] : now.filter((item) => item !== name)))} />)}</div></fieldset>}
    <div className="row between">{step > 1 ? <Button look="secondary" onClick={() => setStep(step - 1)}>{t("common.back")}</Button> : <span />}<Button type="submit" busy={busy}>{t(step === 3 ? "onboarding.finish" : "common.continue")}</Button></div>
  </form>;
}
