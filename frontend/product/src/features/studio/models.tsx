import { ArrowLeftRight, ArrowRight, Box, Check, GitCompareArrows, X } from "lucide-react";
import { useRef, useState, type RefObject } from "react";
import { Link, useParams, useSearchParams } from "react-router";
import type { Dish, ModelVersion } from "../../contracts/types";
import { Badge, Button, Card, Dialog, EmptyState, LinkButton, Loaded, Notice, PageHead, Segmented, Select, Switch, TextArea, useAction, useToast } from "../../design";
import { t } from "../../i18n";
import { engineText, engineTitle } from "../../lib/engines";
import { trustedSize } from "../../lib/rules";
import { count, dateTime, duration, megabytes } from "../../lib/format";
import { useRefresh, useServices } from "../../services";
import { useDishes, useJobs, useModel, useModels } from "../../services/hooks";
import { SizeStatement } from "../viewer/ArLauncher";
import { ModelViewer, type ViewerHandle } from "../viewer/ModelViewer";
import { StatusBadge } from "./shared";
import { StartCapture } from "./work";

export function ModelCard({ model, dish }: { model: ModelVersion; dish: Dish | undefined }) {
  return <Link className="model-card" to={`/studio/models/${model.id}`}><div className="stagebox">{model.assets.posterUrl ? <img src={model.assets.posterUrl} alt="" loading="lazy" /> : <span className="no-poster"><Box size={40} aria-hidden /></span>}</div><div><strong>{dish?.name}</strong><div className="row between"><span className="muted small">{t("models.version", { revision: model.revision })}</span>{dish?.approvedModelId === model.id ? <Badge tone="ok">{t("models.current")}</Badge> : <StatusBadge status={model.review} />}</div></div></Link>;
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
    [t("models.glb"), megabytes(assets.glbBytes)], [t("models.usdz"), assets.usdzUrl ? megabytes(assets.usdzBytes ?? 0) : t("models.missing")], [t("models.size"), t(trustedSize(model) ? "size.verified" : "models.unmeasured")], [t("models.created"), dateTime(model.createdAt)],
  ];
}
const Facts = ({ model }: { model: ModelVersion }) => <dl className="facts">{facts(model).map(([name, value]) => <div key={name} style={{ display: "contents" }}><dt>{name}</dt><dd className="num">{value}</dd></div>)}</dl>;

/** Camera positions for looking at every side in the same way. */
const SIDES = { front: "0deg 72deg auto", right: "90deg 72deg auto", back: "180deg 72deg auto", left: "270deg 72deg auto", top: "0deg 12deg auto" } as const;
function Sides({ views }: { views: RefObject<ViewerHandle | null>[] }) {
  const show = (orbit: string) => { for (const view of views) { const element = view.current?.element; if (element) { element.resetTurntableRotation(0); element.cameraOrbit = orbit; element.fieldOfView = "auto"; } } };
  return <div className="row sides" role="group" aria-label={t("models.sides")}>{(Object.keys(SIDES) as (keyof typeof SIDES)[]).map((side) => <Button key={side} look="secondary" onClick={() => show(SIDES[side])}>{t(`side.${side}`)}</Button>)}</div>;
}
/** Approve or reject one version. Used by the review page and by the comparison. */
function useDecision() {
  const services = useServices(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction(), [rejecting, setRejecting] = useState<ModelVersion | null>(null), [note, setNote] = useState("");
  const decide = (item: ModelVersion, approve: boolean) => run(() => services.models.review(item.id, { approve, ...(approve || !note.trim() ? {} : { note: note.trim() }) }), async () => { setRejecting(null); setNote(""); await refresh(); toast(t(approve ? "models.approved" : "models.rejected", { revision: item.revision })); });
  const dialog = <Dialog open={rejecting !== null} title={t("models.rejectTitle")} onClose={() => setRejecting(null)}><TextArea label={t("models.note")} optional hint={t("models.rejectHint")} maxLength={300} value={note} onChange={(event) => setNote(event.target.value)} /><div className="modal-foot"><Button look="secondary" onClick={() => setRejecting(null)}>{t("common.cancel")}</Button><Button look="danger" busy={busy} onClick={() => rejecting && decide(rejecting, false)}>{t("models.reject")}</Button></div></Dialog>;
  return { busy, approve: (item: ModelVersion) => decide(item, true), reject: setRejecting, dialog };
}

export function ReviewPage() {
  const { modelId = "" } = useParams(), model = useModel(modelId), models = useModels(), dishes = useDishes(), { busy, approve, reject, dialog } = useDecision(), [again, setAgain] = useState(false), [plain, setPlain] = useState(false), viewer = useRef<ViewerHandle>(null);
  return <Loaded of={[model, models, dishes]}>{(item, all, menu) => { const dish = menu.find((entry) => entry.id === item.dishId), current = dish?.approvedModelId === item.id, several = all.filter((other) => other.dishId === item.dishId).length > 1, live = all.find((other) => other.id === dish?.approvedModelId), next = all.find((other) => other.review === "in_review" && other.id !== item.id); return <>
    <PageHead title={dish?.name ?? t("models.review")} detail={<span className="row">{t("models.version", { revision: item.revision })}{current ? <Badge tone="ok">{t("models.current")}</Badge> : <StatusBadge status={item.review} />}</span>} actions={<>{several && <LinkButton look="secondary" to={`/studio/models/compare/${item.dishId}?right=${item.id}`}><GitCompareArrows size={18} aria-hidden />{t("models.compare")}</LinkButton>}{item.review !== "in_review" && next && <LinkButton to={`/studio/models/${next.id}`}>{t("models.next")}<ArrowRight size={18} aria-hidden /></LinkButton>}</>} />
    <div className="review"><div className="stack"><ModelViewer key={item.id} ref={viewer} model={item} name={dish?.name ?? ""} tools plain={plain} /><div className="row between"><Sides views={[viewer]} /><Switch label={t("compare.plain")} checked={plain} onChange={setPlain} /></div></div><div className="stack">
      {item.reviewNote && <Notice tone="warn"><strong>{t("models.note")}:</strong> {item.reviewNote}</Notice>}
      <Card className="stack"><h2 style={{ fontSize: "var(--t-lg)" }}>{t("models.check")}</h2><ul className="checks"><li>{t("models.check1")}</li><li>{t("models.check2")}</li><li>{t("models.check3")}</li></ul>{item.review === "in_review" && live && !current && <p className="small muted">{t("models.replaces", { revision: live.revision })}</p>}<div className="row">{!current && <Button busy={busy} onClick={() => approve(item)}><Check size={18} aria-hidden />{t("models.approve")}</Button>}{item.review !== "rejected" ? <Button look="secondary" disabled={busy} onClick={() => reject(item)}><X size={18} aria-hidden />{t("models.reject")}</Button> : <Button look="secondary" onClick={() => setAgain(true)}>{t("models.recapture")}</Button>}</div></Card>
      <SizeStatement model={item} /><Card className="stack"><h2 style={{ fontSize: "var(--t-lg)" }}>{t("models.facts")}</h2><Facts model={item} />{engineText(item.engine) && <p className="small muted">{engineText(item.engine)!.limits}</p>}</Card></div></div>
    {dialog}{again && <StartCapture open dishId={item.dishId} engine={item.engine} onClose={() => setAgain(false)} />}</>; }}</Loaded>;
}

export function ComparePage() {
  const { dishId = "" } = useParams(), models = useModels(), dishes = useDishes();
  return <Loaded of={[models, dishes]}>{(all, menu) => { const own = all.filter((model) => model.dishId === dishId).sort((a, b) => a.revision - b.revision), name = menu.find((dish) => dish.id === dishId)?.name ?? ""; return <><PageHead title={t("compare.title")} detail={name} />{own.length < 2 ? <EmptyState icon={GitCompareArrows} title={t("compare.need")} detail={t("compare.needDetail")} /> : <Compare models={own} dish={menu.find((dish) => dish.id === dishId)} name={name} />}</>; }}</Loaded>;
}
type Look = "side" | "spot";
function Compare({ models, dish, name }: { models: ModelVersion[]; dish: Dish | undefined; name: string }) {
  const [params, setParams] = useSearchParams(), jobs = useJobs(), { busy, approve, reject, dialog } = useDecision(), [sync, setSync] = useState(true), [look, setLook] = useState<Look>(() => (matchMedia("(max-width: 700px)").matches ? "spot" : "side")), [front, setFront] = useState(0), [plain, setPlain] = useState(false), [only, setOnly] = useState(false), left = useRef<ViewerHandle>(null), right = useRef<ViewerHandle>(null), views = [left, right];
  const by = (key: string) => models.find((item) => item.id === params.get(key)), b = by("right") ?? models.filter((item) => item !== by("left")).at(-1)!, others = models.filter((item) => item !== b), a = by("left") ?? others.find((item) => item.id === dish?.approvedModelId) ?? others.at(-1)!;
  const pair = [a, b], spot = look === "spot", choose = (first: string, second: string) => setParams({ left: first, right: second }, { replace: true, preventScrollReset: true });
  const follow = (from: number) => (orbit: string, fov: string) => { const other = views[1 - from]!.current?.element; if ((sync || spot) && other) { other.cameraOrbit = orbit; other.fieldOfView = fov; other.jumpCameraToGoal(); } };
  const rows = (model: ModelVersion): Fact[] => { const job = jobs.data?.find((item) => item.modelId === model.id); return [...facts(model), [t("compare.took"), job?.finishedAt ? duration(Date.parse(job.finishedAt) - Date.parse(job.createdAt)) : t("compare.unknown")]]; };
  const [mine, theirs] = [rows(a), rows(b)], shown = mine.map(([label, value], i) => ({ label, value, other: theirs[i]![1] })).filter((row) => !only || row.value !== row.other);
  return <div className="stack"><div className="row between"><Segmented label={t("compare.look")} value={look} onChange={(next: Look) => setLook(next)} options={[{ value: "side", label: t("compare.side") }, { value: "spot", label: t("compare.spot") }]} /><Sides views={views} /></div>
    <div className="row between"><div className="row">{!spot && <Switch label={t("compare.sync")} checked={sync} onChange={setSync} />}<Switch label={t("compare.plain")} checked={plain} onChange={setPlain} /></div><div className="row">{spot && <Button onClick={() => setFront(1 - front)}><ArrowLeftRight size={18} aria-hidden />{t("compare.flip", { revision: pair[1 - front]!.revision })}</Button>}{!spot && <Button look="secondary" onClick={() => choose(b.id, a.id)}><ArrowLeftRight size={18} aria-hidden />{t("compare.swap")}</Button>}</div></div>
    {spot && <p className="small muted" role="status">{t("compare.showing", { revision: pair[front]!.revision })}</p>}
    <div className={`compare ${spot ? "spot" : ""}`}>{pair.map((model, side) => <div key={side} className={`stack ${spot && side !== front ? "behind" : ""}`} inert={spot && side !== front}><Select label={t(spot ? (side ? "compare.second" : "compare.first") : side ? "compare.right" : "compare.left")} value={model.id} onChange={(event) => { const next = event.target.value; choose(side ? (next === a.id ? b.id : a.id) : next, side ? next : (next === b.id ? a.id : b.id)); }}>{models.map((item) => <option key={item.id} value={item.id}>{t("models.version", { revision: item.revision })}</option>)}</Select><ModelViewer key={model.id} ref={views[side]!} model={model} plain={plain} name={`${name}, ${t("models.version", { revision: model.revision })}`} onOrbit={follow(side)} />
      <div className="row between"><span className="row">{dish?.approvedModelId === model.id ? <Badge tone="ok">{t("models.current")}</Badge> : <StatusBadge status={model.review} />}<Link to={`/studio/models/${model.id}`}>{t("models.review")}</Link></span><span className="row">{dish?.approvedModelId !== model.id && <Button disabled={busy} aria-label={`${t("models.approve")}: ${t("models.version", { revision: model.revision })}`} onClick={() => approve(model)}>{t("models.approve")}</Button>}{model.review !== "rejected" && <Button look="secondary" disabled={busy} aria-label={`${t("models.reject")}: ${t("models.version", { revision: model.revision })}`} onClick={() => reject(model)}>{t("models.reject")}</Button>}</span></div>{model.reviewNote && <p className="small muted">{t("models.note")}: {model.reviewNote}</p>}</div>)}</div>
    <div className="evidence"><Card className="no-pad"><div className="cat-title"><h2>{t("compare.table")}</h2><Switch label={t("compare.only")} checked={only} onChange={setOnly} /></div><table className="versus"><caption className="sr">{t("compare.table")}</caption><thead><tr><th scope="col">{t("compare.detail")}</th>{pair.map((model, side) => <th key={side} scope="col">{t("models.version", { revision: model.revision })}</th>)}</tr></thead><tbody>{shown.map(({ label, value, other }) => <tr key={label} className={value === other ? "" : "differs"}><th scope="row">{label}</th><td className="num">{value}</td><td className="num">{other}</td></tr>)}</tbody></table>{!shown.length && <p className="muted" style={{ padding: 16 }}>{t("compare.same")}</p>}</Card>
      {dish && <RealDish dish={dish} />}</div>
    <p className="small muted">{t("compare.meaning")}</p>{dialog}</div>;
}
/** The restaurant's own photo is the only thing here a model can be held against. */
function RealDish({ dish }: { dish: Dish }) {
  const [at, setAt] = useState(0), image = dish.images[at] ?? dish.images[0];
  return <Card className="stack real-dish"><h2>{t("compare.photo")}</h2>{image ? <><img src={image.url} alt={image.alt} />{dish.images.length > 1 && <Select label={t("compare.whichPhoto")} value={String(at)} onChange={(event) => setAt(Number(event.target.value))}>{dish.images.map((item, i) => <option key={item.id} value={i}>{i + 1}</option>)}</Select>}{image.source === "synthetic_demo" && <p className="small muted">{t("photo.synthetic")}</p>}</> : <p className="muted">{t("compare.noPhoto")} <Link to={`/studio/dishes/${dish.id}?tab=photos`}>{t("photo.add")}</Link></p>}</Card>;
}
