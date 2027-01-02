import { useQuery } from "@tanstack/react-query";
import { ChevronRight, Trash2 } from "lucide-react";
import { useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router";
import type { EngineOption } from "../../contracts/services";
import type { CaptureSession, Id, ModelVersion } from "../../contracts/types";
import { Button, Checkbox, Confirm, IconButton, LinkButton, Loaded, Notice, useAction, usePageTitle, useToast } from "../../design";
import { t } from "../../i18n";
import { beginCapture, engineFor, returnTo } from "../../lib/direct";
import { canBuild } from "../../lib/engines";
import { dateTime } from "../../lib/format";
import { useAccountChange, useRefresh, useServices } from "../../services";
import { useFeatures, useJob, useModel, useSessions } from "../../services/hooks";
import { ArLauncher, SizeStatement, useArCapability } from "../viewer/ArLauncher";
import { ModelViewer, type ViewerHandle } from "../viewer/ModelViewer";
import { AgreeStart, Intro } from "./intro";
import { giveConsent } from "./photos";
import { keepRecord } from "./recorder";
import "./capture.css";

/** The first screen says everything a person has to know. Nothing is made or saved before they agree. */
export function StartPage() {
  const services = useServices(), state = useQuery({ queryKey: ["direct"], staleTime: 0, queryFn: async () => {
    const known = (await returnTo(services)) !== null; // The server lists its engines only for someone who is signed in.
    return { known, engines: (known && await services.reconstruction.engines?.()) || services.features.engines };
  } });
  usePageTitle(t("direct.title"));
  return <div className="capture on-night"><main id="main"><header className="capture-top"><h1>{t("direct.title")}</h1></header>
    <Loaded of={[state]}>{(now) => <Begin {...now} />}</Loaded></main></div>;
}
function Begin({ known, engines }: { known: boolean; engines: readonly EngineOption[] }) {
  const services = useServices(), change = useAccountChange(), go = useNavigate(), { busy, run } = useAction(), guided = useSearchParams()[0].has("guided"), engine = engineFor(engines, guided), [recording, setRecording] = useState(false);
  const start = () => run(() => beginCapture(services, guided), async (session) => { giveConsent(session.id); if (guided) keepRecord(session.id, recording); await change(); go(`/start/${session.id}`, { state: { agreed: true } }); }, { unavailable: "direct.unavailable", conflict: "direct.full" });
  return <section className="capture-panel"><h2>{t("capture.introTitle")}</h2><Intro walk={engine?.walk} photos={engine?.photos ?? 0} real={services.kind === "http"} guided={guided} />
    {services.simulator && <Notice tone="warn">{t("capture.simulatedNote")}</Notice>}
    {guided && services.captureSessions.experiment && <div className="consent"><Checkbox label={t("record.label")} hint={t("record.detail")} checked={recording} onChange={(event) => setRecording(event.target.checked)} /></div>}
    <AgreeStart walk={engine?.walk} busy={busy} onStart={start} />
    {known && <Earlier />}</section>;
}

const open = (session: CaptureSession) => session.status === "active" || session.status === "paused";
function Earlier() {
  const services = useServices(), sessions = useSessions(), features = useFeatures(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction(), [dropping, setDropping] = useState<Id | null>(null);
  const state = (item: CaptureSession) => t(item.jobId ? "direct.built" : open(item) ? "direct.open" : canBuild(features, item) ? "direct.ready" : "direct.few");
  return <><Loaded of={[sessions]}>{(all) => { const shown = all.filter((item) => item.acceptedCount > 0); return shown.length ? <div className="stack"><h2 className="earlier-title">{t("direct.earlier")}</h2><ul className="earlier">{shown.map((item) => { const when = dateTime(item.createdAt); return <li key={item.id}><Link to={`/start/${item.id}`}><span><strong>{state(item)}</strong><span className="small">{when} · {t("sessions.photos", { done: item.acceptedCount, total: item.plannedCount })}</span></span><ChevronRight size={20} aria-hidden /></Link><IconButton look="night" label={t("direct.delete", { when })} icon={Trash2} onClick={() => setDropping(item.id)} /></li>; })}</ul></div> : null; }}</Loaded>
    <Confirm open={dropping !== null} busy={busy} title={t("sessions.deleteTitle")} detail={t("sessions.deleteDetail")} confirm={t("common.delete")} onClose={() => setDropping(null)} onConfirm={() => run(() => services.captureSessions.remove(dropping!), async () => { setDropping(null); await refresh(); toast(t("sessions.deleted")); }, { conflict: "sessions.busy" })} /></>;
}

/** Starts another capture without asking anything, except to agree to save its photos. */
export function Another({ look = "night", guided }: { look?: "night" | "lime"; guided: boolean }) {
  const services = useServices(), refresh = useRefresh(), go = useNavigate(), { busy, run } = useAction();
  return <Button look={look} busy={busy} onClick={() => run(() => beginCapture(services, guided), async (session) => { await refresh(); go(`/start/${session.id}`); }, { unavailable: "direct.unavailable", conflict: "direct.full" })}>{t("direct.another")}</Button>;
}
export const AllCaptures = () => <LinkButton look="night" to="/start">{t("direct.all")}</LinkButton>;

/** The finished model, for the person who took the photos. */
export function DirectModel({ modelId }: { modelId: Id }) {
  const model = useModel(modelId);
  return <Loaded of={[model]}>{(item) => <Shown model={item} />}</Loaded>;
}
/** The models of this capture from before more photos were added, to look at beside the new one. */
export function EarlierModels({ jobs }: { jobs: Id[] }) {
  const [shown, setShown] = useState<Id | null>(null), job = useJob(shown);
  return <div className="stack"><h3>{t("result.earlier")}</h3><div className="row">{jobs.map((id, i) => <Button key={id} look="night" aria-pressed={shown === id} onClick={() => setShown(shown === id ? null : id)}>{t("result.version", { number: i + 1 })}</Button>)}</div>
    {shown && job.data && (job.data.modelId ? <DirectModel modelId={job.data.modelId} /> : <p className="small">{t("result.versionFailed")}</p>)}</div>;
}
function Shown({ model }: { model: ModelVersion }) {
  const viewer = useRef<ViewerHandle>(null), [status, setStatus] = useState<string | null>(null), able = useArCapability(model);
  // The other AR viewers fetch the file without this browser's sign-in, and the server refuses that.
  const inside = able?.path === "webxr";
  return <div className="direct-model"><ModelViewer ref={viewer} model={model} name={t("direct.dish")} spin arPath={inside ? "webxr" : null} onArStatus={setStatus} />
    {inside ? <ArLauncher model={model} viewer={viewer} capability={able} status={status} onReset={() => setStatus(null)} /> : able && <p className="small">{t("direct.noAr")}</p>}
    <p className="small">{t("jobs.photos", { count: model.photoCount })}. {t("direct.unchecked")}</p><SizeStatement model={model} /></div>;
}
