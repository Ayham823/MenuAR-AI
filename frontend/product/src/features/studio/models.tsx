import { Box, Check, GitCompareArrows, X } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useParams } from "react-router";
import type { Dish, ModelVersion } from "../../contracts/types";
import { Badge, Button, Card, Dialog, EmptyState, LinkButton, Loaded, Notice, PageHead, Select, Switch, TextArea, useAction, useToast } from "../../design";
import { t } from "../../i18n";
import { count, dateTime, megabytes } from "../../lib/format";
import { useRefresh, useServices } from "../../services";
import { useDishes, useModel, useModels } from "../../services/hooks";
import { SizeStatement } from "../viewer/ArLauncher";
import { ModelViewer, type ViewerHandle } from "../viewer/ModelViewer";
import { StatusBadge } from "./shared";
import { StartCapture } from "./work";

export function ModelCard({ model, dish }: { model: ModelVersion; dish: Dish | undefined }) {
  return <Link className="model-card" to={`/studio/models/${model.id}`}><div className="stagebox">{model.assets.posterUrl && <img src={model.assets.posterUrl} alt="" loading="lazy" />}</div><div><strong>{dish?.name}</strong><div className="row between"><span className="muted small">{t("models.version", { revision: model.revision })}</span>{dish?.approvedModelId === model.id ? <Badge tone="ok">{t("models.current")}</Badge> : <StatusBadge status={model.review} />}</div></div></Link>;
}

export function ModelsPage() {
  const models = useModels(), dishes = useDishes();
  return <><PageHead title={t("models.title")} /><Loaded of={[models, dishes]}>{(all, menu) => { const order = [...all].sort((a, b) => Number(b.review === "in_review") - Number(a.review === "in_review")); return !all.length ? <EmptyState icon={Box} title={t("models.empty")} detail={t("models.emptyDetail")} action={<LinkButton to="/studio/capture">{t("nav.capture")}</LinkButton>} /> : <div className="model-grid">{order.map((model) => <ModelCard key={model.id} model={model} dish={menu.find((dish) => dish.id === model.dishId)} />)}</div>; }}</Loaded></>;
}

function Facts({ model }: { model: ModelVersion }) {
  const { assets } = model, rows: [string, string][] = [
    [t("models.source"), t(model.provenance === "synthetic_demo" ? "models.synthetic" : "models.reconstruction")], [t("models.engine"), model.engine], [t("models.photosUsed"), count(model.photoCount)], [t("models.triangles"), count(model.triangles)],
    [t("models.glb"), megabytes(assets.glbBytes)], [t("models.usdz"), assets.usdzUrl ? megabytes(assets.usdzBytes ?? 0) : t("models.missing")], [t("models.created"), dateTime(model.createdAt)],
  ];
  return <dl className="facts">{rows.map(([name, value]) => <div key={name} style={{ display: "contents" }}><dt>{name}</dt><dd className="num">{value}</dd></div>)}</dl>;
}

export function ReviewPage() {
  const { modelId = "" } = useParams(), model = useModel(modelId), models = useModels(), dishes = useDishes(), services = useServices(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction(), [rejecting, setRejecting] = useState(false), [note, setNote] = useState(""), [again, setAgain] = useState(false);
  const decide = (item: ModelVersion, approve: boolean) => run(() => services.models.review(item.id, { approve, ...(approve ? {} : { note }) }), async () => { setRejecting(false); await refresh(); toast(t(approve ? "models.approved" : "models.rejected", { revision: item.revision })); });
  return <Loaded of={[model, models, dishes]}>{(item, all, menu) => { const dish = menu.find((entry) => entry.id === item.dishId), current = dish?.approvedModelId === item.id, several = all.filter((other) => other.dishId === item.dishId).length > 1; return <>
    <PageHead title={dish?.name ?? t("models.review")} detail={<span className="row">{t("models.version", { revision: item.revision })}{current ? <Badge tone="ok">{t("models.current")}</Badge> : <StatusBadge status={item.review} />}</span>} actions={several && <LinkButton look="secondary" to={`/studio/models/compare/${item.dishId}?right=${item.id}`}><GitCompareArrows size={18} aria-hidden />{t("models.compare")}</LinkButton>} />
    <div className="review"><ModelViewer model={item} name={dish?.name ?? ""} tools /><div className="stack">
      {item.reviewNote && <Notice tone="warn"><strong>{t("models.note")}:</strong> {item.reviewNote}</Notice>}
      <Card className="stack"><h2 style={{ fontSize: "var(--t-lg)" }}>{t("models.check")}</h2><ul className="checks"><li>{t("models.check1")}</li><li>{t("models.check2")}</li><li>{t("models.check3")}</li></ul><div className="row">{!current && <Button busy={busy} onClick={() => decide(item, true)}><Check size={18} aria-hidden />{t("models.approve")}</Button>}{item.review !== "rejected" ? <Button look="secondary" disabled={busy} onClick={() => setRejecting(true)}><X size={18} aria-hidden />{t("models.reject")}</Button> : <Button look="secondary" onClick={() => setAgain(true)}>{t("models.recapture")}</Button>}</div></Card>
      <SizeStatement model={item} /><Card className="stack"><h2 style={{ fontSize: "var(--t-lg)" }}>{t("models.facts")}</h2><Facts model={item} /></Card></div></div>
    <Dialog open={rejecting} title={t("models.rejectTitle")} onClose={() => setRejecting(false)}><TextArea label={t("models.note")} optional hint={t("models.rejectHint")} maxLength={300} value={note} onChange={(event) => setNote(event.target.value)} /><div className="modal-foot"><Button look="secondary" onClick={() => setRejecting(false)}>{t("common.cancel")}</Button><Button look="danger" busy={busy} onClick={() => decide(item, false)}>{t("models.reject")}</Button></div></Dialog>
    <StartCapture open={again} dishId={item.dishId} onClose={() => setAgain(false)} /></>; }}</Loaded>;
}

export function ComparePage() {
  const { dishId = "" } = useParams(), models = useModels(), dishes = useDishes();
  return <Loaded of={[models, dishes]}>{(all, menu) => { const own = all.filter((model) => model.dishId === dishId).sort((a, b) => a.revision - b.revision), name = menu.find((dish) => dish.id === dishId)?.name ?? ""; return <><PageHead title={t("compare.title")} detail={name} />{own.length < 2 ? <EmptyState icon={GitCompareArrows} title={t("compare.need")} detail={t("compare.needDetail")} /> : <Compare models={own} name={name} />}</>; }}</Loaded>;
}
function Compare({ models, name }: { models: ModelVersion[]; name: string }) {
  const [ids, setIds] = useState([models.at(-2)!.id, models.at(-1)!.id]), [sync, setSync] = useState(true), views = [useRef<ViewerHandle>(null), useRef<ViewerHandle>(null)];
  const follow = (from: number) => (orbit: string) => { const other = views[1 - from]!.current?.element; if (sync && other) { other.cameraOrbit = orbit; other.jumpCameraToGoal(); } };
  return <div className="stack"><Switch label={t("compare.sync")} checked={sync} onChange={setSync} /><div className="compare">{ids.map((id, side) => { const model = models.find((item) => item.id === id)!; return <div key={side} className="stack"><Select label={t(side ? "compare.right" : "compare.left")} value={id} onChange={(event) => setIds((now) => now.map((old, i) => (i === side ? event.target.value : old)))}>{models.map((item) => <option key={item.id} value={item.id}>{t("models.version", { revision: item.revision })}</option>)}</Select><ModelViewer ref={views[side]!} model={model} name={`${name}, ${t("models.version", { revision: model.revision })}`} onOrbit={follow(side)} /><Card className="stack"><div className="row between"><StatusBadge status={model.review} /><Link to={`/studio/models/${model.id}`}>{t("models.review")}</Link></div>{model.reviewNote && <p className="small muted">{model.reviewNote}</p>}<Facts model={model} /></Card></div>; })}</div></div>;
}
