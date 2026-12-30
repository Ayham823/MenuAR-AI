import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Camera, Check, GitCompareArrows, ImageOff, X } from "lucide-react";
import { useRef, useState, useSyncExternalStore, type RefObject } from "react";
import { Link, useParams } from "react-router";
import { DEFECTS, type Defect, type Dish, type Id, type ModelVersion } from "../../contracts/types";
import { Badge, Button, Card, ChipToggle, Dialog, LinkButton, Loaded, Notice, PageHead, Segmented, TextArea, useAction, useToast } from "../../design";
import { t, type TextKey } from "../../i18n";
import { engineText } from "../../lib/engines";
import { count, dateTime } from "../../lib/format";
import { approvable, NOTE_LIMIT, problems, reviewWarnings, unanswered, verification, type Checks } from "../../lib/review";
import { keys, useRefresh, useServices } from "../../services";
import { useDishes, useFeatures, useModel, useModels } from "../../services/hooks";
import { SizeStatement } from "../viewer/ArLauncher";
import { SURFACES, type Inspection, type Surface } from "../viewer/inspect";
import { ModelViewer, type ViewerHandle } from "../viewer/ModelViewer";
import { Facts, Sides } from "./models";
import { LOOK_AT, REASONS, StatusBadge, UNSURE, useSavePoster } from "./shared";
import { StartCapture } from "./work";

/** Answers stay while the reviewer looks at other pages, for example at the comparison. They end with the visit. */
const answers = new Map<Id, Checks>(), listeners = new Set<() => void>(), NONE: Checks = {};
const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener); }; };
function useChecks(id: Id) {
  const checks = useSyncExternalStore(subscribe, () => answers.get(id) ?? NONE);
  return { checks, answer: (item: Defect, value: "ok" | "problem") => { answers.set(id, { ...checks, [item]: value }); listeners.forEach((listener) => listener()); } };
}
function CheckRows({ id, only }: { id: Id; only?: readonly Defect[] }) {
  const { checks, answer } = useChecks(id);
  return <ul className="check-rows">{(only ?? DEFECTS).map((item) => <li key={item}><fieldset><legend>{t(`check.${item}`)}</legend>{(["ok", "problem"] as const).map((value) => <label key={value} className={`chip ${value}`}><input type="radio" name={`${id}-${item}${only ? "-d" : ""}`} checked={checks[item] === value} onChange={() => answer(item, value)} />{t(`check.${value}`)}</label>)}</fieldset></li>)}</ul>;
}
export const defectNames = (defects: readonly Defect[]) => defects.map((item) => t(`defect.${item}`)).join(", ");
/** Why a model was rejected: the marked faults, then the reviewer's own words. */
export const Rejection = ({ model: { defects = [], reviewNote } }: { model: ModelVersion }) => <>{defects.length > 0 && <strong>{defectNames(defects)}. </strong>}{reviewNote}</>;
const Advice = ({ defects }: { defects: readonly Defect[] }) => <ul className="advice small">{[...new Set(defects.map((item) => t(`advice.${item}`)))].map((text) => <li key={text}>{text}</li>)}</ul>;

/** What the server's check said. It never replaces the reviewer. */
export function VerificationNotice({ model }: { model: ModelVersion }) {
  const state = verification(model), all = new Set([model.verification?.reason, ...(model.verification?.reasons ?? [])]), reasons = (Object.keys(REASONS) as (keyof typeof REASONS)[]).filter((name) => all.has(name)), unsure = UNSURE.filter((name) => all.has(name)), look = LOOK_AT.filter((name) => model.verification?.warnings.includes(name)), simulated = model.verification?.reason === "simulated";
  return <Notice tone={state === "failed" ? "bad" : state === "passed" ? "info" : "warn"}><strong>{t(simulated ? "verify.simulated" : `verify.${state}`)}.</strong> {t(simulated ? "verify.simulatedDetail" : `verify.${state}Detail`)}{reasons.map((name) => ` ${t(`jobError.${name}`)}`)}{unsure.map((name) => ` ${t(`verify.${name}`)}`)}{look.length > 0 && <><p className="look">{t("verify.look")}</p><ul className="advice">{look.map((name) => <li key={name}>{t(`look.${name}`)}</li>)}</ul></>}</Notice>;
}

/** Approve or reject one version. Both ask first. Used by the review page and by the comparison. */
export function useDecision(dishes: Dish[] | undefined, models: ModelVersion[] | undefined) {
  const services = useServices(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction(), [asked, setAsked] = useState<{ model: ModelVersion; approve: boolean } | null>(null), close = () => setAsked(null);
  const decide = (model: ModelVersion, approve: boolean, why: { note?: string; defects?: Defect[] } = {}) => run(() => services.models.review(model.id, { approve, ...why }), async () => { close(); await refresh(); toast(t(approve ? "models.approved" : "models.rejected", { revision: model.revision })); }, { conflict: "models.refused" });
  const dish = dishes?.find((item) => item.id === asked?.model.dishId), live = models?.find((item) => item.id === dish?.approvedModelId);
  const dialog = asked && (asked.approve ? <ApproveDialog key={asked.model.id} model={asked.model} dish={dish} live={live} busy={busy} onClose={close} onReject={() => setAsked({ model: asked.model, approve: false })} onApprove={() => decide(asked.model, true)} /> : <RejectDialog key={asked.model.id} model={asked.model} busy={busy} onClose={close} onReject={(why) => decide(asked.model, false, why)} />);
  return { busy, dialog, approve: (model: ModelVersion) => setAsked({ model, approve: true }), reject: (model: ModelVersion) => setAsked({ model, approve: false }) };
}
function ApproveDialog({ model, dish, live, busy, onApprove, onReject, onClose }: { model: ModelVersion; dish: Dish | undefined; live: ModelVersion | undefined; busy: boolean; onApprove(): void; onReject(): void; onClose(): void }) {
  const { checks } = useChecks(model.id), [open] = useState(() => (problems(checks).length ? [] : unanswered(checks))), bad = problems(checks), ready = !unanswered(checks).length && !bad.length && approvable(model), photo = dish?.images[0];
  return <Dialog open title={t("approve.title", { revision: model.revision })} onClose={onClose}>
    <p className="muted">{t("approve.detail", { dish: dish?.name ?? "" })}{live && live.id !== model.id && ` ${t("models.replaces", { revision: live.revision })}`}</p>
    {photo && <img className="approve-photo" src={photo.url} alt={photo.alt} />}
    <VerificationNotice model={model} />
    {approvable(model) ? <>{open.length > 0 && <><p><strong>{t("approve.open", { count: open.length })}</strong></p><CheckRows id={model.id} only={open} /></>}{bad.length > 0 && <Notice tone="bad" role="alert">{t("approve.problems", { defects: defectNames(bad) })}</Notice>}</> : <Notice tone="bad">{t("models.refused")}</Notice>}
    <div className="modal-foot"><Button look="secondary" onClick={onClose}>{t("common.cancel")}</Button>{(bad.length > 0 || !approvable(model)) && <Button look="danger" onClick={onReject}>{t("models.reject")}</Button>}<Button busy={busy} disabled={!ready} onClick={onApprove}>{t("approve.confirm")}</Button></div>
  </Dialog>;
}
function RejectDialog({ model, busy, onReject, onClose }: { model: ModelVersion; busy: boolean; onReject(why: { note?: string; defects: Defect[] }): void; onClose(): void }) {
  const { checks } = useChecks(model.id), [defects, setDefects] = useState<Defect[]>(() => problems(checks)), [text, setText] = useState(""), note = text.trim(), given = Boolean(note) || defects.length > 0;
  return <Dialog open title={t("models.rejectTitle")} onClose={onClose}><fieldset><legend className="label" style={{ marginBottom: 10 }}>{t("reject.defects")}</legend><div className="chips">{DEFECTS.map((item) => <ChipToggle key={item} label={t(`defect.${item}`)} checked={defects.includes(item)} onChange={(event) => setDefects(DEFECTS.filter((other) => (other === item ? event.target.checked : defects.includes(other))))} />)}</div></fieldset>
    {defects.length > 0 && <div><p className="label">{t("reject.advice")}</p><Advice defects={defects} /></div>}
    <TextArea label={t("models.note")} optional={defects.length > 0} hint={t("models.rejectHint")} maxLength={NOTE_LIMIT} value={text} onChange={(event) => setText(event.target.value)} />{!given && <p className="small muted">{t("reject.need")}</p>}
    <div className="modal-foot"><Button look="secondary" onClick={onClose}>{t("common.cancel")}</Button><Button look="danger" busy={busy} disabled={!given} onClick={() => onReject({ defects, ...(note ? { note } : {}) })}>{t("models.reject")}</Button></div></Dialog>;
}

export const SurfacePicker = ({ value, onChange }: { value: Surface; onChange(next: Surface): void }) => <Segmented label={t("viewer.surface")} value={value} onChange={onChange} options={SURFACES.map((name) => ({ value: name, label: t(`surface.${name}`) }))} />;

interface Picture { id: Id; url: string; alt: string; from: "dish" | "capture" | "sample" }
/** The dish's own photos, and the ones this model was built from where the server hands them out. */
function usePictures(model: ModelVersion, dish: Dish | undefined): Picture[] {
  const { captureSessions } = useServices(), session = captureSessions.photos ? model.sessionId : null;
  const { data } = useQuery({ queryKey: [...keys.session(session ?? "none"), "photos"], enabled: Boolean(session), staleTime: Infinity, queryFn: () => captureSessions.photos!(session!) });
  return [...(dish?.images ?? []).map((image): Picture => ({ id: image.id, url: image.url, alt: image.alt, from: image.source === "synthetic_demo" ? "sample" : "dish" })), ...(data ?? []).map((photo): Picture => ({ id: photo.id, url: photo.url, alt: t("reference.captureAlt", { number: photo.position + 1 }), from: "capture" }))];
}
/** Nobody knows where a photo was taken from. The reviewer turns the model until it fits, and each photo keeps that view. */
function Reference({ pictures, dish, viewer }: { pictures: Picture[]; dish: Dish | undefined; viewer: RefObject<ViewerHandle | null> }) {
  const [at, setAt] = useState(0), kept = useRef(new Map<Id, [orbit: string, fov: string]>()), shown = pictures[at] ?? pictures[0];
  if (!shown) return <div className="reference empty"><ImageOff size={34} aria-hidden /><p>{t("compare.noPhoto")}</p>{dish && <Link to={`/studio/dishes/${dish.id}?tab=photos`}>{t("photo.add")}</Link>}</div>;
  const pick = (index: number) => {
    const element = viewer.current?.element, next = kept.current.get(pictures[index]!.id);
    if (element?.loaded) { kept.current.set(shown.id, [element.getCameraOrbit().toString(), `${element.getFieldOfView()}deg`]); if (next) { element.resetTurntableRotation(0); [element.cameraOrbit, element.fieldOfView] = next; } }
    setAt(index);
  };
  return <div className="reference"><img src={shown.url} alt={shown.alt} /><Badge tone={shown.from === "sample" ? "warn" : "plain"}>{t(`reference.${shown.from}`)}</Badge>{pictures.length > 1 && <ul className="strip" aria-label={t("compare.whichPhoto")}>{pictures.map((picture, index) => <li key={picture.id}><button type="button" aria-label={t("reference.photo", { number: index + 1 })} aria-pressed={picture === shown} onClick={() => pick(index)}><img src={picture.url} alt="" loading="lazy" /></button></li>)}</ul>}</div>;
}

export function ReviewPage() {
  const { modelId = "" } = useParams(), model = useModel(modelId), models = useModels(), dishes = useDishes();
  return <Loaded of={[model, models, dishes]}>{(item, all, menu) => <Review key={item.id} model={item} all={all} dishes={menu} />}</Loaded>;
}
function Review({ model, all, dishes }: { model: ModelVersion; all: ModelVersion[]; dishes: Dish[] }) {
  const features = useFeatures(), savePoster = useSavePoster(), dish = dishes.find((entry) => entry.id === model.dishId), pictures = usePictures(model, dish), { busy, approve, reject, dialog } = useDecision(dishes, all), { checks } = useChecks(model.id);
  const [again, setAgain] = useState(false), [surface, setSurface] = useState<Surface>("colour"), [found, setFound] = useState<Inspection>(), viewer = useRef<ViewerHandle>(null);
  const versions = all.filter((other) => other.dishId === model.dishId).sort((a, b) => b.revision - a.revision), current = dish?.approvedModelId === model.id, next = all.find((other) => other.review === "in_review" && other.id !== model.id);
  const planned = features.engines.find((engine) => engine.id === model.engine)?.photos, warnings = reviewWarnings(model, dish, planned).filter((name) => !name.endsWith("_check") && name !== "not_checked"), rejected = model.defects ?? [], left = unanswered(checks).length, bad = problems(checks);
  return <>
    <PageHead title={dish?.name ?? t("models.review")} detail={<span className="row">{t("models.version", { revision: model.revision })}{current ? <Badge tone="ok">{t("models.current")}</Badge> : <StatusBadge status={model.review} />}</span>} actions={<>{versions.length > 1 && <LinkButton look="secondary" to={`/studio/models/compare/${model.dishId}?right=${model.id}`}><GitCompareArrows size={18} aria-hidden />{t("models.compare")}</LinkButton>}{model.review !== "in_review" && next && <LinkButton to={`/studio/models/${next.id}`}>{t("models.next")}<ArrowRight size={18} aria-hidden /></LinkButton>}</>} />
    <section className="bench" aria-label={t("review.bench")}><div><h2>{t("compare.photo")}</h2><Reference pictures={pictures} dish={dish} viewer={viewer} /></div><div><h2>{t("review.model")}</h2><ModelViewer ref={viewer} model={model} name={dish?.name ?? ""} tools surface={surface} onInspect={setFound} onPoster={savePoster(model.id)} /></div></section>
    <div className="row between bench-tools"><Sides views={[viewer]} /><SurfacePicker value={surface} onChange={setSurface} /></div>{pictures.length > 0 && <p className="small muted">{t("review.match")}</p>}
    <div className="review"><div className="stack">
      {(model.reviewNote || rejected.length > 0) && <Notice tone="warn"><strong>{t("models.note")}:</strong> <Rejection model={model} /></Notice>}
      <VerificationNotice model={model} />
      {rejected.length > 0 && model.review === "rejected" && <Card className="stack"><h2>{t("reject.advice")}</h2><Advice defects={rejected} /></Card>}
      <Card className="stack"><div><h2>{t("models.check")}</h2><p className="small muted">{t("review.checkLead")}</p></div><CheckRows id={model.id} />
        <div className="decide">{!current && <p className="small" role="status">{bad.length ? t("review.found", { defects: defectNames(bad) }) : left ? t("review.left", { count: left }) : t("review.clear")}</p>}<div className="row">{!current && <Button disabled={busy} onClick={() => approve(model)}><Check size={18} aria-hidden />{t("models.approve")}</Button>}{model.review !== "rejected" && <Button look="secondary" disabled={busy} onClick={() => reject(model)}><X size={18} aria-hidden />{t("models.reject")}</Button>}{(model.review === "rejected" || bad.length > 0) && <Button look="secondary" onClick={() => setAgain(true)}><Camera size={18} aria-hidden />{t("models.recapture")}</Button>}</div></div></Card>
    </div><div className="stack">
      {warnings.length > 0 && <Card className="stack"><h2>{t("review.warnings")}</h2><ul className="advice small">{warnings.map((name) => <li key={name}>{t(`warning.${name}` as TextKey, { taken: model.photoCount, planned: planned ?? 0 })}</li>)}</ul></Card>}
      <SizeStatement model={model} />
      <Card className="stack"><h2>{t("dishModel.history")}</h2><ol className="versions">{versions.map((other) => <li key={other.id}><Link to={`/studio/models/${other.id}`} aria-current={other === model || other.id === model.id ? "page" : undefined}><strong>{t("models.version", { revision: other.revision })}</strong><span className="muted small">{dateTime(other.createdAt)}</span>{dish?.approvedModelId === other.id ? <Badge tone="ok">{t("models.current")}</Badge> : <StatusBadge status={other.review} />}</Link>{(other.reviewNote || Boolean(other.defects?.length)) && <p className="small muted"><Rejection model={other} /></p>}</li>)}</ol></Card>
      <Card className="stack"><h2>{t("models.facts")}</h2><Facts model={model} more={found ? [[t("facts.meshes"), count(found.meshes)], [t("facts.materials"), count(found.materials)], [t("facts.texture"), found.texture ? t("facts.pixels", { count: found.texture }) : t("facts.noTexture")]] : []} />{engineText(model.engine) && <p className="small muted">{engineText(model.engine)!.limits}</p>}</Card>
    </div></div>
    {dialog}{again && <StartCapture open dishId={model.dishId} engine={model.engine} onClose={() => setAgain(false)} />}</>;
}
