import { useQuery } from "@tanstack/react-query";
import { FlaskConical } from "lucide-react";
import { useState } from "react";
import { ServiceError } from "../../contracts/services";
import type { ResearchExperiment, ResearchResults, ResearchScore } from "../../contracts/types";
import { Badge, Card, EmptyState, ErrorState, Notice, PageHead, Segmented, Select, Skeletons } from "../../design";
import { t } from "../../i18n";
import { dateTime } from "../../lib/format";
import { useServices } from "../../services";
import "./research.css";

const W = 240, H = 132, PAD = { left: 26, right: 8, top: 8, bottom: 20 }, ALL = "";

/** Results of the E06 comparison, exactly as its own file states them. Only for the owner, and only on a server that was started for it. */
export function ResearchPage() {
  const { research } = useServices(), results = useQuery({ queryKey: ["research"], enabled: Boolean(research), queryFn: () => research!.e06() });
  const off = !research || (results.error instanceof ServiceError && results.error.code === "not_found");
  return <><PageHead title={t("research.title")} detail={t("research.lead")} actions={<Badge tone="warn">{t("research.badge")}</Badge>} />
    {off ? <EmptyState icon={FlaskConical} title={t("research.off")} detail={t(results.error instanceof ServiceError && results.error.reason === "no_data" ? "research.noData" : "research.offDetail")} />
      : results.error ? <ErrorState error={results.error} onRetry={() => void results.refetch()} />
        : !results.data ? <Skeletons />
          : results.data.format !== "menuar.e06-dashboard.v1" ? <Notice tone="bad" role="alert">{t("research.format", { format: String(results.data.format) })}</Notice>
            : <Results data={results.data} />}</>;
}

function Results({ data }: { data: ResearchResults }) {
  return <div className="stack" style={{ "--gap": "24px" } as React.CSSProperties}>
    {data.experiment ? <Experiment run={data.experiment} /> : <EmptyState title={t("research.noExperiment")} detail={t("research.noExperimentDetail")} />}
    <Captures list={data.captures} />
    <p className="small muted">{t("research.source", { date: dateTime(data.created), pin: data.pin.slice(0, 7) })}</p>
  </div>;
}

function Experiment({ run }: { run: ResearchExperiment }) {
  const [score, setScore] = useState<ResearchScore>("unseen"), [clip, setClip] = useState(ALL), [at, setAt] = useState(run.counts.length - 1), [near, setNear] = useState<number | null>(null);
  const clips = Object.keys(run.ceiling), rows = Object.entries(run.methods).map(([id, method]) => ({ id, label: method.label, values: clip ? method[score].clips[clip]! : method[score].mean, single: Object.values(method[score].clips) }));
  const shown = near ?? at, most = score === "unseen" && clip ? run.ceiling[clip] : undefined;
  return <section className="stack" aria-labelledby="experiment"><div><h2 id="experiment">{run.name}</h2><p className="muted">{t("research.data", { data: run.dataClass, clips: run.clips, starts: run.starts })}</p></div>
    <div className="row wrap research-pick"><Segmented label={t("research.score")} value={score} onChange={setScore} options={[{ value: "unseen", label: t("research.unseen") }, { value: "volume", label: t("research.volume") }]} />
      <div className="row nowrap"><span className="small muted" aria-hidden>{t("research.photos")}</span><Segmented label={t("research.photos")} value={String(at)} onChange={(value) => setAt(Number(value))} options={run.counts.map((count, index) => ({ value: String(index), label: String(count) }))} /></div>
      <Select label={t("research.clip")} value={clip} onChange={(event) => setClip(event.target.value)}><option value={ALL}>{t("research.average", { count: run.clips })}</option>{clips.map((name) => <option key={name}>{name}</option>)}</Select></div>
    <p className="small muted">{run.scores[score]}. {t("research.read")}</p>
    <ul className="panels" onPointerLeave={() => setNear(null)}>{rows.map((row) => <li key={row.id}><Card className="panel"><h3>{row.label}</h3><p><strong className="num">{row.values[shown]!.toFixed(3)}</strong> <span className="small muted">{t("research.at", { count: run.counts[shown]! })}</span></p><Lines counts={run.counts} rows={rows.map((other) => other.values)} own={row.values} at={shown} most={most} onNear={setNear} /></Card></li>)}</ul>
    <Card className="stack"><h3>{t("research.limits")}</h3><ul className="advice">{run.limits.map((limit) => <li key={limit}>{limit}</li>)}</ul><p className="small muted">{t("research.careful", { count: run.clips })}</p></Card>
    <Card className="no-pad"><div className="cat-title"><h3>{t("research.table")}</h3></div><div className="scroll-x" tabIndex={0} role="group" aria-label={t("research.table")}><table className="versus research-table"><thead><tr><th scope="col">{t("research.method")}</th>{run.counts.map((count) => <th key={count} scope="col">{t("research.countOf", { count })}</th>)}</tr></thead>
      <tbody>{rows.map((row) => <tr key={row.id}><th scope="row">{row.label}</th>{row.values.map((value, index) => { const each = row.single.map((values) => values[index]!); return <td key={index} className="num">{value.toFixed(3)}{!clip && <span className="small muted" style={{ display: "block", whiteSpace: "nowrap" }}>{t("research.range", { low: Math.min(...each).toFixed(2), high: Math.max(...each).toFixed(2) })}</span>}</td>; })}</tr>)}</tbody></table></div>{!clip && <p className="small muted research-note">{t("research.rangeNote")}</p>}</Card>
  </section>;
}

/** One method in colour, the others behind it in grey. The number above the chart is the point on the upright line. */
function Lines({ counts, rows, own, at, most, onNear }: { counts: number[]; rows: number[][]; own: number[]; at: number; most: number | undefined; onNear(index: number): void }) {
  const first = counts[0]!, span = counts.at(-1)! - first || 1, x = (index: number) => PAD.left + ((counts[index]! - first) / span) * (W - PAD.left - PAD.right), y = (value: number) => PAD.top + (1 - value) * (H - PAD.top - PAD.bottom);
  const line = (values: number[]) => values.map((value, index) => `${index ? "L" : "M"}${x(index).toFixed(1)} ${y(value).toFixed(1)}`).join("");
  const near = (event: React.PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect(), place = ((event.clientX - box.left) / box.width) * W;
    onNear(counts.reduce((best, _, index) => (Math.abs(x(index) - place) < Math.abs(x(best) - place) ? index : best), 0));
  };
  return <svg className="lines" viewBox={`0 0 ${W} ${H}`} aria-hidden onPointerMove={near} onPointerDown={near}>
    {[0, .5, 1].map((value) => <g key={value}><line className="grid" x1={PAD.left} x2={W - PAD.right} y1={y(value)} y2={y(value)} /><text x={PAD.left - 5} y={y(value) + 3.5} textAnchor="end">{value}</text></g>)}
    {counts.map((count, index) => <text key={count} x={x(index)} y={H - 5} textAnchor="middle">{count}</text>)}
    <line className="cross" x1={x(at)} x2={x(at)} y1={PAD.top} y2={H - PAD.bottom} />
    {rows.map((values, index) => values !== own && <path key={index} className="other" d={line(values)} />)}
    {most !== undefined && <><line className="most" x1={PAD.left} x2={W - PAD.right} y1={y(most)} y2={y(most)} /><text x={W - PAD.right - 6} y={y(0) - 5} textAnchor="end">{t("research.most", { value: most.toFixed(3) })}</text></>}
    <path className="own" d={line(own)} /><circle className="own" cx={x(at)} cy={y(own[at]!)} r={4.5} />
  </svg>;
}

/** What the methods would have advised in real captures. There is no score here, because nobody followed the advice. */
function Captures({ list }: { list: ResearchResults["captures"] }) {
  const methods = [...new Set(list.flatMap((item) => Object.keys(item.nextPhotoApartDegMedian)))];
  return <section className="stack" aria-labelledby="captures"><div><h2 id="captures">{t("research.captures")}</h2><p className="muted">{t("research.capturesDetail")}</p></div>
    {list.length ? <Card className="no-pad"><div className="scroll-x" tabIndex={0} role="group" aria-label={t("research.captures")}><table className="versus research-table"><thead><tr><th scope="col">{t("research.capture")}</th><th scope="col">{t("research.photos")}</th><th scope="col">{t("research.placed")}</th>{methods.map((method) => <th key={method} scope="col">{method}</th>)}</tr></thead>
      <tbody>{list.map((item) => <tr key={item.id}><th scope="row"><code>{item.id}</code></th><td className="num">{item.photos.length}</td><td className="num">{item.photos.filter((photo) => photo.knowledge !== "unknown").length}</td>{methods.map((method) => { const apart = item.nextPhotoApartDegMedian[method]; return <td key={method} className="num">{apart === undefined ? t("diag.none") : `${apart.toFixed(0)}°`}</td>; })}</tr>)}</tbody></table></div></Card>
      : <Card><p>{t("research.noCaptures")}</p></Card>}</section>;
}
