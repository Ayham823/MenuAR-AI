import { useState, type FormEvent } from "react";
import type { CurrencyCode, Dish, Restaurant, ThemeId } from "../../contracts/types";
import { Button, Card, Confirm, LinkButton, Loaded, Notice, PageHead, Segmented, Select, TextArea, TextField, useAction, useToast } from "../../design";
import { ThemePicker } from "../../design/brand";
import { t } from "../../i18n";
import { atMost, required, useTextForm } from "../../lib/form";
import { slugify } from "../../lib/format";
import { useRefresh, useServices } from "../../services";
import { useAccount, useDishes, useRestaurant } from "../../services/hooks";
import type { MockStore } from "../../services/mock/store";

export function RestaurantPage() {
  const restaurant = useRestaurant(), dishes = useDishes();
  return <><PageHead title={t("brand.title")} /><Loaded of={[restaurant, dishes]}>{(place, all) => <BrandForm key={JSON.stringify(place)} place={place} dishes={all} />}</Loaded></>;
}
function BrandForm({ place, dishes }: { place: Restaurant; dishes: Dish[] }) {
  const services = useServices(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction();
  const form = useTextForm({ name: place.name, cuisine: place.cuisine, description: place.description, address: place.address, phone: place.phone, hours: place.hours, slug: place.slug, monogram: place.branding.monogram, tagline: place.branding.tagline },
    { name: required(t("brand.name"), 60), slug: (value) => (value && slugify(value) === value ? undefined : t("field.slug")), description: atMost(280), tagline: atMost(60), monogram: atMost(3) });
  const [currency, setCurrency] = useState<CurrencyCode>(place.currency), [theme, setTheme] = useState<ThemeId>(place.branding.theme), [cover, setCover] = useState(place.branding.coverImageUrl);
  const covers = [...new Set([place.branding.coverImageUrl, ...dishes.map((dish) => dish.images[0]?.url)].filter((url): url is string => Boolean(url)))], dirty = form.dirty || currency !== place.currency || theme !== place.branding.theme || cover !== place.branding.coverImageUrl;
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.submit(event.currentTarget)) return;
    const { monogram, tagline, ...profile } = form.values;
    await run(() => services.restaurant.save({ ...profile, currency, branding: { theme, monogram: monogram.toUpperCase(), tagline, coverImageUrl: cover } }), async () => { await refresh(); toast(t("common.saved")); }, { conflict: "brand.slugTaken" });
  }
  return <form noValidate onSubmit={submit} className="stack" style={{ "--gap": "24px", maxWidth: 820 } as React.CSSProperties}>
    <Card className="stack"><h2>{t("brand.profile")}</h2><div className="pair"><TextField label={t("brand.name")} {...form.bind("name")} /><TextField label={t("brand.cuisine")} optional {...form.bind("cuisine")} /></div><TextArea label={t("brand.description")} optional {...form.bind("description")} /><TextField label={t("brand.address")} optional {...form.bind("address")} /><div className="pair"><TextField label={t("brand.phone")} type="tel" optional {...form.bind("phone")} /><TextField label={t("brand.hours")} optional {...form.bind("hours")} /></div><div className="pair"><Select label={t("brand.currency")} value={currency} onChange={(event) => setCurrency(event.target.value as CurrencyCode)}>{["USD", "EUR", "GBP", "ILS"].map((code) => <option key={code}>{code}</option>)}</Select><TextField label={t("brand.slug")} hint={t("brand.slugHint")} {...form.bind("slug")} /></div></Card>
    <Card className="stack"><h2>{t("brand.look")}</h2><ThemePicker value={theme} onChange={setTheme} /><div className="pair"><TextField label={t("brand.monogram")} hint={t("brand.monogramHint")} {...form.bind("monogram")} /><TextField label={t("brand.tagline")} optional {...form.bind("tagline")} /></div>{services.features.restaurantCover && <fieldset><legend className="label">{t("brand.cover")}</legend><p className="muted small" style={{ marginBottom: 10 }}>{t("brand.coverHint")}</p><div className="covers"><label className="cover"><input type="radio" name="cover" checked={!cover} onChange={() => setCover(null)} />{t("brand.noCover")}</label>{covers.map((url, index) => <label key={url} className="cover"><input type="radio" name="cover" aria-label={`${t("brand.cover")} ${index + 1}`} checked={cover === url} onChange={() => setCover(url)} /><img src={url} alt="" /></label>)}</div></fieldset>}</Card>
    {dirty && <div className="save-bar on-night"><span className="small">{t("dish.unsaved")}</span><Button look="lime" type="submit" busy={busy}>{t("common.save")}</Button></div>}
  </form>;
}

export function SettingsPage() {
  const services = useServices(), account = useAccount(), restaurant = useRestaurant(), store = "store" in services ? (services.store as MockStore) : null;
  return <><PageHead title={t("settings.title")} /><div className="stack" style={{ "--gap": "24px", maxWidth: 720 } as React.CSSProperties}><Card className="stack"><h2>{t("settings.account")}</h2><dl className="facts"><dt>{t("auth.name")}</dt><dd>{account.data?.name}</dd><dt>{t("auth.email")}</dt><dd>{account.data?.email}</dd><dt>{t("settings.connection")}</dt><dd>{t(`settings.${services.kind}`)}</dd></dl>{store && <Notice tone="warn">{t("app.demoDetail")}</Notice>}</Card><Card className="stack"><h2>{t("device.title")}</h2><p className="muted">{t("device.lead")}</p><div><LinkButton look="secondary" to={`/device-check/${restaurant.data?.slug ?? ""}`}>{t("device.open")}</LinkButton></div></Card>{store && <DemoControls store={store} />}</div></>;
}
function DemoControls({ store }: { store: MockStore }) {
  const refresh = useRefresh(), toast = useToast(), [speed, setSpeed] = useState(store.options.speed > 1 ? "fast" : "normal"), [asking, setAsking] = useState(false);
  return <Card className="stack"><h2>{t("settings.demo")}</h2><p className="muted small">{t("settings.demoDetail")}</p><div className="row between"><div><strong>{t("settings.speed")}</strong><p className="muted small">{t("settings.speedHint")}</p></div><Segmented label={t("settings.speed")} value={speed} onChange={(value) => { setSpeed(value); store.setOptions({ speed: value === "fast" ? 5 : 1 }); }} options={[{ value: "normal", label: t("settings.normal") }, { value: "fast", label: t("settings.fast") }]} /></div><div className="row"><Button look="secondary" onClick={() => { store.setOptions({ failNext: ["dishes.list"] }); toast(t("settings.failArmed")); }}>{t("settings.fail")}</Button><Button look="secondary" onClick={() => setAsking(true)}>{t("settings.reset")}</Button></div>
    <Confirm open={asking} title={t("settings.resetTitle")} detail={t("settings.resetDetail")} confirm={t("settings.reset")} onClose={() => setAsking(false)} onConfirm={() => { const account = store.data.account; store.reset(); store.change((draft) => { draft.account = account && { ...account, restaurantId: draft.restaurant.id }; }); setAsking(false); void refresh(); toast(t("settings.resetDone")); }} /></Card>;
}
