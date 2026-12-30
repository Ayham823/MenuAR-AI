import { Box, ShieldCheck, Smartphone } from "lucide-react";
import { useCallback, useEffect, useState, type RefObject } from "react";
import type { ModelVersion } from "../../contracts/types";
import { Button, Dialog, Notice } from "../../design";
import { t, type TextKey } from "../../i18n";
import { chooseAr, readArEnvironment, type ArCapability } from "../../lib/ar";
import { trustedSize } from "../../lib/rules";
import type { ViewerHandle } from "./ModelViewer";

export function useArCapability(model: ModelVersion | null): ArCapability | null {
  const [capability, setCapability] = useState<ArCapability | null>(null), usdz = Boolean(model?.assets.usdzUrl);
  useEffect(() => {
    let live = true;
    void readArEnvironment().then((environment) => { if (live) setCapability(chooseAr(environment, { usdz })); });
    return () => { live = false; };
  }, [usdz]);
  return capability;
}

/** Launch button, placement steps, size statement and recovery for the AR paths. */
export function ArLauncher({ model, viewer, capability, status, onReset }: { model: ModelVersion; viewer: RefObject<ViewerHandle | null>; capability: ArCapability | null; status: string | null; onReset(): void }) {
  const [open, setOpen] = useState(false), [failed, setFailed] = useState(false);
  useEffect(() => { if (status === "failed") { setFailed(true); setOpen(true); } }, [status]);
  const launch = useCallback(async () => {
    const element = viewer.current?.element;
    setFailed(false);
    onReset();
    try {
      if (!element?.loaded || !element.canActivateAR) throw new Error("AR is not ready");
      await element.activateAR(); // Must run inside the tap: WebXR needs a user gesture.
      setOpen(false);
    } catch {
      setFailed(true);
    }
  }, [viewer, onReset]);

  if (!capability) return null;
  if (!capability.path) return <Notice><strong>{t("ar.none")}.</strong> {t(`ar.block.${capability.block}` as TextKey)}</Notice>;
  const sized = trustedSize(model) !== null;
  return <>
    <Button className="block" onClick={() => { setFailed(false); setOpen(true); }}><Box size={20} aria-hidden />{t("ar.launch")}</Button>
    <Dialog open={open} kind="sheet" title={failed ? t("ar.failed") : t("ar.title")} onClose={() => setOpen(false)}>
      {failed ? <Notice tone="warn" role="alert">{t("ar.failedDetail")}</Notice> : <>
        <ol className="ar-steps"><li>{t("ar.step1")}</li><li>{t("ar.step2")}</li><li>{t("ar.step3")}</li></ol>
        <Notice tone={sized ? "ok" : "warn"}>{t(sized ? "ar.trueSize" : "ar.previewSize")}</Notice>
        <p className="small muted row nowrap"><ShieldCheck size={18} aria-hidden />{t("ar.camera")}</p>
      </>}
      <div className="modal-foot"><Button look="secondary" onClick={() => setOpen(false)}>{t("ar.stay")}</Button><Button onClick={launch}><Smartphone size={18} aria-hidden />{failed ? t("common.retry") : t("ar.open")}</Button></div>
    </Dialog>
  </>;
}

/** States what is known about the size, and nothing more. */
export function SizeStatement({ model }: { model: ModelVersion }) {
  const size = trustedSize(model);
  if (size) {
    const [length, width, height] = size.map((side) => (side * 100).toFixed(1)) as [string, string, string];
    return <Notice tone="ok"><strong>{t("size.verified")}.</strong> {t("size.verifiedDetail", { length, width, height, reference: model.measurement.reference! })}</Notice>;
  }
  const kind = model.measurement.status === "estimated" ? "estimated" : "preview";
  return <Notice tone="warn"><strong>{t(`size.${kind}`)}.</strong> {t(`size.${kind}Detail`)}</Notice>;
}
