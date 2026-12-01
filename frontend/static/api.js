/** Stage 07 version 1 projection adapter. Canonical bearer credentials stay server-side. */
const base = "/api/v1/workspace";
const id = /^[a-f0-9]{32}$/;
const revision = /^[1-9][0-9]{0,18}$/;
const capture = ["open", "closed"];
const processing = ["capture_only", "awaiting_capture", "incomplete", "complete"];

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

function session(value) {
  return value?.kind === "session" && id.test(value.id) && typeof value.label === "string" &&
    capture.includes(value.status) && processing.includes(value.processing_status);
}

/** @returns {Promise<Session[]>} */
export async function recentSessions(platform) {
  const value = await json(`${base}/${platform}/overview`);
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
export async function findRecord(platform, kind, recordId) {
  if (!id.test(recordId) || !Object.hasOwn(recordChecks, kind)) throw new WorkspaceError(422);
  const value = await json(`${base}/${platform}/records/${kind}/${recordId}`);
  if (value?.id !== recordId || value.kind !== kind || !recordChecks[kind](value)) throw new WorkspaceError(502);
  return value;
}

export async function readiness() {
  const value = await json("/health/ready");
  if (value?.status !== "ready") throw new WorkspaceError(503);
}

export async function signIn({ platform, scope, token }) {
  const expected = { research: "/ai", control: "/control", restaurant: `/restaurants/${scope}` };
  const value = await json(`${base}/session`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ platform, scope, token }),
  });
  if (!Object.hasOwn(expected, platform) || value?.path !== expected[platform]) throw new WorkspaceError(502);
  return value.path;
}

export async function signOut() {
  await json(`${base}/session`, {
    method: "DELETE", headers: { "Content-Type": "application/json" }, body: "{}",
  });
}
