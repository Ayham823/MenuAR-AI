import { Box, Camera, CheckCircle2, ChevronRight, Eye, Plus, QrCode, RotateCcw, ShieldAlert, type LucideIcon } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router";
import { Button, Card, LinkButton, Loaded, PageHead } from "../../design";
import { t } from "../../i18n";
import { sessionState } from "../../lib/engines";
import { dateTime } from "../../lib/format";
import { useServices } from "../../services";
import { useDishes, useJobs, useModels, usePublication, useRestaurant, useSessions } from "../../services/hooks";
import { jobProblem, StatusBadge, Thumb } from "./shared";

export function Overview() {
  const restaurant = useRestaurant(), dishes = useDishes(), jobs = useJobs(), models = useModels(), sessions = useSessions(), publication = usePublication(), { features } = useServices(), [every, setEvery] = useState(false), soldOut = dishes.data?.filter((dish) => dish.published && !dish.available).length ?? 0;
  return <><PageHead title={t("overview.title")} detail={restaurant.data?.branding.tagline} />
    <Loaded of={[restaurant, dishes, jobs, models, sessions, publication]}>{(place, all, work, versions, captures, live) => {
      const dishOf = (id: string) => all.find((dish) => dish.id === id), name = (id: string) => dishOf(id)?.name ?? "";
      const tasks: { icon: LucideIcon; to: string; title: string; detail: string }[] = [];
      if (!all.length) tasks.push({ icon: Plus, to: "/studio/dishes/new", title: t("overview.addFirst"), detail: t("overview.addFirstDetail") });
      for (const model of versions) if (model.review === "in_review") tasks.push({ icon: Box, to: `/studio/models/${model.id}`, title: t("overview.review", { dish: name(model.dishId) }), detail: t("overview.reviewDetail") });
      for (const session of captures) if (session.status === "paused" || session.status === "active") tasks.push({ icon: Camera, to: `/capture/${session.id}`, title: t("overview.resume", { dish: name(session.dishId) }), detail: t("overview.resumeDetail", { done: session.acceptedCount, total: session.plannedCount }) });
      for (const session of captures) if (!session.jobId && sessionState(features, session) === "ready") tasks.push({ icon: Box, to: `/capture/${session.id}`, title: t("overview.build", { dish: name(session.dishId) }), detail: t("overview.buildDetail", { count: session.acceptedCount }) });
      for (const dish of all) {
        const latest = work.find((job) => job.dishId === dish.id);
        if (latest?.status === "failed") tasks.push({ icon: RotateCcw, to: `/studio/jobs/${latest.id}`, title: t("overview.failed", { dish: dish.name }), detail: latest.error ? jobProblem(latest.error).what : t("overview.failedDetail") });
        if (!dish.allergensConfirmed) tasks.push({ icon: ShieldAlert, to: `/studio/dishes/${dish.id}`, title: t("overview.allergens", { dish: dish.name }), detail: t("overview.allergensDetail") });
        else if (!dish.published && dish.approvedModelId && dish.priceMinor > 0) tasks.push({ icon: Eye, to: `/studio/dishes/${dish.id}`, title: t("overview.show", { dish: dish.name }), detail: t("overview.showDetail") });
      }
      if (all.length && !live.published) tasks.push({ icon: QrCode, to: "/studio/publish", title: t("overview.publishNow"), detail: t("overview.publishNowDetail") });
      const done = all.filter((dish) => dish.approvedModelId).length, share = all.length ? done / all.length : 0, turn = 2 * Math.PI * 40;
      return <div className="stack" style={{ "--gap": "24px" } as React.CSSProperties}>
        <section className="live-panel on-night"><div><h2><i className={`live-dot ${live.published ? "" : "off"}`} />{t(live.published ? "overview.live" : "overview.offline")}</h2><p>{t("overview.liveDetail", { count: live.published ? live.liveDishCount : 0 })}{soldOut > 0 && <> <Link to="/studio/menu?status=soldout">{t("overview.soldOut", { count: soldOut })}</Link></>}</p><div className="row"><LinkButton look="lime" to="/studio/publish"><QrCode size={18} aria-hidden />{t("nav.publish")}</LinkButton><LinkButton look="night" to="/studio/preview">{t("nav.preview")}</LinkButton></div></div>{place.branding.coverImageUrl && <img src={place.branding.coverImageUrl} alt="" />}</section>
        <div className="two">
          <Card><h2>{t("overview.next")}</h2>{tasks.length ? <ul>{tasks.slice(0, every ? undefined : 6).map(({ icon: Icon, ...task }) => <li key={task.to + task.title}><Link className="task" to={task.to}><Icon size={22} aria-hidden /><span><strong>{task.title}</strong><span className="muted small" style={{ display: "block" }}>{task.detail}</span></span><ChevronRight size={20} aria-hidden /></Link></li>)}{tasks.length > 6 && <li style={{ paddingTop: 10 }}><Button look="quiet" aria-expanded={every} onClick={() => setEvery(!every)}>{t(every ? "overview.fewer" : "overview.more", { count: tasks.length - 6 })}</Button></li>}</ul> : <p className="muted row" style={{ paddingTop: 16 }}><CheckCircle2 size={20} aria-hidden />{t("overview.nextEmpty")}</p>}</Card>
          <div className="stack">
            <Card className="ringstat"><svg viewBox="0 0 96 96" width="96" height="96" aria-hidden><circle cx="48" cy="48" r="40" fill="none" stroke="var(--sunken)" strokeWidth="11" /><circle cx="48" cy="48" r="40" fill="none" stroke="var(--brand)" strokeWidth="11" strokeDasharray={`${share * turn} ${turn}`} /></svg><div><strong style={{ fontSize: "var(--t-xl)" }} className="num">{t("overview.coverageDetail", { done, total: all.length })}</strong><p className="muted">{t("overview.coverage")}</p></div></Card>
            <Card><h2 style={{ fontSize: "var(--t-lg)" }}>{t("overview.recent")}</h2><ul>{work.slice(0, 4).map((job) => <li key={job.id} className="task"><Thumb dish={dishOf(job.dishId)} /><span className="grow"><strong className="truncate" style={{ display: "block" }}>{name(job.dishId)}</strong><span className="small muted">{dateTime(job.createdAt)}</span></span><StatusBadge status={job.status} /></li>)}</ul>{!work.length && <p className="muted" style={{ paddingTop: 12 }}>{t("jobs.empty")}</p>}</Card>
          </div>
        </div>
      </div>;
    }}</Loaded></>;
}
