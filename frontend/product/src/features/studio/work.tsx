import { Activity, Aperture, Camera, CircleAlert, Clock, Plus, RotateCcw, Trash2, Workflow } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate } from "react-router";
import type { CaptureSession, Id, ReconstructionJob } from "../../contracts/types";
import { Badge, Button, Checkbox, Confirm, Dialog, EmptyState, IconButton, LinkButton, Loaded, Notice, PageHead, Progress, Segmented, Select, TextField, useAction, useToast } from "../../design";
import { t, type TextKey } from "../../i18n";
import { canBuild, engineOf, engineText, engineTitle, sessionState } from "../../lib/engines";
import { dateTime, duration } from "../../lib/format";
import { canDraw, readSide } from "../../lib/sizeCard";
import { useRefresh, useServices } from "../../services";
import { useDishes, useEngines, useFeatures, useJobs, useModels, useSessions } from "../../services/hooks";
import { jobProblem, JobProgress, StatusBadge, Thumb } from "./shared";

const SCENARIOS = ["smooth", "retakes", "extra", "offline", "sparse"];
const tight = { "--gap": "6px" } as React.CSSProperties;

export function StartCapture({ open, dishId, engine, onClose }: { open: boolean; dishId?: Id; engine?: string; onClose(): void }) {
  const services = useServices(), { engines } = useFeatures(), { data: states } = useEngines(true), refresh = useRefresh(), go = useNavigate(), dishes = useDishes(), { busy, run } = useAction(), [picked, setPicked] = useState(dishId ?? ""), [scenario, setScenario] = useState("smooth"), [choice, setChoice] = useState(engine), chosen = engines.find((item) => item.id === choice) ?? engines[0], level = chosen?.id, card = chosen?.sizeCard, [placed, setPlaced] = useState(false), [side, setSide] = useState(""), sizeCardMm = card && placed ? readSide(side) : undefined;
  const start = () => run(() => services.captureSessions.create({ dishId: picked, ...(level ? { engine: level } : { scenario }), ...(sizeCardMm ? { sizeCardMm } : {}) }), async (session) => { await refresh(); go(`/capture/${session.id}`); }, { invalid: "card.range" });
  const off = (id: string | undefined) => states?.find((item) => item.id === id)?.available === false;
  return <Dialog open={open} title={t("sessions.new")} onClose={onClose}>
    {!dishId && <Loaded of={[dishes]}>{(all) => <fieldset><legend className="label" style={{ marginBottom: 8 }}>{t("sessions.choose")}</legend><div className="pick-list">{all.map((dish) => <label key={dish.id} className="pick"><input type="radio" name="dish" checked={picked === dish.id} onChange={() => setPicked(dish.id)} /><Thumb dish={dish} /><strong>{dish.name}</strong></label>)}</div>{!all.length && <Notice tone="warn">{t("menu.emptyDetail")}</Notice>}</fieldset>}</Loaded>}
    {engines.length > 0 && <fieldset><legend className="label" style={{ marginBottom: 8 }}>{t("engine.choose")}</legend><div className="pick-list engines">{engines.map((item) => { const text = engineText(item.id); return <label key={item.id} className="pick"><input type="radio" name="engine" disabled={off(item.id)} checked={level === item.id} onChange={() => setChoice(item.id)} /><span className="stack" style={tight}><span className="row between"><strong>{engineTitle(item.id)}</strong><Badge tone={off(item.id) ? "bad" : "plain"}>{off(item.id) ? t("engine.off") : item.walk ? t("engine.walk", { count: item.photos }) : item.minimum === item.photos ? t("engine.exact", { count: item.photos }) : t("engine.range", { minimum: item.minimum, count: item.photos })}</Badge></span><span className="small">{text?.summary}</span><span className="small muted">{text?.limits}</span></span></label>; })}</div></fieldset>}
    {card && <div className="stack" style={tight}><Checkbox label={t("card.placed")} hint={t("card.placedHint")} checked={placed} onChange={(event) => setPlaced(event.target.checked)} />{placed && <TextField label={t("card.side")} hint={t("card.sideHint", { side: card.sideMm })} error={side && sizeCardMm === null ? t("card.range") : undefined} inputMode="decimal" value={side} onChange={(event) => setSide(event.target.value)} />}{canDraw(card.markerId) && <Link className="small" to={`/studio/size-card?engine=${level}`}>{t("card.print")}</Link>}</div>}
    {services.kind === "mock" && <Select label={t("sessions.scenario")} hint={t("sessions.scenarioHint")} value={scenario} onChange={(event) => setScenario(event.target.value)}>{SCENARIOS.map((name) => <option key={name} value={name}>{t(`scenario.${name}` as TextKey)}</option>)}</Select>}
    <div className="modal-foot"><Button look="secondary" onClick={onClose}>{t("common.cancel")}</Button><Button busy={busy} disabled={!picked || off(level) || sizeCardMm === null} onClick={start}><Camera size={18} aria-hidden />{t("capture.start")}</Button></div>
  </Dialog>;
}

export function SessionsPage() {
  const sessions = useSessions(), dishes = useDishes(), models = useModels(), services = useServices(), features = useFeatures(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction(), [starting, setStarting] = useState(false), [dropping, setDropping] = useState<Id | null>(null);
  const live = models.data?.some((model) => model.sessionId === dropping && dishes.data?.some((dish) => dish.approvedModelId === model.id));
  const open = (session: CaptureSession) => session.status === "active" || session.status === "paused";
  const action = (session: CaptureSession) => open(session) ? <LinkButton to={`/capture/${session.id}`}>{t("sessions.resume")}</LinkButton> : session.status === "cancelled" ? null : session.jobId ? <LinkButton look="secondary" to="/studio/jobs">{t("sessions.view")}</LinkButton> : canBuild(features, session) && session.acceptedCount > 0 ? <LinkButton look={sessionState(features, session) === "ready" ? "primary" : "secondary"} to={`/capture/${session.id}`}>{t("sessions.build")}</LinkButton> : null;
  return <><PageHead title={t("sessions.title")} actions={<Button onClick={() => setStarting(true)}><Plus size={18} aria-hidden />{t("sessions.new")}</Button>} />
    <Loaded of={[sessions, dishes]}>{(all, menu) => !all.length ? <EmptyState icon={Aperture} title={t("sessions.empty")} detail={t("sessions.emptyDetail")} /> : <ul className="work">{all.map((session) => { const dish = menu.find((item) => item.id === session.dishId), photos = t("sessions.photos", { done: session.acceptedCount, total: session.plannedCount }); return <li key={session.id} className="card work-item"><Thumb dish={dish} /><div className="stack" style={tight}><div className="row"><strong>{dish?.name}</strong><StatusBadge status={session.jobId && session.status === "incomplete" ? "completed" : sessionState(features, session)} />{engineOf(features, session) && <span className="small muted">{engineTitle(session.scenario)}</span>}</div><span className="small muted">{photos} · {t("sessions.retakes", { count: session.rejectedCount })} · {dateTime(session.createdAt)}</span><Progress value={session.acceptedCount / session.plannedCount} label={photos} /></div><div className="row">{action(session)}<IconButton label={t("sessions.delete", { dish: dish?.name ?? "" })} icon={Trash2} onClick={() => setDropping(session.id)} /></div></li>; })}</ul>}</Loaded>
    {starting && <StartCapture open onClose={() => setStarting(false)} />}
    <Confirm open={dropping !== null} busy={busy} title={t("sessions.deleteTitle")} detail={`${t("sessions.deleteDetail")}${live ? ` ${t("sessions.deleteLive")}` : ""}`} confirm={t("common.delete")} onClose={() => setDropping(null)} onConfirm={() => run(() => services.captureSessions.remove(dropping!), async () => { setDropping(null); await refresh(); toast(t("sessions.deleted")); }, { conflict: "sessions.busy" })} /></>;
}

const moving = (job: ReconstructionJob) => job.status === "queued" || job.status === "running";
const FILTERS = { all: () => true, active: moving, problems: (job: ReconstructionJob) => job.status === "failed", done: (job: ReconstructionJob) => job.status === "succeeded" } as const;

export function JobsPage() {
  const jobs = useJobs(), dishes = useDishes(), sessions = useSessions(), services = useServices(), features = useFeatures(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction(), [again, setAgain] = useState<{ dishId: Id; engine?: string }>(), [stopping, setStopping] = useState<Id | null>(null), [filter, setFilter] = useState<keyof typeof FILTERS>("all");
  return <><PageHead title={t("jobs.title")} detail={services.kind === "http" ? t("jobs.oneByOne") : undefined} actions={jobs.data?.length ? <LinkButton look="secondary" to="/studio/jobs/diagnostics"><Activity size={18} aria-hidden />{t("diag.title")}</LinkButton> : undefined} />{services.kind === "mock" && <div style={{ marginBottom: 16 }}><Notice>{t("jobs.simulated")}</Notice></div>}
    <Loaded of={[jobs, dishes, sessions]}>{(all, menu, captures) => {
      if (!all.length) return <EmptyState icon={Workflow} title={t("jobs.empty")} detail={t("jobs.emptyDetail")} action={<LinkButton to="/studio/capture">{t("nav.capture")}</LinkButton>} />;
      const shown = all.filter(FILTERS[filter]);
      return <div className="stack"><div className="scroll-x"><Segmented label={t("jobs.filter")} value={filter} onChange={setFilter} options={(Object.keys(FILTERS) as (keyof typeof FILTERS)[]).map((name) => ({ value: name, label: `${t(`jobs.filter.${name}`)} (${all.filter(FILTERS[name]).length})` }))} /></div>
        {!shown.length && <p className="muted">{t("jobs.noneHere")}</p>}
        <ul className="work">{shown.map((job) => {
          const dish = menu.find((item) => item.id === job.dishId), session = captures.find((item) => item.id === job.sessionId), engine = session && engineOf(features, session), latest = session?.jobId === job.id, code = job.error?.code, problem = job.error && jobProblem(job.error);
          const retry = <Button look={code === "photos_not_linked" ? "secondary" : "primary"} disabled={busy} onClick={() => run(() => services.reconstruction.retry(job.id), refresh)}><RotateCcw size={18} aria-hidden />{t("jobs.retry")}</Button>;
          const recapture = <Button look={code === "photos_not_linked" ? "primary" : "secondary"} onClick={() => setAgain({ dishId: job.dishId, ...(engine ? { engine: engine.id } : {}) })}><Camera size={18} aria-hidden />{t("jobs.recapture")}</Button>;
          return <li key={job.id} className="card work-item"><Thumb dish={dish} /><div className="stack" style={tight}>
            <div className="row"><Link to={`/studio/jobs/${job.id}`}><strong>{dish?.name}</strong></Link><StatusBadge status={job.status} />{job.attempt > 1 && <span className="small muted">{t("jobs.attempt", { count: job.attempt })}</span>}</div>
            <span className="small muted">{[engine && engineTitle(engine.id), session && t("jobs.photos", { count: session.acceptedCount }), dateTime(job.createdAt)].filter(Boolean).join(" · ")}{job.finishedAt && <> · <Clock size={13} aria-hidden style={{ verticalAlign: "-2px" }} /> {duration(Date.parse(job.finishedAt) - Date.parse(job.createdAt))}</>}</span>
            {moving(job) && <JobProgress job={job} engine={engine?.id} />}
            {problem && <div className="job-error small"><CircleAlert size={18} aria-hidden /><div><strong>{problem.what}</strong><p>{latest ? problem.fix : t("jobs.replaced")}</p></div></div>}</div>
            <div className="row">{moving(job) && <Button look="secondary" disabled={busy} onClick={() => setStopping(job.id)}>{t("jobs.cancel")}</Button>}{latest && job.status === "failed" && <>{job.error?.retryable && retry}{recapture}</>}{latest && job.status === "cancelled" && <>{retry}{recapture}</>}{job.modelId && <LinkButton look="secondary" to={`/studio/models/${job.modelId}`}>{t("jobs.review")}</LinkButton>}</div></li>;
        })}</ul></div>;
    }}</Loaded>
    <Confirm open={stopping !== null} busy={busy} title={t("jobs.cancelTitle")} detail={t("jobs.cancelDetail")} confirm={t("jobs.cancelConfirm")} cancel={t("jobs.keep")} onClose={() => setStopping(null)} onConfirm={() => run(() => services.reconstruction.cancel(stopping!), async () => { setStopping(null); await refresh(); toast(t("jobs.cancelled")); }, { conflict: "jobs.tooLate" })} />
    {again && <StartCapture open {...again} onClose={() => setAgain(undefined)} />}</>;
}
