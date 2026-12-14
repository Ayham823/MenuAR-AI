/** Stage 07 version 1 projection adapter. Canonical bearer credentials stay server-side. */
const base = "/api/v1/workspace";
const id = /^[a-f0-9]{32}$/;
const revision = /^[1-9][0-9]{0,18}$/;
const capture = ["open", "closed"];
const processing = ["capture_only", "awaiting_capture", "incomplete", "complete"];

/** @typedef {{kind:"session",id:string,label:string,status:string,processing_status:string}} Session */
/** @typedef {Session | {kind:"model",id:string,model_key:string,model_revision:string} | {kind:"configuration",id:string,profile_id:string,revision:string} | {kind:"job",id:string,session_id:string,model_id:string,config_id:string} | {kind:"result",id:string,session_id:string,revision:string,evidence_status:string}} RecordView */

export class WorkspaceError extends Error {
  constructor(status, code) {
    super(`Workspace response ${status}`);
    this.status = status;
    this.code = code;
  }
}

async function json(path, options) {
  const response = await fetch(path, { cache: "no-store", credentials: "omit", ...options });
  if (!response.ok) {
    const value = await response.json().catch(() => null);
    throw new WorkspaceError(response.status, value?.error?.code);
  }
  return response.status === 204 ? null : response.json();
}

export function bindPage(platform, context, onStale) {
  const controller = new AbortController();
  const invalidate = () => {
    if (!controller.signal.aborted) {
      controller.abort();
      onStale();
    }
  };
  const assertActive = () => {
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
      if (error.status === 409 || error.code === "workspace_access_unavailable") invalidate();
      throw error;
    }
  }
  const verify = () => scoped("/" + platform + "/context");
  const fetchCurrent = async (path, options) => {
    const value = await scoped("/" + platform + path, options);
    // An older response can arrive after the server context has changed.
    await verify();
    assertActive();
    return value;
  };
  addEventListener("focus", () => { verify().catch(() => {}); });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) verify().catch(() => {});
  });
  return {
    fetchCurrent,
    verify,
    assertCurrent: assertActive,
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

export async function operationalEvidence(page) {
  const value = await page.fetchCurrent("/operations");
  if (value?.version !== 1 || !["ready", "unavailable"].includes(value.readiness) ||
      value.paid_compute !== "blocked" || !value.resources || !value.jobs ||
      !Array.isArray(value.recent_requests) || value.recent_requests.length > 12 ||
      !value.recent_requests.every((event) =>
        id.test(event?.request_id) && Number.isInteger(event.status) &&
        event.status >= 100 && event.status <= 599 && Number.isFinite(event.duration_ms) &&
        ["ok", "access", "missing", "timeout", "conflict", "budget", "invalid", "unavailable", "internal"].includes(event.category))) {
    throw new WorkspaceError(502);
  }
  return value;
}

export async function integratedEvidence(page, platform) {
  const value = await page.fetchCurrent("/integration");
  if (value === null) return null;
  const item = value?.capture;
  const evidence = value?.evaluation;
  const validCapture = item && [item.session_id, item.result_id, item.model_id, item.config_id, item.job_id]
    .every((key) => id.test(key)) &&
    ["stage09-prism", "stage09-wide-prism"].includes(item.adapter) &&
    item.preview === "authored_synthetic" &&
    [item.physical_scale, item.final_reconstruction, item.ar].every((status) => status === "unavailable") &&
    Array.isArray(item.images) && item.images.length === 3 &&
    item.images.every((image, index) => image?.sequence === index + 1 &&
      [1, 2, null].includes(image.revision) &&
      ["accepted", "rejected"].includes(image.disposition) &&
      ["collected", "unchanged", "rejected"].includes(image.outcome) &&
      ["complete", "incomplete"].includes(image.evidence_status) &&
      Number.isInteger(image.attempts) && image.attempts >= 1 && image.attempts <= 3);
  const validEvaluation = evidence === null ? value?.evaluation_source === null :
    evidence && value.evaluation_source === (platform === "control" ? "authorized_synthetic_projection" : "research_scope") &&
    [evidence.dataset_revision, evidence.train_samples, evidence.validation_samples, evidence.interrupted_epoch,
      evidence.completed_epoch].every((number) => Number.isInteger(number) && number > 0) &&
    [evidence.validation_mae_m, evidence.baseline_mae_m].every((number) => Number.isFinite(number) && number >= 0) &&
    evidence.evidence === "ready_for_review" && evidence.promotion === "synthetic_only_no_promotion";
  const pins = value?.research;
  const validPins = platform === "control" ? pins === null :
    pins && [pins.dataset_id, pins.experiment_id, pins.candidate_id].every((key) => id.test(key));
  if (value?.version !== 1 || value.source !== "authored_synthetic" ||
      !validCapture || !validEvaluation || !validPins) throw new WorkspaceError(502);
  return value;
}
