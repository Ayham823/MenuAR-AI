import { AlertCircle, Camera, CheckCircle2, ImagePlus, Trash2 } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useBlocker, useNavigate, useParams, useSearchParams, Link } from "react-router";
import { ServiceError } from "../../contracts/services";
import { ALLERGENS, DIETS, NUTRIENTS, type Allergen, type Category, type Diet, type Dish, type DishInput, type Nutrition, type Restaurant } from "../../contracts/types";
import { Badge, Button, Card, Checkbox, ChipToggle, Confirm, EmptyState, IconButton, Loaded, Notice, PageHead, Select, Switch, TextArea, TextField, errorText, useAction, useToast } from "../../design";
import { t } from "../../i18n";
import { atMost, required, useTextForm } from "../../lib/form";
import { parseAmount, parsePrice } from "../../lib/format";
import { IMAGE_TYPES, prepareImage } from "../../lib/image";
import { publishIssues } from "../../lib/rules";
import { useRefresh, useServices } from "../../services";
import { useCategories, useDish, useModels, useRestaurant } from "../../services/hooks";
import { sized } from "../../lib/picture";
import { ModelCard } from "./models";
import { StartCapture } from "./work";

export function NewDish() {
  const categories = useCategories(), restaurant = useRestaurant(), services = useServices(), refresh = useRefresh(), go = useNavigate(), toast = useToast();
  return <><PageHead title={t("dish.new")} /><Loaded of={[categories, restaurant]}>{(groups, place) => groups.length ? <DishForm categories={groups} restaurant={place} submitLabel={t("dish.create")} save={async (input) => { const dish = await services.dishes.create(input); await refresh(); toast(t("dish.created")); return () => go(`/studio/dishes/${dish.id}?tab=photos`, { replace: true }); }} /> : <Notice tone="warn">{t("menu.noCategory")} <Link to="/studio/menu">{t("nav.menu")}</Link></Notice>}</Loaded></>;
}

const TABS = ["details", "photos", "model"] as const;
export function DishPage() {
  const { dishId = "" } = useParams(), dish = useDish(dishId), categories = useCategories(), restaurant = useRestaurant(), [params] = useSearchParams(), tab = TABS.find((name) => name === params.get("tab")) ?? "details";
  return <Loaded of={[dish, categories, restaurant]}>{(item, groups, place) => <>
    <PageHead title={item.name} detail={<span className="row"><Badge tone={item.published ? "ok" : "plain"}>{t(item.published ? "menu.live" : "menu.hidden")}</Badge>{!item.available && <Badge tone="warn">{t("menu.soldOut")}</Badge>}</span>} actions={<PublishDish dish={item} />} />
    <nav className="tabs" aria-label={t("dish.edit")} style={{ marginBottom: 24 }}>{TABS.map((name) => <Link key={name} to={`?tab=${name}`} replace aria-current={tab === name ? "page" : undefined}>{t(`dish.${name}`)}</Link>)}</nav>
    {tab === "details" && <Details key={item.id} dish={item} categories={groups} restaurant={place} />}{tab === "photos" && <Photos dish={item} />}{tab === "model" && <DishModels dish={item} />}
  </>}</Loaded>;
}

function PublishDish({ dish }: { dish: Dish }) {
  const services = useServices(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction(), blocked = publishIssues(dish).some((issue) => issue.blocking);
  return <Button look={dish.published ? "secondary" : "primary"} busy={busy} disabled={!dish.published && blocked} onClick={() => run(() => services.publishing.setDishPublished(dish.id, !dish.published), async () => { await refresh(); toast(t(dish.published ? "dish.unpublished" : "dish.published", { name: dish.name })); })}>{t(dish.published ? "dish.unpublish" : "dish.publish")}</Button>;
}

function Details({ dish, categories, restaurant }: { dish: Dish; categories: Category[]; restaurant: Restaurant }) {
  const services = useServices(), refresh = useRefresh(), toast = useToast(), go = useNavigate(), { busy, run } = useAction(), [asking, setAsking] = useState(false), issues = publishIssues(dish);
  return <DishForm dish={dish} categories={categories} restaurant={restaurant} submitLabel={t("common.save")} save={async (input) => { await services.dishes.update(dish.id, input); await refresh(); toast(t("common.saved")); return () => {}; }} aside={<>
    <Card><h2 style={{ fontSize: "var(--t-lg)" }}>{t(issues.some((issue) => issue.blocking) ? "dish.needs" : "dish.ready")}</h2><ul className="issues small" style={{ marginTop: 10 }}>{(["no_price", "allergens_unconfirmed", "no_image", "no_model"] as const).map((name) => { const found = issues.find((issue) => issue.issue === name); return <li key={name}>{found ? <AlertCircle size={18} color={found.blocking ? "var(--bad)" : "var(--ink-3)"} aria-label={t("common.no")} /> : <CheckCircle2 size={18} color="var(--ok)" aria-label={t("common.yes")} />}{t(`issue.${name}`)}</li>; })}</ul></Card>
    <Button look="quiet" onClick={() => setAsking(true)} style={{ color: "var(--bad)" }}><Trash2 size={18} aria-hidden />{t("common.delete")}</Button>
    <Confirm open={asking} busy={busy} title={t("dish.deleteTitle", { name: dish.name })} detail={t("dish.deleteDetail")} confirm={t("common.delete")} onClose={() => setAsking(false)} onConfirm={() => run(() => services.dishes.remove(dish.id), async () => { go("/studio/menu", { replace: true }); toast(t("dish.deleted")); await refresh(); }, { conflict: "sessions.busy" })} /></>} />;
}

const list = (text: string) => [...new Set(text.split(",").map((item) => item.trim()).filter(Boolean))];
function DishForm({ dish, categories, restaurant, submitLabel, save, aside }: { dish?: Dish; categories: Category[]; restaurant: Restaurant; submitLabel: string; save(input: DishInput): Promise<() => void>; aside?: React.ReactNode }) {
  const price = (value: string) => { const minor = parsePrice(value); return minor === null || minor <= 0 ? t("field.price") : undefined; };
  const amount = (value: string) => (parseAmount(value) === undefined ? t("field.amount") : undefined), stated = (key: (typeof NUTRIENTS)[number]) => String(dish?.nutrition?.[key] ?? "");
  const form = useTextForm({ energyKcal: stated("energyKcal"), proteinG: stated("proteinG"), carbohydrateG: stated("carbohydrateG"), fatG: stated("fatG"), name: dish?.name ?? "", description: dish?.description ?? "", price: dish ? (dish.priceMinor / 100).toFixed(2) : "", ingredients: dish?.ingredients.join(", ") ?? "", categoryId: dish?.categoryId ?? categories[0]!.id }, { name: required(t("dish.name"), 80), price, description: atMost(400), ingredients: atMost(600), energyKcal: amount, proteinG: amount, carbohydrateG: amount, fatG: amount });
  const first = { allergens: dish?.allergens ?? [], confirmed: dish?.allergensConfirmed ?? false, diets: dish?.diets ?? [], available: dish?.available ?? true };
  const [extra, setExtra] = useState(first), { busy, run } = useAction(), saved = useRef(false);
  const dirty = form.dirty || JSON.stringify(extra) !== JSON.stringify(first), blocker = useBlocker(({ currentLocation, nextLocation }) => dirty && !saved.current && currentLocation.pathname + currentLocation.search !== nextLocation.pathname + nextLocation.search);
  useEffect(() => { if (!dirty) return; const warn = (event: BeforeUnloadEvent) => event.preventDefault(); window.addEventListener("beforeunload", warn); return () => window.removeEventListener("beforeunload", warn); }, [dirty]);
  const flip = <T,>(items: T[], item: T, on: boolean) => (on ? [...items, item] : items.filter((other) => other !== item));
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!form.submit(event.currentTarget)) return;
    const { name, description, ingredients, categoryId } = form.values;
    const facts = Object.fromEntries(NUTRIENTS.map((key) => [key, parseAmount(form.values[key]) ?? null])) as Nutrition;
    await run(() => save({ nutrition: NUTRIENTS.some((key) => facts[key] !== null) ? facts : null, name: name.trim(), description: description.trim(), categoryId, priceMinor: parsePrice(form.values.price)!, ingredients: list(ingredients), allergens: extra.allergens, allergensConfirmed: extra.confirmed, diets: extra.diets, available: extra.available }), (done) => { saved.current = true; done(); setTimeout(() => { saved.current = false; }); });
  }
  const symbol = new Intl.NumberFormat("en-US", { style: "currency", currency: restaurant.currency }).formatToParts(0).find((part) => part.type === "currency")!.value;
  return <form className="dish-form" noValidate onSubmit={submit}><div className="stack" style={{ "--gap": "24px" } as React.CSSProperties}>
    <Card className="stack"><TextField label={t("dish.name")} {...form.bind("name")} /><div className="pair"><TextField label={t("dish.price")} inputMode="decimal" prefix={symbol} {...form.bind("price")} /><Select label={t("dish.category")} {...form.bind("categoryId")}>{categories.map((category) => <option key={category.id} value={category.id}>{category.name}</option>)}</Select></div><TextArea label={t("dish.description")} optional {...form.bind("description")} /><TextField label={t("dish.ingredients")} optional hint={t("dish.ingredientsHint")} {...form.bind("ingredients")} /></Card>
    <Card><fieldset className="stack"><legend><h2 style={{ fontSize: "var(--t-lg)" }}>{t("dish.allergens")}</h2><span className="muted small">{t("dish.allergensHint")}</span></legend><div className="chips" style={{ marginTop: 14 }}>{ALLERGENS.map((item: Allergen) => <ChipToggle key={item} label={t(`allergen.${item}`)} checked={extra.allergens.includes(item)} onChange={(event) => setExtra({ ...extra, confirmed: false, allergens: flip(extra.allergens, item, event.target.checked) })} />)}</div><Checkbox label={t("dish.allergensConfirm")} hint={t("dish.allergensConfirmHint")} checked={extra.confirmed} onChange={(event) => setExtra({ ...extra, confirmed: event.target.checked })} /></fieldset></Card>
    <Card className="stack"><div><h2 style={{ fontSize: "var(--t-lg)" }}>{t("guest.nutrition")}</h2><p className="muted small">{t("dish.nutritionHint")}</p></div><div className="nutrients">{NUTRIENTS.map((key) => <TextField key={key} label={`${t(`nutrition.${key}`)} (${key === "energyKcal" ? "kcal" : "g"})`} inputMode="decimal" {...form.bind(key)} />)}</div></Card>
    <Card className="stack"><fieldset><legend className="label" style={{ marginBottom: 10 }}>{t("dish.diets")}</legend><div className="chips">{DIETS.map((item: Diet) => <ChipToggle key={item} label={t(`diet.${item}`)} checked={extra.diets.includes(item)} onChange={(event) => setExtra({ ...extra, diets: flip(extra.diets, item, event.target.checked) })} />)}</div></fieldset><div><Switch label={t("dish.available")} checked={extra.available} onChange={(available) => setExtra({ ...extra, available })} /><p className="muted small">{t("dish.availableHint")}</p></div></Card>
    {(dirty || !dish) && <div className="save-bar on-night"><span className="small">{dirty ? t("dish.unsaved") : ""}</span><Button look="lime" type="submit" busy={busy}>{submitLabel}</Button></div>}
  </div>{aside && <aside className="stack">{aside}</aside>}
    <Confirm open={blocker.state === "blocked"} title={t("dish.leave")} detail={t("dish.leaveDetail")} confirm={t("dish.leaveConfirm")} cancel={t("dish.stay")} onClose={() => blocker.reset?.()} onConfirm={() => blocker.proceed?.()} />
  </form>;
}

function Photos({ dish }: { dish: Dish }) {
  const services = useServices(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction(), input = useRef<HTMLInputElement>(null), [error, setError] = useState<string>();
  async function add(files: FileList | null) {
    const file = files?.[0];
    if (!file) return;
    setError(undefined);
    try {
      const blob = await prepareImage(file);
      await run(() => services.dishes.addImage(dish.id, { blob, alt: dish.name }), async () => { await refresh(); toast(t("photo.added")); });
    } catch (problem) { setError(problem instanceof ServiceError && problem.code === "invalid" ? t("photo.badType") : errorText(problem)); }
    if (input.current) input.current.value = "";
  }
  const picker = <><input ref={input} type="file" hidden data-testid="photo-input" accept={IMAGE_TYPES.join(",")} onChange={(event) => add(event.target.files)} /><Button busy={busy} onClick={() => input.current?.click()}><ImagePlus size={18} aria-hidden />{t("photo.add")}</Button></>;
  return <div className="stack">{error && <Notice tone="bad" role="alert">{error}</Notice>}
    {!dish.images.length ? <EmptyState icon={ImagePlus} title={t("photo.empty")} detail={t("photo.emptyDetail")} action={picker} /> : <><div className="row between"><p className="muted small">{t("photo.hint")}</p>{picker}</div><ul className="photo-grid">{dish.images.map((image, index) => <li key={image.id} className="photo"><img {...sized(image.url, "(max-width: 700px) 90vw, 320px")} alt={image.alt} />{index === 0 && <Badge tone="ok">{t("photo.cover")}</Badge>}<div className="row between"><span className="small muted">{image.source === "synthetic_demo" && t("photo.synthetic")}</span><span className="row" style={{ gap: 0 }}>{index > 0 && <Button look="quiet" disabled={busy} onClick={() => run(() => services.dishes.setCover(dish.id, image.id), refresh)}>{t("photo.makeCover")}</Button>}<IconButton label={t("photo.remove")} icon={Trash2} disabled={busy} onClick={() => run(() => services.dishes.removeImage(dish.id, image.id), async () => { await refresh(); toast(t("photo.removed")); })} /></span></div></li>)}</ul></>}
  </div>;
}

function DishModels({ dish }: { dish: Dish }) {
  const models = useModels(), [starting, setStarting] = useState(false);
  return <Loaded of={[models]}>{(all) => { const own = all.filter((model) => model.dishId === dish.id); return <div className="stack">
    {!own.length ? <EmptyState icon={Camera} title={t("dishModel.none")} detail={t("dishModel.noneDetail")} action={<Button onClick={() => setStarting(true)}>{t("dishModel.start")}</Button>} /> : <><div className="row between"><h2>{t("dishModel.history")}</h2><div className="row">{own.length > 1 && <Link className="btn secondary" to={`/studio/models/compare/${dish.id}`}>{t("models.compare")}</Link>}<Button onClick={() => setStarting(true)}><Camera size={18} aria-hidden />{t("models.recapture")}</Button></div></div><div className="model-grid">{own.map((model) => <ModelCard key={model.id} model={model} dish={dish} />)}</div></>}
    {starting && <StartCapture open dishId={dish.id} onClose={() => setStarting(false)} />}</div>; }}</Loaded>;
}
