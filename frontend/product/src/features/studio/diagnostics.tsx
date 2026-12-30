import { Activity, Download } from "lucide-react";
import { Link, useParams } from "react-router";
import { Badge, Button, Card, EmptyState, LinkButton, Loaded, Notice, PageHead } from "../../design";
import type { BuildDiagnostics } from "../../contracts/types";
import { t, type TextKey } from "../../i18n";
import { byEngine, failures, joinBuilds, type Build } from "../../lib/diagnostics";
import { engineText, engineTitle } from "../../lib/engines";
import { count, dateTime, duration, megabytes } from "../../lib/format";
import { saveFile } from "../../lib/file";
import { verification } from "../../lib/review";
import { useDishes, useJobs, useModels, useSessions } from "../../services/hooks";
import { jobProblem, StatusBadge } from "./shared";

const nameOf = (engine: string | null) => (engine ? engineTitle(engine) : t("diag.noEngine"));
/** What the server said, without photos, names of people or addresses. */
const record = ({ job, session, model, engine, ms }: Build) => ({ job: job.id, attempt: job.attempt, status: job.status, code: job.error?.code ?? null, reason: job.error?.reason ?? null, engine, requestedAt: job.createdAt, finishedAt: job.finishedAt, waitAndBuildMs: ms, photos: session && { accepted: session.acceptedCount, notUsed: session.rejectedCount, planned: session.plannedCount }, measured: job.diagnostics ?? null, check: model?.verification ? { status: model.verification.status, reasons: model.verification.reasons } : null, model: model && { id: model.id, triangles: model.triangles, glbBytes: model.assets.glbBytes, usdzBytes: model.assets.usdzBytes, review: model.review, scale: model.assets.scale } });
const save = (builds: Build[], name: string) => saveFile(new Blob([JSON.stringify({ format: "menuar.build-diagnostics.v1", at: new Date().toISOString(), builds: builds.map(record) }, null, 2)], { type: "application/json" }), `${name}.json`);

/** Only what the server measured. A value it left out is not shown as zero. */
function measured(found: BuildDiagnostics | null | undefined): [string, string][] {
  if (!found) return [];
  const time = (seconds: number) => duration(seconds * 1000), all: [TextKey, number | null, (value: number) => string][] = [
    ["diag.waited", found.waitSeconds, time], ["diag.engineTime", found.engineSeconds, time], ["diag.connected", found.registeredPhotos, (value) => (found.inputPhotos === null ? count(value) : t("overview.coverageDetail", { done: value, total: found.inputPhotos }))],
    ["diag.fit", found.reprojectionErrorPx, (value) => t("diag.pixels", { value: value.toFixed(2) })], ["diag.points", found.sparsePoints, count], ["diag.foodPoints", found.foregroundPoints, count], ["diag.memory", found.peakMemoryBytes, megabytes]];
  return all.flatMap(([key, value, show]): [string, string][] => (value === null || value === undefined ? [] : [[t(key), show(value)]]));
}

function useBuilds() { const jobs = useJobs(), sessions = useSessions(), models = useModels(), dishes = useDishes(); return [jobs, sessions, models, dishes] as const; }

export function DiagnosticsPage() {
  const all = useBuilds();
  return <Loaded of={[...all]}>{(jobs, sessions, models, dishes) => {
    const builds = joinBuilds(jobs, sessions, models, dishes);
    if (!builds.length) return <><PageHead title={t("diag.title")} /><EmptyState icon={Activity} title={t("jobs.empty")} detail={t("jobs.emptyDetail")} /></>;
    const engines = byEngine(builds), reasons = failures(builds), kept = sessions.reduce((sum, item) => sum + item.acceptedCount, 0), refused = sessions.reduce((sum, item) => sum + item.rejectedCount, 0), sum = (key: "finished" | "failed" | "approved") => engines.reduce((total, row) => total + row[key], 0);
    const tiles: [string, string][] = [[t("diag.builds"), count(builds.length)], [t("jobs.filter.done"), count(sum("finished"))], [t("jobs.filter.problems"), count(sum("failed"))], [t("diag.approved"), count(sum("approved"))], [t("diag.photosKept"), t("overview.coverageDetail", { done: kept, total: kept + refused })]];
    return <><PageHead title={t("diag.title")} detail={t("diag.lead")} actions={<Button look="secondary" onClick={() => save(builds, "build-diagnostics")}><Download size={18} aria-hidden />{t("diag.download")}</Button>} />
      <div className="stack" style={{ "--gap": "24px" } as React.CSSProperties}>
        <dl className="tiles">{tiles.map(([label, value]) => <Card key={label} className="tile"><dt className="muted small">{label}</dt><dd style={{ margin: 0 }}><strong className="num">{value}</strong></dd></Card>)}</dl>
        <Card className="no-pad"><div className="cat-title"><h2>{t("diag.byEngine")}</h2></div><div className="scroll-x" tabIndex={0} role="group" aria-label={t("diag.byEngine")}><table className="versus"><thead><tr>{(["models.engine", "diag.builds", "jobs.filter.done", "jobs.filter.problems", "status.cancelled", "diag.approved", "diag.rejected", "diag.typical"] as const).map((key) => <th key={key} scope="col">{t(key)}</th>)}</tr></thead><tbody>{engines.map((row) => <tr key={row.engine ?? ""}><th scope="row">{nameOf(row.engine)}</th>{[row.builds, row.finished, row.failed, row.cancelled, row.approved, row.rejected].map((value, i) => <td key={i} className="num">{value}</td>)}<td className="num">{row.typicalMs === null ? t("diag.none") : duration(row.typicalMs)}</td></tr>)}</tbody></table></div></Card>
        <Notice>{t("diag.meaning")}</Notice>
        <div className="two"><Card><h2>{t("diag.recent")}</h2><ul>{builds.map((build) => <li key={build.job.id}><Link className="task" to={`/studio/jobs/${build.job.id}`}><span className="grow"><strong style={{ display: "block" }}>{build.dish}</strong><span className="small muted">{nameOf(build.engine)} · {dateTime(build.job.createdAt)}</span></span><StatusBadge status={build.job.status} /></Link></li>)}</ul></Card>
          <Card className="stack"><h2>{t("diag.reasons")}</h2>{reasons.length ? <ul className="stack">{reasons.map(({ key, error, count: times }) => <li key={key} className="stack" style={{ "--gap": "4px" } as React.CSSProperties}><span className="row between nowrap"><strong>{jobProblem(error).what}</strong><Badge tone="bad">{t("diag.times", { count: times })}</Badge></span><span className="small muted">{jobProblem(error).fix}</span><code className="small muted">{key}</code></li>)}</ul> : <p className="muted">{t("diag.noFailures")}</p>}</Card></div>
      </div></>;
  }}</Loaded>;
}

export function BuildPage() {
  const { jobId = "" } = useParams(), all = useBuilds();
  return <Loaded of={[...all]}>{(jobs, sessions, models, dishes) => {
    const builds = joinBuilds(jobs, sessions, models, dishes), build = builds.find((item) => item.job.id === jobId);
    if (!build) return <EmptyState level="h1" title={t("diag.gone")} detail={t("diag.goneDetail")} action={<LinkButton to="/studio/jobs/diagnostics">{t("diag.title")}</LinkButton>} />;
    const { job, session, model, engine, ms } = build, attempts = builds.filter((item) => item.job.sessionId === job.sessionId).sort((a, b) => a.job.attempt - b.job.attempt), problem = job.error && jobProblem(job.error), text = engine ? engineText(engine) : undefined, over = job.finishedAt !== null;
    const steps: { label: string; at: string | null; look?: string }[] = [...(session ? [{ label: t("diag.stepCapture"), at: session.createdAt }] : []), { label: t("diag.stepRequested"), at: job.createdAt }, { label: over ? t(`status.${job.status}`) : t("diag.stepOpen"), at: job.finishedAt, look: over ? (job.status === "succeeded" ? "" : "bad") : "wait" }];
    const rows: [string, string][] = [[t("models.engine"), nameOf(engine)], [t("diag.attempt"), String(job.attempt)], [t("diag.time"), ms === null ? t("compare.unknown") : duration(ms)], ...(job.startedAt && job.status !== "succeeded" ? [[t(over ? "diag.stoppedAt" : "diag.now"), t(`stage.${job.stage}`)]] as [string, string][] : []), ...measured(job.diagnostics), ...(session ? [[t("diag.photosUsed"), t("overview.coverageDetail", { done: session.acceptedCount, total: session.plannedCount })], [t("diag.photosRefused"), count(session.rejectedCount)]] as [string, string][] : []), ...(model ? [[t("models.triangles"), count(model.triangles)], [t("models.glb"), megabytes(model.assets.glbBytes)], [t("models.usdz"), model.assets.usdzUrl ? megabytes(model.assets.usdzBytes ?? 0) : t("models.missing")]] as [string, string][] : []), ...(model ? [[t("diag.check"), t(model.verification?.reason === "simulated" ? "verify.simulated" : `verify.${verification(model)}`)]] as [string, string][] : []), ...(job.error ? [[t("diag.code"), job.error.reason ?? job.error.code]] as [string, string][] : [])];
    return <><PageHead title={t("diag.build", { dish: build.dish })} detail={<StatusBadge status={job.status} />} actions={<><Button look="secondary" onClick={() => save(attempts, `build-${job.id.slice(0, 8)}`)}><Download size={18} aria-hidden />{t("diag.download")}</Button>{model && <LinkButton to={`/studio/models/${model.id}`}>{t("jobs.review")}</LinkButton>}</>} />
      <div className="two"><div className="stack">{problem && <Notice tone="bad"><strong>{problem.what}</strong> {problem.fix}</Notice>}{job.status === "succeeded" && <Notice tone="warn">{t("diag.look")}</Notice>}
        <Card className="stack"><h2>{t("diag.timeline")}</h2><ol className="steps">{steps.map((step) => <li key={step.label} className={step.look}><strong>{step.label}</strong><span className="small muted num">{step.at && dateTime(step.at)}</span></li>)}</ol></Card>
        {attempts.length > 1 && <Card className="stack"><h2>{t("diag.attempts")}</h2><ul>{attempts.map((item) => <li key={item.job.id}><Link className="task" to={`/studio/jobs/${item.job.id}`} aria-current={item === build ? "page" : undefined}><span className="grow">{t("jobs.attempt", { count: item.job.attempt })}</span><StatusBadge status={item.job.status} /></Link></li>)}</ul></Card>}</div>
        <div className="stack"><Card className="stack"><h2>{t("diag.facts")}</h2><dl className="facts">{rows.map(([label, value]) => <div key={label} style={{ display: "contents" }}><dt>{label}</dt><dd className="num">{value}</dd></div>)}</dl>{text && <p className="small muted">{text.limits}</p>}</Card><Notice>{t("diag.missing")}</Notice></div></div></>;
  }}</Loaded>;
}
