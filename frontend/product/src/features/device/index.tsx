import { Copy, Download } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { useParams } from "react-router";
import type { PublicMenu } from "../../contracts/types";
import { Button, Card, EmptyState, Loaded, Notice, PageHead, Segmented, Select, TextArea, TextField, useToast } from "../../design";
import { t, type TextKey } from "../../i18n";
import { readArEnvironment, type ArEnvironment } from "../../lib/ar";
import { saveFile } from "../../lib/qr";
import { usePublicMenu } from "../../services/hooks";
import { ArLauncher, SizeStatement, useArCapability } from "../viewer/ArLauncher";
import { ModelViewer, type ViewerHandle } from "../viewer/ModelViewer";
import "./device.css";

/** The questions in docs/product-ui/DEVICE-TESTS.md. Only a person holding the phone can answer them. */
export const CHECKS = ["opens", "table", "stays", "colour", "move", "size", "returns", "denied"] as const;
type Answer = "untried" | "pass" | "fail";

export function DeviceCheck() {
  const { slug = "copper-fig" } = useParams(), menu = usePublicMenu(slug);
  return <main id="main" className="device-check"><PageHead title={t("device.title")} detail={t("device.lead")} /><Loaded of={[menu]}>{(data) => data.dishes.some((dish) => dish.model) ? <Check menu={data} /> : <EmptyState title={t("device.none")} detail={t("device.noneDetail")} />}</Loaded></main>;
}
function Check({ menu }: { menu: PublicMenu }) {
  const dishes = menu.dishes.filter((dish) => dish.model), [id, setId] = useState(dishes[0]!.id), dish = dishes.find((item) => item.id === id) ?? dishes[0]!, model = dish.model!, viewer = useRef<ViewerHandle>(null), capability = useArCapability(model), toast = useToast();
  const [environment, setEnvironment] = useState<ArEnvironment>(), [phone, setPhone] = useState(""), [answers, setAnswers] = useState<Partial<Record<string, Answer>>>({}), [notes, setNotes] = useState(""), [status, setStatus] = useState<string | null>(null), [events, setEvents] = useState<{ at: string; status: string }[]>([]);
  useEffect(() => { void readArEnvironment().then(setEnvironment); }, []);
  const heard = useCallback((next: string) => { setStatus(next); setEvents((all) => [...all, { at: new Date().toISOString(), status: next }]); }, []), clear = useCallback(() => setStatus(null), []);
  const facts: [string, string][] = [["device.path", capability ? (capability.path ? t(`ar.path.${capability.path}`) : t(`ar.block.${capability.block}` as TextKey)) : "…"], ["device.secure", environment?.secure], ["device.webxr", environment?.immersiveAr], ["device.quicklook", environment?.quickLook]].map(([name, value]) => [t(name as TextKey), typeof value === "string" ? value : t(value ? "common.yes" : "common.no")]);
  const report = () => JSON.stringify({ format: "menuar.device-check.v1", at: new Date().toISOString(), phoneAsTyped: phone.trim(), page: window.location.origin, environment, path: capability?.path ?? null, block: capability?.block ?? null, model: { id: model.id, provenance: model.provenance, scale: model.assets.scale, glbBytes: model.assets.glbBytes, usdzBytes: model.assets.usdzBytes }, events, answers: Object.fromEntries(CHECKS.map((name) => [name, answers[name] ?? "untried"])), notes: notes.trim() }, null, 2);
  const copy = async () => { try { await navigator.clipboard.writeText(report()); toast(t("device.copied")); } catch { toast(t("device.copyFailed"), "bad"); } };
  return <div className="stack" style={{ "--gap": "24px" } as React.CSSProperties}>
    <Card className="stack"><h2>{t("device.about")}</h2><TextField label={t("device.phone")} hint={t("device.phoneHint")} value={phone} onChange={(event) => setPhone(event.target.value)} /><dl className="facts">{facts.map(([name, value]) => <div key={name} style={{ display: "contents" }}><dt>{name}</dt><dd>{value}</dd></div>)}</dl></Card>
    <Card className="stack"><h2>{t("device.try")}</h2><Select label={t("device.dish")} value={dish.id} onChange={(event) => setId(event.target.value)}>{dishes.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</Select><ModelViewer key={model.id} ref={viewer} model={model} name={dish.name} arPath={capability?.path ?? null} onArStatus={heard} /><ArLauncher model={model} viewer={viewer} capability={capability} status={status} onReset={clear} /><SizeStatement model={model} /></Card>
    <Card className="stack"><h2>{t("device.checks")}</h2>{CHECKS.map((name) => <div key={name} className="device-row"><p>{t(`device.${name}`)}</p><Segmented label={t(`device.${name}`)} value={answers[name] ?? "untried"} onChange={(value: Answer) => setAnswers((now) => ({ ...now, [name]: value }))} options={[{ value: "untried", label: t("device.untried") }, { value: "pass", label: t("device.pass") }, { value: "fail", label: t("device.fail") }]} /></div>)}<TextArea label={t("device.notes")} optional maxLength={1000} value={notes} onChange={(event) => setNotes(event.target.value)} /></Card>
    <Notice>{t("device.private")}</Notice><div className="row"><Button disabled={!phone.trim()} onClick={() => saveFile(new Blob([report()], { type: "application/json" }), `device-check-${new Date().toISOString().slice(0, 10)}.json`)}><Download size={18} aria-hidden />{t("device.download")}</Button><Button look="secondary" disabled={!phone.trim()} onClick={copy}><Copy size={18} aria-hidden />{t("device.copy")}</Button></div>
  </div>;
}
