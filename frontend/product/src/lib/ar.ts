/** Which AR path a device can take, and why not when it cannot. */
export type ArPath = "webxr" | "scene-viewer" | "quick-look";
export type ArBlock = "insecure" | "desktop" | "ios_browser" | "no_usdz" | "unsupported";
export interface ArCapability {
  path: ArPath | null;
  block: ArBlock | null;
}
export interface ArEnvironment {
  userAgent: string;
  touchPoints: number;
  secure: boolean;
  /** `relList.supports("ar")` on an anchor: Safari's AR Quick Look signal. */
  quickLook: boolean;
  /** `navigator.xr.isSessionSupported("immersive-ar")`. */
  immersiveAr: boolean;
}

export function chooseAr(env: ArEnvironment, assets: { usdz: boolean }): ArCapability {
  const ios = /iPhone|iPad|iPod/.test(env.userAgent) || (/Macintosh/.test(env.userAgent) && env.touchPoints > 1);
  const android = /Android/.test(env.userAgent);
  if (ios) {
    if (!env.quickLook) return { path: null, block: "ios_browser" };
    return assets.usdz ? { path: "quick-look", block: null } : { path: null, block: "no_usdz" };
  }
  if (android) {
    // WebXR and Scene Viewer both need HTTPS. Scene Viewer downloads the GLB itself.
    if (!env.secure) return { path: null, block: "insecure" };
    if (env.immersiveAr) return { path: "webxr", block: null };
    return /Firefox|OculusBrowser/.test(env.userAgent) ? { path: null, block: "unsupported" } : { path: "scene-viewer", block: null };
  }
  if (env.immersiveAr && env.secure) return { path: "webxr", block: null };
  return { path: null, block: env.touchPoints > 1 ? "unsupported" : "desktop" };
}

export async function readArEnvironment(): Promise<ArEnvironment> {
  const xr = (navigator as Navigator & { xr?: { isSessionSupported(mode: string): Promise<boolean> } }).xr;
  let immersiveAr = false;
  try {
    immersiveAr = (await xr?.isSessionSupported("immersive-ar")) ?? false;
  } catch { /* Blocked by policy: treat as unsupported. */ }
  const anchor = document.createElement("a");
  return { userAgent: navigator.userAgent, touchPoints: navigator.maxTouchPoints, secure: window.isSecureContext, quickLook: Boolean(anchor.relList?.supports?.("ar")), immersiveAr };
}
