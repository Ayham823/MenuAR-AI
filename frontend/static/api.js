/** Stage 07 version 1 projection adapter. Canonical bearer credentials stay server-side. */
const base = "/api/v1/workspace";
const id = /^[a-f0-9]{32}$/;
const revision = /^[1-9][0-9]{0,18}$/;
const capture = ["open", "closed"];
const processing = ["capture_only", "awaiting_capture", "incomplete", "complete"];
const changeKey = "menuar-workspace-change";
const channel = typeof BroadcastChannel === "function" ? new BroadcastChannel(changeKey) : null;

/** @typedef {{kind:"session",id:string,label:string,status:string,processing_status:string}} Session */
/** @typedef {Session | {kind:"model",id:string,model_key:string,model_revision:string} | {kind:"configuration",id:string,profile_id:string,revision:string} | {kind:"job",id:string,session_id:string,model_id:string,config_id:string} | {kind:"result",id:string,session_id:string,revision:string,evidence_status:string}} RecordView */

export class WorkspaceError extends Error {
  constructor(status) {
    super(`Workspace response ${status}`);
    this.status = status;
  }
}

async function json(path, options) {
  const response = await fetch(path, { cache: "no-store", credentials: "same-origin", ...options });
  if (!response.ok) throw new WorkspaceError(response.status);
  return response.status === 204 ? null : response.json();
}

function changeStamp() {
  try {
    return localStorage.getItem(changeKey);
  } catch {
    return null;
  }
}

function notifyChange() {
  const stamp = crypto.randomUUID();
  try {
    localStorage.setItem(changeKey, stamp);
  } catch {
    // A storage policy can block this signal. Keep the live server check.
  }
  channel?.postMessage(stamp);
}

export function bindPage(platform, context, onStale) {
  const stamp = changeStamp();
  const controller = new AbortController();
  const invalidate = () => {
    if (!controller.signal.aborted) {
      controller.abort();
      onStale();
    }
  };
  const assertActive = () => {
    if (changeStamp() !== stamp) invalidate();
    if (controller.signal.aborted) throw new WorkspaceError(409);
  };
  async function scoped(path, options = {}) {
    assertActive();
    const headers = new Headers(options.headers);
    headers.set("X-Workspace-Context", context);
    try {
      const value = await json(base + path, { ...options, headers, signal: controller.signal });
      assertActive();
      return value;
    } catch (error) {
      if (error.status === 401 || error.status === 409) invalidate();
      throw error;
    }
  }
  const verify = () => scoped("/" + platform + "/context");
  const fetchCurrent = async (path) => {
    const value = await scoped("/" + platform + path);
    // The cookie can rotate after a response left the server and before it arrived.
    await verify();
    assertActive();
    return value;
  };
  addEventListener("storage", (event) => {
    if (event.key === changeKey || event.key === null) {
      if (changeStamp() !== stamp) invalidate();
    }
  });
  channel?.addEventListener("message", (event) => {
    if (event.data !== stamp) invalidate();
  });
  addEventListener("focus", () => { verify().catch(() => {}); });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) verify().catch(() => {});
  });
  return {
    fetchCurrent,
    verify,
    assertCurrent: assertActive,
    async signOut() {
      await scoped("/session", {
        method: "DELETE", headers: { "Content-Type": "application/json" }, body: "{}",
      });
      notifyChange();
    },
  };
}

function session(value) {
  return value?.kind === "session" && id.test(value.id) && typeof value.label === "string" &&
    capture.includes(value.status) && processing.includes(value.processing_status);
}

/** @returns {Promise<Session[]>} */
export async function recentSessions(page) {
  const value = await page.fetchCurrent("/overview");
  if (value?.source !== "scoped_development" || !Array.isArray(value.sessions) ||
      value.sessions.length > 6 || !value.sessions.every(session)) throw new WorkspaceError(502);
  return value.sessions;
}

const recordChecks = {
  session,
  model: (value) => typeof value.model_key === "string" && typeof value.model_revision === "string",
  configuration: (value) => typeof value.profile_id === "string" && typeof value.revision === "string" && revision.test(value.revision),
  job: (value) => [value.session_id, value.model_id, value.config_id].every((value) => id.test(value)),
  result: (value) => id.test(value.session_id) && typeof value.revision === "string" && revision.test(value.revision) &&
    ["staged", "incomplete", "evidence_complete"].includes(value.evidence_status),
};

/** @returns {Promise<RecordView>} */
export async function findRecord(page, kind, recordId) {
  if (!id.test(recordId) || !Object.hasOwn(recordChecks, kind)) throw new WorkspaceError(422);
  const value = await page.fetchCurrent(`/records/${kind}/${recordId}`);
  if (value?.id !== recordId || value.kind !== kind || !recordChecks[kind](value)) throw new WorkspaceError(502);
  return value;
}

export async function readiness(page) {
  const value = await page.fetchCurrent("/readiness");
  if (value?.status !== "ready") throw new WorkspaceError(503);
}

export async function signIn({ platform, scope, token }) {
  const expected = { research: "/ai", control: "/control", restaurant: `/restaurants/${scope}` };
  const value = await json(`${base}/session`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ platform, scope, token }),
  });
  if (!Object.hasOwn(expected, platform) || value?.path !== expected[platform]) throw new WorkspaceError(502);
  notifyChange();
  return value.path;
}
