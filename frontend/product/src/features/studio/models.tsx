import { ArrowLeftRight, Box, GitCompareArrows } from "lucide-react";
import { useRef, useState, type RefObject } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import type { Dish, ModelVersion } from "../../contracts/types";
import { Badge, Button, Card, EmptyState, LinkButton, Loaded, PageHead, Segmented, Select, Switch } from "../../design";
import { t } from "../../i18n";
import { engineTitle } from "../../lib/engines";
import { verification } from "../../lib/review";
import { trustedSize } from "../../lib/rules";
import { count, dateTime, duration, megabytes, seconds } from "../../lib/format";
import { useDishes, useJobs, useModels } from "../../services/hooks";
import { isServed, small } from "../../lib/picture";
import type { Surface } from "../viewer/inspect";
import { look, ModelViewer, VIEWS, type View, type ViewerHandle } from "../viewer/ModelViewer";
import { posterOf } from "../viewer/posters";
import { Rejection, SurfacePicker, useDecision } from "./review";
import { StatusBadge, useSavePoster } from "./shared";

export function ModelCard({ model, dish }: { model: ModelVersion; dish: Dish | undefined }) {
  return <Link className="model-card" to={`/studio/models/${model.id}`}><div className="stagebox">{posterOf(model) ? <img className={isServed(posterOf(model)!) ? "solid" : ""} src={small(posterOf(model)!)} alt="" loading="lazy" /> : <span className="no-poster"><Box size={40} aria-hidden /></span>}</div><div><strong>{dish?.name}</strong><div className="row between"><span className="muted small">{t("models.version", { revision: model.revision })}</span>{dish?.approvedModelId === model.id ? <Badge tone="ok">{t("models.current")}</Badge> : <StatusBadge status={model.review} />}</div>{verification(model) !== "passed" && <Badge tone={verification(model) === "failed" ? "bad" : "warn"}>{t(`verify.${verification(model)}`)}</Badge>}</div></Link>;
}

export function ModelsPage() {
  const models = useModels(), dishes = useDishes();
  return <><PageHead title={t("models.title")} /><Loaded of={[models, dishes]}>{(all, menu) => { const order = [...all].sort((a, b) => Number(b.review === "in_review") - Number(a.review === "in_review")); return !all.length ? <EmptyState icon={Box} title={t("models.empty")} detail={t("models.emptyDetail")} action={<LinkButton to="/studio/capture">{t("nav.capture")}</LinkButton>} /> : <div className="model-grid">{order.map((model) => <ModelCard key={model.id} model={model} dish={menu.find((dish) => dish.id === model.dishId)} />)}</div>; }}</Loaded></>;
}

type Fact = [name: string, value: string];
function facts(model: ModelVersion): Fact[] {
  const { assets } = model;
  return [
    [t("models.source"), t(model.provenance === "synthetic_demo" ? "models.synthetic" : "models.reconstruction")], [t("models.engine"), engineTitle(model.engine)], [t("models.photosUsed"), count(model.photoCount)], [t("models.triangles"), count(model.triangles)],
    [t("models.glb"), megabytes(assets.glbBytes)], [t("facts.download"), seconds(assets.glbBytes * 8 / 10e6)], [t("models.usdz"), assets.usdzUrl ? megabytes(assets.usdzBytes ?? 0) : t("models.missing")], [t("models.size"), t(trustedSize(model) ? "size.verified" : model.measurement.status === "estimated" ? "size.estimated" : "models.unmeasured")], ...(model.measurement.spread != null ? [[t("size.spread"), `${(model.measurement.spread * 100).toFixed(1)}%`] as Fact] : []), [t("models.created"), dateTime(model.createdAt)],
  ];
}
export const Facts = ({ model, more = [] }: { model: ModelVersion; more?: Fact[] }) => <dl className="facts">{[...facts(model), ...more].map(([name, value]) => <div key={name} style={{ display: "contents" }}><dt>{name}</dt><dd className="num">{value}</dd></div>)}</dl>;

export function Sides({ views }: { views: RefObject<ViewerHandle | null>[] }) {
  return <div className="row sides" role="group" aria-label={t("models.sides")}>{(Object.keys(VIEWS) as View[]).map((side) => <Button key={side} look="secondary" onClick={() => views.forEach((view) => look(view.current?.element, VIEWS[side]))}>{t(`side.${side}`)}</Button>)}</div>;
}

export function ComparePage() {
  const { dishId = "" } = useParams(), models = useModels(), dishes = useDishes();
  return <Loaded of={[models, dishes]}>{(all, menu) => { const own = all.filter((model) => model.dishId === dishId).sort((a, b) => a.revision - b.revision), name = menu.find((dish) => dish.id === dishId)?.name ?? ""; return <><PageHead title={t("compare.title")} detail={name} />{own.length < 2 ? <EmptyState icon={GitCompareArrows} title={t("compare.need")} detail={t("compare.needDetail")} /> : <Compare models={own} dishes={menu} dish={menu.find((dish) => dish.id === dishId)} name={name} />}</>; }}</Loaded>;
}
type Layout = "side" | "spot";
function Compare({ models, dishes, dish, name }: { models: ModelVersion[]; dishes: Dish[]; dish: Dish | undefined; name: string }) {
  const [params, setParams] = useSearchParams(), jobs = useJobs(), savePoster = useSavePoster(), { busy, approve, reject, dialog } = useDecision(dishes, models), [sync, setSync] = useState(true), [layout, setLayout] = useState<Layout>(() => (matchMedia("(max-width: 700px)").matches ? "spot" : "side")), [front, setFront] = useState(0), [surface, setSurface] = useState<Surface>("colour"), [only, setOnly] = useState(false), left = useRef<ViewerHandle>(null), right = useRef<ViewerHandle>(null), views = [left, right];
  const by = (key: string) => models.find((item) => item.id === params.get(key)), b = by("right") ?? models.filter((item) => item !== by("left")).at(-1)!, others = models.filter((item) => item !== b), a = by("left") ?? others.find((item) => item.id === dish?.approvedModelId) ?? others.at(-1)!;
  const pair = [a, b], spot = layout === "spot", choose = (first: string, second: string) => setParams({ left: first, right: second }, { replace: true, preventScrollReset: true });
  const follow = (from: number) => (orbit: string, fov: string) => { const other = views[1 - from]!.current?.element; if ((sync || spot) && other) { other.cameraOrbit = orbit; other.fieldOfView = fov; other.jumpCameraToGoal(); } };
  const rows = (model: ModelVersion): Fact[] => { const job = jobs.data?.find((item) => item.modelId === model.id); return [...facts(model), [t("compare.took"), job?.finishedAt ? duration(Date.parse(job.finishedAt) - Date.parse(job.createdAt)) : t("compare.unknown")]]; };
  const [mine, theirs] = [rows(a), rows(b)], shown = mine.map(([label, value], i) => ({ label, value, other: theirs[i]![1] })).filter((row) => !only || row.value !== row.other);
  return <div className="stack"><div className="row between"><Segmented label={t("compare.look")} value={layout} onChange={(next: Layout) => setLayout(next)} options={[{ value: "side", label: t("compare.side") }, { value: "spot", label: t("compare.spot") }]} /><Sides views={views} /></div>
    <div className="row between"><div className="row">{!spot && <Switch label={t("compare.sync")} checked={sync} onChange={setSync} />}<SurfacePicker value={surface} onChange={setSurface} /></div><div className="row">{spot && <Button onClick={() => setFront(1 - front)}><ArrowLeftRight size={18} aria-hidden />{t("compare.flip", { revision: pair[1 - front]!.revision })}</Button>}{!spot && <Button look="secondary" onClick={() => choose(b.id, a.id)}><ArrowLeftRight size={18} aria-hidden />{t("compare.swap")}</Button>}</div></div>
    {spot && <p className="small muted" role="status">{t("compare.showing", { revision: pair[front]!.revision })}</p>}
    <div className={`compare ${spot ? "spot" : ""}`}>{pair.map((model, side) => <div key={side} className={`stack ${spot && side !== front ? "behind" : ""}`} inert={spot && side !== front}><Select label={t(spot ? (side ? "compare.second" : "compare.first") : side ? "compare.right" : "compare.left")} value={model.id} onChange={(event) => { const next = event.target.value; choose(side ? (next === a.id ? b.id : a.id) : next, side ? next : (next === b.id ? a.id : b.id)); }}>{models.map((item) => <option key={item.id} value={item.id}>{t("models.version", { revision: item.revision })}</option>)}</Select><ModelViewer key={model.id} ref={views[side]!} model={model} surface={surface} name={`${name}, ${t("models.version", { revision: model.revision })}`} onOrbit={follow(side)} onPoster={savePoster(model.id)} />
      <div className="row between"><span className="row">{dish?.approvedModelId === model.id ? <Badge tone="ok">{t("models.current")}</Badge> : <StatusBadge status={model.review} />}<Link to={`/studio/models/${model.id}`}>{t("models.review")}</Link></span><span className="row">{dish?.approvedModelId !== model.id && <Button disabled={busy} aria-label={`${t("models.approve")}: ${t("models.version", { revision: model.revision })}`} onClick={() => approve(model)}>{t("models.approve")}</Button>}{model.review !== "rejected" && <Button look="secondary" disabled={busy} aria-label={`${t("models.reject")}: ${t("models.version", { revision: model.revision })}`} onClick={() => reject(model)}>{t("models.reject")}</Button>}</span></div>{(model.reviewNote || Boolean(model.defects?.length)) && <p className="small muted">{t("models.note")}: <Rejection model={model} /></p>}</div>)}</div>
    <div className="evidence"><Card className="no-pad"><div className="cat-title"><h2>{t("compare.table")}</h2><Switch label={t("compare.only")} checked={only} onChange={setOnly} /></div><table className="versus"><caption className="sr">{t("compare.table")}</caption><thead><tr><th scope="col">{t("compare.detail")}</th>{pair.map((model, side) => <th key={side} scope="col">{t("models.version", { revision: model.revision })}</th>)}</tr></thead><tbody>{shown.map(({ label, value, other }) => <tr key={label} className={value === other ? "" : "differs"}><th scope="row">{label}</th><td className="num">{value}</td><td className="num">{other}</td></tr>)}</tbody></table>{!shown.length && <p className="muted" style={{ padding: 16 }}>{t("compare.same")}</p>}</Card>
      {dish && <RealDish dish={dish} />}</div>
    <p className="small muted">{t("compare.meaning")}</p>{dialog}</div>;
}
/** The restaurant's own photo is the only thing here a model can be held against. */
function RealDish({ dish }: { dish: Dish }) {
  const [at, setAt] = useState(0), image = dish.images[at] ?? dish.images[0];
  return <Card className="stack real-dish"><h2>{t("compare.photo")}</h2>{image ? <><img src={image.url} alt={image.alt} />{dish.images.length > 1 && <Select label={t("compare.whichPhoto")} value={String(at)} onChange={(event) => setAt(Number(event.target.value))}>{dish.images.map((item, i) => <option key={item.id} value={i}>{i + 1}</option>)}</Select>}{image.source === "synthetic_demo" && <p className="small muted">{t("photo.synthetic")}</p>}</> : <p className="muted">{t("compare.noPhoto")} <Link to={`/studio/dishes/${dish.id}?tab=photos`}>{t("photo.add")}</Link></p>}</Card>;
}
