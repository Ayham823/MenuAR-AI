import { Aperture, Camera, Plus, RotateCcw, Workflow } from "lucide-react";
import { useState } from "react";
import { useNavigate } from "react-router";
import type { CaptureSession, Id } from "../../contracts/types";
import { Button, Dialog, EmptyState, LinkButton, Loaded, Notice, PageHead, Progress, Select, useAction, useToast } from "../../design";
import { t, type TextKey } from "../../i18n";
import { dateTime } from "../../lib/format";
import { useRefresh, useServices } from "../../services";
import { useDishes, useJobs, useSessions } from "../../services/hooks";
import { StatusBadge, Thumb } from "./shared";

const SCENARIOS = ["smooth", "retakes", "extra", "offline", "sparse"];

export function StartCapture({ open, dishId, onClose }: { open: boolean; dishId?: Id; onClose(): void }) {
  const services = useServices(), refresh = useRefresh(), go = useNavigate(), dishes = useDishes(), { busy, run } = useAction(), [picked, setPicked] = useState(dishId ?? ""), [scenario, setScenario] = useState("smooth");
  const start = () => run(() => services.captureSessions.create({ dishId: picked, scenario }), async (session) => { await refresh(); go(`/capture/${session.id}`); });
  return <Dialog open={open} title={t("sessions.new")} onClose={onClose}>
    {!dishId && <Loaded of={[dishes]}>{(all) => <fieldset><legend className="label" style={{ marginBottom: 8 }}>{t("sessions.choose")}</legend><div className="pick-list">{all.map((dish) => <label key={dish.id} className="pick"><input type="radio" name="dish" checked={picked === dish.id} onChange={() => setPicked(dish.id)} /><Thumb dish={dish} /><strong>{dish.name}</strong></label>)}</div>{!all.length && <Notice tone="warn">{t("menu.emptyDetail")}</Notice>}</fieldset>}</Loaded>}
    {services.kind === "mock" && <Select label={t("sessions.scenario")} hint={t("sessions.scenarioHint")} value={scenario} onChange={(event) => setScenario(event.target.value)}>{SCENARIOS.map((name) => <option key={name} value={name}>{t(`scenario.${name}` as TextKey)}</option>)}</Select>}
    <div className="modal-foot"><Button look="secondary" onClick={onClose}>{t("common.cancel")}</Button><Button busy={busy} disabled={!picked} onClick={start}><Camera size={18} aria-hidden />{t("capture.start")}</Button></div>
  </Dialog>;
}

export function SessionsPage() {
  const sessions = useSessions(), dishes = useDishes(), [starting, setStarting] = useState(false);
  const action = (session: CaptureSession) => session.status === "active" || session.status === "paused" ? <LinkButton to={`/capture/${session.id}`}>{t("sessions.resume")}</LinkButton> : session.jobId ? <LinkButton look="secondary" to="/studio/jobs">{t("sessions.view")}</LinkButton> : session.acceptedCount > 0 ? <LinkButton look="secondary" to={`/capture/${session.id}`}>{t("sessions.build")}</LinkButton> : null;
  return <><PageHead title={t("sessions.title")} actions={<Button onClick={() => setStarting(true)}><Plus size={18} aria-hidden />{t("sessions.new")}</Button>} />
    <Loaded of={[sessions, dishes]}>{(all, menu) => !all.length ? <EmptyState icon={Aperture} title={t("sessions.empty")} detail={t("sessions.emptyDetail")} /> : <ul className="work">{all.map((session) => { const dish = menu.find((item) => item.id === session.dishId); return <li key={session.id} className="card work-item"><Thumb dish={dish} /><div className="stack" style={{ "--gap": "6px" } as React.CSSProperties}><div className="row"><strong>{dish?.name}</strong><StatusBadge status={session.status} /></div><span className="small muted">{t("sessions.photos", { done: session.acceptedCount, total: session.plannedCount })} · {t("sessions.retakes", { count: session.rejectedCount })} · {dateTime(session.createdAt)}</span><Progress value={session.acceptedCount / session.plannedCount} label={t("sessions.photos", { done: session.acceptedCount, total: session.plannedCount })} /></div><div className="row">{action(session)}</div></li>; })}</ul>}</Loaded>
    <StartCapture open={starting} onClose={() => setStarting(false)} /></>;
}

export function JobsPage() {
  const jobs = useJobs(), dishes = useDishes(), services = useServices(), refresh = useRefresh(), toast = useToast(), { busy, run } = useAction(), [again, setAgain] = useState<Id>();
  return <><PageHead title={t("jobs.title")} />{services.kind === "mock" && <div style={{ marginBottom: 16 }}><Notice>{t("jobs.simulated")}</Notice></div>}
    <Loaded of={[jobs, dishes]}>{(all, menu) => !all.length ? <EmptyState icon={Workflow} title={t("jobs.empty")} detail={t("jobs.emptyDetail")} /> : <ul className="work">{all.map((job) => { const dish = menu.find((item) => item.id === job.dishId), moving = job.status === "running" || job.status === "queued"; return <li key={job.id} className="card work-item"><Thumb dish={dish} /><div className="stack" style={{ "--gap": "6px" } as React.CSSProperties}><div className="row"><strong>{dish?.name}</strong><StatusBadge status={job.status} /></div><span className="small muted">{dateTime(job.createdAt)}{job.attempt > 1 && ` · ${t("jobs.attempt", { count: job.attempt })}`}{moving && ` · ${t(`stage.${job.stage}`)}`}</span>{moving && <Progress value={job.progress} label={t(`stage.${job.stage}`)} />}{job.error && <span className="small" style={{ color: "var(--bad)" }}>{t(`jobError.${job.error.code}`)}</span>}</div>
      <div className="row">{moving && <Button look="secondary" disabled={busy} onClick={() => run(() => services.reconstruction.cancel(job.id), async () => { await refresh(); toast(t("jobs.cancelled")); })}>{t("jobs.cancel")}</Button>}{job.status === "failed" && (job.error?.retryable ? <Button disabled={busy} onClick={() => run(() => services.reconstruction.retry(job.id), refresh)}><RotateCcw size={18} aria-hidden />{t("jobs.retry")}</Button> : <Button look="secondary" onClick={() => setAgain(job.dishId)}>{t("jobs.recapture")}</Button>)}{job.modelId && <LinkButton look="secondary" to={`/studio/models/${job.modelId}`}>{t("jobs.review")}</LinkButton>}</div></li>; })}</ul>}</Loaded>
    {again && <StartCapture open dishId={again} onClose={() => setAgain(undefined)} />}</>;
}
