import { ArrowDown, ArrowUp, Check, CircleAlert, Copy, Pencil, Plus, Search, Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import { ServiceError } from "../../contracts/services";
import type { Category, Dish, Id, ModelVersion } from "../../contracts/types";
import { Badge, Button, Checkbox, Dialog, EmptyState, IconButton, LinkButton, Loaded, NoMatch, Notice, PageHead, Switch, TextField, useAction, useToast } from "../../design";
import { t } from "../../i18n";
import { money } from "../../lib/format";
import { copyOf, gaps, publishIssues } from "../../lib/rules";
import { useRefresh, useServices } from "../../services";
import { useCategories, useDishes, useModels, useRestaurant } from "../../services/hooks";
import { Thumb } from "./shared";

export function MenuPage() {
  const categories = useCategories(), dishes = useDishes(), models = useModels(), restaurant = useRestaurant(), services = useServices(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction();
  const [params, setParams] = useSearchParams(), [manage, setManage] = useState(false), query = params.get("q") ?? "", status = params.get("status") ?? "", section = params.get("category") ?? "", go = useNavigate(), [chosen, setChosen] = useState<ReadonlySet<Id>>(new Set());
  const filter = (key: string, value: string) => setParams((now) => { if (value) now.set(key, value); else now.delete(key); return now; }, { replace: true });
  const badge = (dish: Dish, versions: ModelVersion[]) => dish.approvedModelId ? <Badge tone="ok">{t("menu.has3d")}</Badge> : versions.some((m) => m.dishId === dish.id && m.review === "in_review") ? <Badge tone="warn">{t("menu.review3d")}</Badge> : <Badge>{t("menu.no3d")}</Badge>;
  /** One request for each dish. What worked stays, and the list shows it even when a later one fails. */
  const each = (list: Dish[], work: (dish: Dish) => Promise<unknown>, done: string) => run(async () => { try { for (const dish of list) await work(dish); } finally { await refresh(); } }, () => { setChosen(new Set()); toast(done); });
  const duplicate = (dish: Dish) => run(() => services.dishes.create(copyOf(dish, t("menu.copyName", { name: dish.name }))), async (copy) => { await refresh(); toast(t("menu.copied")); go(`/studio/dishes/${copy.id}`); });
  return <>
    <PageHead title={t("menu.title")} detail={dishes.data && t("menu.dishCount", { count: dishes.data.length })} actions={<><Button look="secondary" onClick={() => setManage(true)}>{t("menu.manageCategories")}</Button>{categories.data?.length ? <LinkButton to="/studio/dishes/new"><Plus size={18} aria-hidden />{t("menu.addDish")}</LinkButton> : null}</>} />
    <Loaded of={[categories, dishes, models, restaurant]}>{(groups, all, versions, place) => {
      if (!groups.length) return <EmptyState title={t("menu.empty")} detail={t("menu.noCategory")} action={<Button onClick={() => setManage(true)}>{t("category.add")}</Button>} />;
      if (!all.length) return <EmptyState title={t("menu.empty")} detail={t("menu.emptyDetail")} action={<LinkButton to="/studio/dishes/new">{t("menu.addDish")}</LinkButton>} />;
      const out = all.filter((dish) => !dish.available), word = query.trim().toLowerCase(), shown = all.filter((dish) => (!word || `${dish.name} ${dish.ingredients.join(" ")}`.toLowerCase().includes(word)) && (!status || (status === "live" ? dish.published : status === "hidden" ? !dish.published : status === "no3d" ? !dish.approvedModelId : status === "gaps" ? gaps(dish).length > 0 : !dish.available)) && (!section || dish.categoryId === section)), marked = shown.filter((dish) => chosen.has(dish.id)), ready = marked.filter((dish) => !publishIssues(dish).some((issue) => issue.blocking)), mark = (ids: Id[], on: boolean) => setChosen((now) => { const next = new Set(now); for (const id of ids) if (on) next.add(id); else next.delete(id); return next; });
      return <>
        <div className="toolbar"><div className="affix"><span><Search size={18} aria-hidden /></span><input className="input" type="search" aria-label={t("menu.search")} placeholder={t("menu.search")} value={query} onChange={(event) => filter("q", event.target.value)} /></div><select className="input" aria-label={t("dish.category")} value={section} onChange={(event) => filter("category", event.target.value)}><option value="">{t("menu.allCategories")}</option>{groups.map((group) => <option key={group.id} value={group.id}>{group.name}</option>)}</select><select className="input" aria-label={t("menu.filterStatus")} value={status} onChange={(event) => filter("status", event.target.value)}><option value="">{t("common.all")}</option><option value="live">{t("menu.live")}</option><option value="hidden">{t("menu.hidden")}</option><option value="soldout">{t("menu.soldOut")}</option><option value="no3d">{t("menu.no3d")}</option><option value="gaps">{t("menu.gaps")}</option></select>{out.length > 0 && <Button look="secondary" busy={busy} onClick={() => run(async () => { for (const dish of out) await services.dishes.update(dish.id, { available: true }); }, async () => { await refresh(); toast(t("menu.allBack")); })}>{t("menu.bringBack", { count: out.length })}</Button>}</div>
        {shown.length > 0 && <div className={`bulk ${marked.length ? "on" : ""}`} role="group" aria-label={t("bulk.title")}><Checkbox label={marked.length ? t("bulk.count", { count: marked.length }) : t("bulk.all")} checked={marked.length === shown.length} onChange={(event) => mark(shown.map((dish) => dish.id), event.target.checked)} />{marked.length > 0 && <div className="row">
          <Button look="secondary" disabled={busy || !ready.length} onClick={() => each(ready, (dish) => services.publishing.setDishPublished(dish.id, true), ready.length < marked.length ? t("bulk.shownSome", { count: ready.length, skipped: marked.length - ready.length }) : t("bulk.shown", { count: ready.length }))}>{t("bulk.show")}</Button>
          <Button look="secondary" disabled={busy} onClick={() => each(marked, (dish) => services.publishing.setDishPublished(dish.id, false), t("bulk.hidden", { count: marked.length }))}>{t("bulk.hide")}</Button>
          <Button look="secondary" disabled={busy} onClick={() => each(marked, (dish) => services.dishes.update(dish.id, { available: false }), t("bulk.changed", { count: marked.length }))}>{t("menu.soldOut")}</Button>
          <Button look="secondary" disabled={busy} onClick={() => each(marked, (dish) => services.dishes.update(dish.id, { available: true }), t("bulk.changed", { count: marked.length }))}>{t("menu.available")}</Button>
          <select className="input" aria-label={t("bulk.move")} disabled={busy} value="" onChange={(event) => { const to = event.target.value; void each(marked, (dish) => services.dishes.update(dish.id, { categoryId: to }), t("bulk.changed", { count: marked.length })); }}><option value="" disabled>{t("bulk.move")}</option>{groups.map((group) => <option key={group.id} value={group.id}>{group.name}</option>)}</select></div>}</div>}
        {!shown.length ? <NoMatch title={t("menu.noMatch")} detail={t("menu.noMatchDetail")} action={<Button look="secondary" onClick={() => setParams({}, { replace: true })}>{t("menu.clear")}</Button>} /> : <div className="stack">{groups.map((group) => {
          const rows = shown.filter((dish) => dish.categoryId === group.id);
          return rows.length ? <section key={group.id} className="card no-pad" aria-labelledby={`c-${group.id}`}><div className="cat-title"><h2 id={`c-${group.id}`}>{group.name}</h2><span className="muted small">{t("menu.dishCount", { count: rows.length })}</span></div>
            <table className="table"><thead><tr><th>{t("dish.name")}</th><th>{t("dish.price")}</th><th>{t("dish.model")}</th><th>{t("menu.filterStatus")}</th><th>{t("menu.available")}</th></tr></thead><tbody>{rows.map((dish) => <tr key={dish.id}>
              <td><div className="dish-cell"><input type="checkbox" className="tick" aria-label={t("bulk.pick", { name: dish.name })} checked={chosen.has(dish.id)} onChange={(event) => mark([dish.id], event.target.checked)} /><Thumb dish={dish} /><span><Link to={`/studio/dishes/${dish.id}`}>{dish.name}</Link>{gaps(dish).length > 0 && <span className="gap small"><CircleAlert size={14} aria-hidden />{t("menu.missing", { list: gaps(dish).map((gap) => t(`gap.${gap}`)).join(", ") })}</span>}</span></div></td><td className="num inline">{money(dish.priceMinor, place.currency)}</td><td className="inline">{badge(dish, versions)}</td><td className="inline"><Badge tone={dish.published ? "ok" : "plain"}>{t(dish.published ? "menu.live" : "menu.hidden")}</Badge></td>
              <td className="acts"><div><Switch showLabel={false} label={`${t("dish.available")}: ${dish.name}`} checked={dish.available} onChange={(available) => run(() => services.dishes.update(dish.id, { available }), refresh)} /><IconButton label={t("menu.copy", { name: dish.name })} icon={Copy} disabled={busy} onClick={() => duplicate(dish)} /></div></td></tr>)}</tbody></table></section> : null;
        })}</div>}
      </>;
    }}</Loaded>
    <Dialog open={manage} kind="drawer" title={t("menu.categories")} onClose={() => setManage(false)}>{categories.data && <CategoryEditor categories={categories.data} />}</Dialog>
  </>;
}

function CategoryEditor({ categories }: { categories: Category[] }) {
  const services = useServices(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction(), [name, setName] = useState(""), [error, setError] = useState<string>(), [editing, setEditing] = useState<{ id: string; name: string } | null>(null), [blocked, setBlocked] = useState(false);
  const duplicate = (problem: unknown) => { if (problem instanceof ServiceError && problem.code === "conflict") { setError(t("category.duplicate")); return; } throw problem; };
  async function add(event: FormEvent) {
    event.preventDefault();
    if (!name.trim()) return setError(t("field.required", { field: t("category.name") }));
    await run(async () => { try { await services.menu.createCategory(name); setName(""); setError(undefined); await refresh(); toast(t("category.added")); } catch (problem) { duplicate(problem); } });
  }
  async function remove(id: string) {
    await run(async () => { try { await services.menu.removeCategory(id); setBlocked(false); await refresh(); toast(t("category.deleted")); } catch (problem) { if (problem instanceof ServiceError && problem.code === "conflict") setBlocked(true); else throw problem; } });
  }
  function move(index: number, by: number) {
    const ids = categories.map((c) => c.id), [id] = ids.splice(index, 1);
    ids.splice(index + by, 0, id!);
    void run(() => services.menu.reorderCategories(ids), refresh);
  }
  async function rename(event: FormEvent) {
    event.preventDefault();
    if (!editing?.name.trim()) return;
    await run(async () => { try { await services.menu.renameCategory(editing.id, editing.name); setEditing(null); setError(undefined); await refresh(); } catch (problem) { duplicate(problem); } });
  }
  return <><form className="row" noValidate onSubmit={add} style={{ alignItems: "end" }}><div className="grow"><TextField label={t("category.name")} value={name} maxLength={60} error={error} onChange={(event) => { setName(event.target.value); setError(undefined); }} /></div><Button type="submit" busy={busy}>{t("category.add")}</Button></form>
    {blocked && <Notice tone="warn" role="alert">{t("category.inUse")}</Notice>}
    <ul>{categories.map((category, index) => <li key={category.id} className="cat-row">{editing?.id === category.id ? <form className="row nowrap grow" onSubmit={rename}><input className="input" autoFocus aria-label={t("category.name")} value={editing.name} onChange={(event) => setEditing({ ...editing, name: event.target.value })} /><IconButton type="submit" label={t("common.save")} icon={Check} /></form> : <><strong className="grow truncate">{category.name}</strong>
      <IconButton label={t("category.up", { name: category.name })} icon={ArrowUp} disabled={busy || index === 0} onClick={() => move(index, -1)} /><IconButton label={t("category.down", { name: category.name })} icon={ArrowDown} disabled={busy || index === categories.length - 1} onClick={() => move(index, 1)} /><IconButton label={t("category.rename", { name: category.name })} icon={Pencil} onClick={() => setEditing({ id: category.id, name: category.name })} /><IconButton label={t("category.delete", { name: category.name })} icon={Trash2} disabled={busy} onClick={() => remove(category.id)} /></>}</li>)}</ul></>;
}
