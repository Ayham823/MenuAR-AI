import { Camera, Copy, Download, VideoOff } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useParams } from "react-router";
import type { ModelVersion } from "../../contracts/types";
import { Button, Card, Notice, PageHead, Segmented, Select, TextArea, TextField, errorText, useToast } from "../../design";
import { t, type TextKey } from "../../i18n";
import { readArEnvironment, type ArEnvironment } from "../../lib/ar";
import { megabytes } from "../../lib/format";
import { saveFile } from "../../lib/file";
import { useServices } from "../../services";
import { useAccount } from "../../services/hooks";
import { demoModel } from "../../services/mock/seed";
import { PROBLEM, useCamera } from "../capture/camera";
import { ArLauncher, SizeStatement, useArCapability } from "../viewer/ArLauncher";
import { ModelViewer, type ViewerHandle } from "../viewer/ModelViewer";
import "./device.css";

/** The questions in docs/product-ui/DEVICE-TESTS.md. Only a person holding the phone can answer them. */
export const CAMERA_CHECKS = ["camera", "photo"] as const;
export const CHECKS = ["opens", "table", "stays", "colour", "move", "size", "returns", "denied"] as const;
type Answer = "untried" | "pass" | "fail";
interface Item { id: string; name: string; model: ModelVersion; sample: boolean }

/** Bundled with the app, so AR can be tried before any restaurant has published a dish. */
const SAMPLES: Item[] = (["burger", "pizza"] as const).map((key) => ({ id: `sample-${key}`, sample: true, name: t(`device.sample.${key}`), model: demoModel(key, { id: `sample-${key}`, dishId: "sample", sessionId: null, revision: 1, review: "approved", reviewNote: null, createdAt: "2026-12-29T00:00:00Z", photoCount: 0 }) }));

export function DeviceCheck() {
  const { slug } = useParams(), services = useServices(), account = useAccount();
  const menu = useQuery({ queryKey: ["device-check", slug ?? "own", account.data?.id], enabled: !account.isPending, retry: false, queryFn: async () => { const address = slug ?? (account.data ? (await services.restaurant.get()).slug : services.kind === "mock" ? "copper-fig" : ""); return address ? services.publishing.publicMenu(address).catch(() => null) : null; } });
  const own: Item[] = (menu.data?.dishes ?? []).flatMap((dish) => (dish.model ? [{ id: dish.id, name: dish.name, model: dish.model, sample: false }] : []));
  return <main id="main" className="device-check"><PageHead title={t("device.title")} detail={t("device.lead")} />{menu.isPending ? <p role="status">{t("common.loading")}</p> : <Check key={own.length} items={[...own, ...SAMPLES]} missing={!own.length} />}</main>;
}

/**
 * The product server labels bundled files as plain data, and iPhone AR wants the USDZ type. So a sample's file is
 * read first and handed over with its type. A restaurant's own dish keeps its normal address, as guests get it.
 */
function useTyped(item: Item): ModelVersion | null {
  const [local, setLocal] = useState<{ id: string; url: string | null } | null>(null), usdz = item.model.assets.usdzUrl;
  useEffect(() => {
    if (!item.sample || !usdz) return;
    let url: string | null = null, live = true;
    fetch(usdz).then((answer) => (answer.ok ? answer.arrayBuffer() : Promise.reject(new Error(String(answer.status))))).then((data) => { if (live) { url = URL.createObjectURL(new Blob([data], { type: "model/vnd.usdz+zip" })); setLocal({ id: item.id, url }); } }).catch(() => { if (live) setLocal({ id: item.id, url: usdz }); });
    return () => { live = false; if (url) URL.revokeObjectURL(url); };
  }, [item.id, item.sample, usdz]);
  return useMemo(() => (!item.sample ? item.model : local?.id === item.id ? { ...item.model, assets: { ...item.model.assets, usdzUrl: local.url } } : null), [item, local]);
}

function Ask({ name, value, onChange }: { name: (typeof CHECKS | typeof CAMERA_CHECKS)[number]; value: Answer | undefined; onChange(value: Answer): void }) {
  return <div className="device-row"><p>{t(`device.${name}`)}</p><Segmented label={t(`device.${name}`)} value={value ?? "untried"} onChange={onChange} options={[{ value: "untried", label: t("device.untried") }, { value: "pass", label: t("device.pass") }, { value: "fail", label: t("device.fail") }]} /></div>;
}

interface CameraFacts { state: string; width: number; height: number; front: boolean; photo: { width: number; height: number; bytes: number } | null }
function CameraCheck({ onFacts }: { onFacts(facts: CameraFacts): void }) {
  const [on, setOn] = useState(false), camera = useCamera(on), [shot, setShot] = useState<{ url: string; width: number; height: number; bytes: number } | null>(null), [error, setError] = useState<string>(), problem = on ? PROBLEM[camera.state] : undefined, { state, front, video } = camera;
  useEffect(() => () => { if (shot) URL.revokeObjectURL(shot.url); }, [shot]);
  useEffect(() => { if (on && state !== "asking" && state !== "off") onFacts({ state, front, width: video.current?.videoWidth ?? 0, height: video.current?.videoHeight ?? 0, photo: shot && { width: shot.width, height: shot.height, bytes: shot.bytes } }); }, [on, state, front, video, shot, onFacts]);
  const take = async () => { setError(undefined); try { const blob = await camera.shoot(), picture = await createImageBitmap(blob); setShot({ url: URL.createObjectURL(blob), width: picture.width, height: picture.height, bytes: blob.size }); picture.close(); } catch (failure) { setError(errorText(failure)); } };
  return <><p className="small muted">{t("device.cameraNote")}</p>{on && <div className="device-finder on-night"><video ref={camera.video} muted playsInline aria-label={t("capture.camera")} />{problem && <div className="cover" role="alert"><VideoOff size={26} aria-hidden /><strong>{t(problem[0])}</strong><p className="small">{t(problem[1])}</p></div>}</div>}
    <div className="row">{!on ? <Button onClick={() => setOn(true)}><Camera size={18} aria-hidden />{t("device.cameraStart")}</Button> : <><Button disabled={state !== "live"} onClick={take}><Camera size={18} aria-hidden />{t("device.cameraShoot")}</Button>{camera.canSwitch && <Button look="secondary" onClick={camera.next}>{t("capture.switch")}</Button>}<Button look="secondary" onClick={() => { setOn(false); setShot(null); }}>{t("device.cameraStop")}</Button></>}</div>
    {error && <Notice tone="bad" role="alert">{error}</Notice>}{shot && <figure className="device-shot"><img src={shot.url} alt={t("device.testPhoto")} /><figcaption className="small">{t("device.photoSize", { width: shot.width, height: shot.height, size: megabytes(shot.bytes) })}</figcaption></figure>}</>;
}

function Check({ items, missing }: { items: Item[]; missing: boolean }) {
  const [id, setId] = useState(items[0]!.id), item = items.find((entry) => entry.id === id)!, model = useTyped(item), viewer = useRef<ViewerHandle>(null), capability = useArCapability(item.model), toast = useToast();
  const [environment, setEnvironment] = useState<ArEnvironment>(), [phone, setPhone] = useState(""), [answers, setAnswers] = useState<Partial<Record<string, Answer>>>({}), [notes, setNotes] = useState(""), [status, setStatus] = useState<string | null>(null), [events, setEvents] = useState<{ at: string; dish: string; status: string }[]>([]), [camera, setCamera] = useState<CameraFacts | null>(null);
  useEffect(() => { void readArEnvironment().then(setEnvironment); }, []);
  const heard = useCallback((next: string) => { setStatus(next); setEvents((all) => [...all, { at: new Date().toISOString(), dish: id, status: next }]); }, [id]), clear = useCallback(() => setStatus(null), []), answer = (name: string) => (value: Answer) => setAnswers((now) => ({ ...now, [name]: value }));
  const facts: [string, string][] = [["device.path", capability ? (capability.path ? t(`ar.path.${capability.path}`) : t(`ar.block.${capability.block}` as TextKey)) : "\u2026"], ["device.secure", environment?.secure], ["device.webxr", environment?.immersiveAr], ["device.quicklook", environment?.quickLook]].map(([name, value]) => [t(name as TextKey), typeof value === "string" ? value : t(value ? "common.yes" : "common.no")]);
  const report = () => JSON.stringify({ format: "menuar.device-check.v2", at: new Date().toISOString(), phoneAsTyped: phone.trim(), page: window.location.origin, environment, path: capability?.path ?? null, block: capability?.block ?? null, camera, model: { id: item.model.id, sample: item.sample, provenance: item.model.provenance, scale: item.model.assets.scale, glbBytes: item.model.assets.glbBytes, usdzBytes: item.model.assets.usdzBytes }, events, answers: Object.fromEntries([...CAMERA_CHECKS, ...CHECKS].map((name) => [name, answers[name] ?? "untried"])), notes: notes.trim() }, null, 2);
  const copy = async () => { try { await navigator.clipboard.writeText(report()); toast(t("device.copied")); } catch { toast(t("device.copyFailed"), "bad"); } };
  return <div className="stack" style={{ "--gap": "24px" } as React.CSSProperties}>
    <Card className="stack"><h2>{t("device.about")}</h2><TextField label={t("device.phone")} hint={t("device.phoneHint")} value={phone} onChange={(event) => setPhone(event.target.value)} /><dl className="facts">{facts.map(([name, value]) => <div key={name} style={{ display: "contents" }}><dt>{name}</dt><dd>{value}</dd></div>)}</dl></Card>
    <Card className="stack"><h2>{t("device.cameraTitle")}</h2><CameraCheck onFacts={setCamera} />{CAMERA_CHECKS.map((name) => <Ask key={name} name={name} value={answers[name]} onChange={answer(name)} />)}</Card>
    <Card className="stack"><h2>{t("device.try")}</h2>{missing && <Notice>{t("device.noneDetail")}</Notice>}<Select label={t("device.dish")} value={id} onChange={(event) => { setId(event.target.value); setStatus(null); }}>{items.map((entry) => <option key={entry.id} value={entry.id}>{entry.name}</option>)}</Select>{model ? <><ModelViewer key={id} ref={viewer} model={model} name={item.name} arPath={capability?.path ?? null} onArStatus={heard} /><ArLauncher model={model} viewer={viewer} capability={capability} status={status} onReset={clear} /></> : <p role="status">{t("common.loading")}</p>}<SizeStatement model={item.model} />{CHECKS.map((name) => <Ask key={name} name={name} value={answers[name]} onChange={answer(name)} />)}</Card>
    <Card className="stack"><TextArea label={t("device.notes")} optional maxLength={1000} value={notes} onChange={(event) => setNotes(event.target.value)} /></Card>
    <Notice>{t("device.private")}</Notice><div className="row"><Button disabled={!phone.trim()} onClick={() => saveFile(new Blob([report()], { type: "application/json" }), `device-check-${new Date().toISOString().slice(0, 10)}.json`)}><Download size={18} aria-hidden />{t("device.download")}</Button><Button look="secondary" disabled={!phone.trim()} onClick={copy}><Copy size={18} aria-hidden />{t("device.copy")}</Button></div>
  </div>;
}
