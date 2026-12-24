import { bindPage, findRecord, integratedEvidence, operationalEvidence, readiness, recentSessions } from "./api.js";
import { bindCaptureReview } from "./capture-review.js";
import { bindDriveReview } from "./drive-review.js";

const platform = document.body.dataset.platform;
const idPattern = /^[a-f0-9]{32}$/;

addEventListener("pageshow", (event) => {
  if (event.persisted) location.reload();
});

const copy = {
  open: "Open", closed: "Closed", capture_only: "Capture only", awaiting_capture: "Awaiting capture",
  incomplete: "Incomplete", complete: "Complete", staged: "Staged", evidence_complete: "Evidence complete",
  empty: "There are no sessions in this view yet.", unavailable: "This service is unavailable. Try again.",
  missing: "No record was found in your authorized view.",
  restricted: "Your workspace credentials do not allow this operation.",
};

function errorMessage(error) {
  return ({ 403: copy.restricted, 404: copy.missing })[error.status] ?? copy.unavailable;
}

function element(name, text, className) {
  const node = document.createElement(name);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function clearWorkspace() {
  stopSessionUpdates?.();
  captureReview?.reset();
  resetDriveReview?.();
  const content = document.getElementById("main-content");
  const panel = element("section", undefined, "panel context-panel");
  const reload = element("a", "Reload workspace", "button");
  reload.href = location.pathname;
  const message = element("p", "Workspace records were cleared. Reload after checking the local preview is running.");
  message.id = "workspace-context-message";
  reload.setAttribute("aria-describedby", message.id);
  panel.append(element("h1", "Workspace context changed"), message, reload);
  content.replaceChildren(panel);
  document.getElementById("workspace-nav")?.remove();
  document.querySelector(".nav-toggle")?.remove();
  document.querySelector('meta[name="workspace-context"]')?.remove();
  document.querySelector(".location b").textContent = "Workspace access";
  document.title = "Workspace context changed | MenuAR AI";
  document.body.classList.replace("with-sidebar", "without-sidebar");
  if (document.hasFocus()) reload.focus({ preventScroll: true });
}

const context = document.querySelector('meta[name="workspace-context"]')?.content;
const page = context ? bindPage(platform, context, clearWorkspace) : null;
const diagnosticPanel = document.querySelector("[data-capture-diagnostics]");
const fixtureSession = (capture) =>
  platform === "research" && capture?.adapter === "stage09-prism" ? capture.session_id : null;
const captureReview = page && diagnosticPanel && bindCaptureReview(diagnosticPanel, page, async () =>
  fixtureSession((await integratedEvidence(page, platform))?.capture));
const drivePanel = document.querySelector("[data-drive-review]");
const resetDriveReview = page && platform === "control" && drivePanel
  ? bindDriveReview(drivePanel, page)
  : null;
if (captureReview) {
  addEventListener("focus", captureReview.recheck);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) void captureReview.recheck();
  });
  addEventListener("pagehide", captureReview.reset);
}

function initMenu(toggle) {
  const navigation = document.getElementById(toggle.getAttribute("aria-controls"));
  const narrow = matchMedia("(max-width: 47rem)");
  const setOpen = (open) => {
    toggle.setAttribute("aria-expanded", String(open));
    navigation.hidden = !open;
  };
  const synchronize = () => {
    toggle.hidden = !narrow.matches;
    setOpen(!narrow.matches);
  };
  toggle.addEventListener("click", () => setOpen(navigation.hidden));
  navigation.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && narrow.matches) {
      setOpen(false);
      toggle.focus();
    }
  });
  narrow.addEventListener("change", synchronize);
  synchronize();
}

let stopSessionUpdates;
const refreshSeconds = 15;
const processingTones = { complete: "good", incomplete: "warn", awaiting_capture: "info" };

function sessionRow(path, entry) {
  const item = element("li");
  const link = element("a");
  link.href = `${path}?record=${entry.id}`;
  const label = element("span", entry.label, "record-label");
  if (platform === "control") {
    const description = element("span");
    description.append(label, element("br"), element("small", `Capture ${entry.status}`));
    const tone = processingTones[entry.processing_status] ?? "neutral";
    link.append(description, element("span", copy[entry.processing_status], `badge badge--${tone}`));
  } else {
    const tone = entry.status === "open" ? "good" : "neutral";
    link.append(label, element("span", copy[entry.status], `badge badge--${tone}`));
  }
  item.append(link);
  return item;
}

function bindSessions(section) {
  const list = section.querySelector("ul");
  const status = section.querySelector("[role='status']");
  const retry = section.querySelector("[data-retry]");
  const monitor = platform === "control";
  const checked = element("p", "", "panel-kicker");
  const pause = element("button", "Pause updates", "button button--secondary");
  let paused = false;
  let pending = false;
  let failed = false;
  let stopped = false;
  let lastChecked;
  let timer;

  function showLastCheck() {
    const mode = paused ? "Updates paused" : `Updates every ${refreshSeconds} seconds`;
    checked.textContent = `Last checked at ${lastChecked} · ${mode}`;
  }

  const canRefresh = () => monitor && !paused && !document.hidden && !failed && !stopped && section.isConnected;
  async function refresh() {
    if (pending || stopped || !section.isConnected) return;
    clearTimeout(timer);
    pending = true;
    section.setAttribute("aria-busy", "true");
    retry.disabled = true;
    try {
      const sessions = await recentSessions(page);
      page.assertCurrent();
      if (stopped) return;
      failed = false;
      const focused = list.contains(document.activeElement) ? document.activeElement.href : null;
      list.replaceChildren(...sessions.map((entry) => sessionRow(section.dataset.sessions, entry)));
      list.hidden = !sessions.length;
      if (sessions.length) delete section.dataset.empty;
      else section.dataset.empty = "";
      const summary = sessions.length
        ? `${sessions.length} recent ${sessions.length === 1 ? "session" : "sessions"} loaded.`
        : copy.empty;
      if (status.textContent !== summary) status.textContent = summary;
      status.classList.toggle("visually-hidden", Boolean(sessions.length));
      retry.hidden = !monitor;
      retry.textContent = monitor ? "Refresh now" : "Retry";
      if (monitor) {
        lastChecked = new Date().toLocaleTimeString();
        showLastCheck();
      }
      if (focused) {
        const next = Array.from(list.querySelectorAll("a")).find((link) => link.href === focused);
        next?.focus({ preventScroll: true });
      }
    } catch (error) {
      failed = true;
      delete section.dataset.empty;
      list.replaceChildren();
      list.hidden = true;
      checked.textContent = "";
      status.classList.remove("visually-hidden");
      status.textContent = errorMessage(error);
      retry.textContent = "Retry";
      retry.hidden = false;
    } finally {
      pending = false;
      delete section.dataset.pending;
      retry.disabled = false;
      pause.hidden = failed;
      section.setAttribute("aria-busy", "false");
      if (canRefresh()) timer = setTimeout(refresh, refreshSeconds * 1000);
    }
  }

  retry.addEventListener("click", refresh);
  if (monitor) {
    const note = element("p", "Badges show session processing. Live engine activity is unavailable. ", "panel-kicker");
    const jobs = element("a", "View recorded job counts");
    jobs.href = "/control/monitoring";
    note.append(jobs);
    const actions = element("div", undefined, "actions");
    pause.type = "button";
    pause.hidden = true;
    actions.append(retry, pause);
    section.prepend(note);
    section.append(checked, actions);
    const resumeIfVisible = () => {
      clearTimeout(timer);
      if (canRefresh()) void refresh();
    };
    pause.addEventListener("click", () => {
      paused = !paused;
      pause.textContent = paused ? "Resume updates" : "Pause updates";
      showLastCheck();
      resumeIfVisible();
    });
    document.addEventListener("visibilitychange", resumeIfVisible);
    stopSessionUpdates = () => {
      stopped = true;
      clearTimeout(timer);
      document.removeEventListener("visibilitychange", resumeIfVisible);
    };
    addEventListener("pagehide", stopSessionUpdates, { once: true });
  }
  void refresh();
}

const labels = {
  id: "Record ID", label: "Label", status: "Capture status", processing_status: "Processing status",
  model_key: "Model key", model_revision: "Model revision", profile_id: "Profile ID", revision: "Revision",
  session_id: "Session ID", model_id: "Model ID", config_id: "Configuration ID", evidence_status: "Evidence status",
};

function initLookup(form) {
  const input = form.elements.record;
  const submit = form.querySelector("button");
  const container = form.parentElement;
  const output = container.querySelector("[data-record-output]");
  const status = container.querySelector("[data-lookup-status]");
  const load = async () => {
    output.hidden = true;
    output.replaceChildren();
    status.textContent = "Loading record…";
    submit.disabled = true;
    try {
      const record = await findRecord(page, form.dataset.lookup, input.value);
      page.assertCurrent();
      for (const [field, label] of Object.entries(labels)) {
        if (Object.hasOwn(record, field)) {
          const value = String(record[field]);
          const humanStatus = ["status", "processing_status", "evidence_status"].includes(field);
          output.append(element("dt", label), element("dd", humanStatus ? copy[value] ?? value : value));
        }
      }
      output.hidden = false;
      status.textContent = "Scoped development record loaded.";
    } catch (error) {
      status.textContent = errorMessage(error);
    } finally {
      submit.disabled = false;
    }
  };
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!submit.disabled) load();
  });
  const initial = new URLSearchParams(location.search).get("record");
  if (initial && idPattern.test(initial)) {
    form.closest("details")?.setAttribute("open", "");
    input.value = initial;
    load();
  }
}

async function loadReadiness(section) {
  const status = section.querySelector("[role='status']");
  const retry = section.querySelector("[data-retry]");
  section.setAttribute("aria-busy", "true");
  retry.hidden = true;
  status.textContent = "Checking readiness…";
  try {
    await readiness(page);
    page.assertCurrent();
    status.textContent = "Local storage and database are ready.";
  } catch {
    status.textContent = "Local readiness could not be confirmed.";
    retry.hidden = false;
  } finally {
    section.setAttribute("aria-busy", "false");
  }
}

function observedNumber(value, suffix = "") {
  return Number.isFinite(value) && value >= 0 ? String(value) + suffix : "Unknown";
}

async function loadOperations(section) {
  const status = section.querySelector("[role='status']");
  const output = section.querySelector("[data-measurements]");
  const history = section.querySelector("[data-request-history]");
  const events = section.querySelector("[data-request-events]");
  const button = section.querySelector("[data-refresh]");
  section.setAttribute("aria-busy", "true");
  status.textContent = "Loading operational evidence…";
  output.hidden = true;
  history.hidden = true;
  button.disabled = true;
  try {
    const report = await operationalEvidence(page);
    page.assertCurrent();
    const resources = report.resources;
    const jobs = report.jobs;
    const rows = [
      ["Local storage and database", report.readiness === "ready" ? "Ready" : "Unavailable"],
      ["Logical CPUs visible", observedNumber(resources.logical_cpu_count)],
      ["Host physical RAM", observedNumber(resources.host_ram_bytes, " bytes")],
      ["Free storage", observedNumber(resources.free_storage_bytes, " bytes")],
      ["Process CPU time", observedNumber(resources.process_cpu_seconds, " s")],
      ["Process peak resident memory", observedNumber(resources.process_peak_rss_bytes, " bytes")],
      ["CUDA execution", resources.cuda_usable === false ? "Unavailable on the installed CPU build" : "Unknown"],
      ["Committed artifact budget", observedNumber(report.committed_artifact_budget_bytes, " bytes")],
      ["Request body deadline", observedNumber(report.request_body_timeout_seconds, " s")],
      ["Owned jobs", observedNumber(jobs.jobs)],
      ["Jobs without recorded attempts", observedNumber(jobs.jobs_without_attempts)],
      ["Recorded attempts passed", observedNumber(jobs.attempts_succeeded)],
      ["Recorded attempts failed", observedNumber(jobs.attempts_failed)],
      ["Paid execution", "Blocked"],
    ];
    output.replaceChildren(...rows.flatMap(([label, value]) => [element("dt", label), element("dd", value)]));
    events.replaceChildren(...report.recent_requests.map((event) => {
      const item = element("li");
      item.append(
        element("code", event.request_id),
        element("span", String(event.status) + " / " + event.category),
        element("span", observedNumber(event.duration_ms, " ms")),
      );
      return item;
    }));
    output.hidden = false;
    history.hidden = report.recent_requests.length === 0;
    status.textContent = report.recent_requests.length ? "Local evidence loaded." : "Local evidence loaded. No scoped request events yet.";
  } catch {
    output.replaceChildren();
    events.replaceChildren();
    status.textContent = "Operational evidence is unavailable. Refresh to retry.";
  } finally {
    section.setAttribute("aria-busy", "false");
    button.disabled = false;
  }
}


const fixtureOutcomes = { collected: "Collected", unchanged: "Synthetic preview", rejected: "Rejected" };
const scoreFormat = new Intl.NumberFormat(undefined, { maximumSignificantDigits: 5 });

async function loadIntegration(section) {
  const status = section.querySelector("[role='status']");
  const details = section.querySelector("[data-integration-details]");
  const images = section.querySelector("[data-integration-images]");
  const retry = section.querySelector("[data-refresh]");
  captureReview?.reset();
  section.setAttribute("aria-busy", "true");
  details.hidden = true;
  images.hidden = true;
  details.replaceChildren();
  images.replaceChildren();
  retry.hidden = true;
  status.textContent = "Loading integration evidence…";
  try {
    const value = await integratedEvidence(page, platform);
    page.assertCurrent();
    if (!value) {
      status.textContent = "No synthetic integration run is registered in this workspace.";
      section.dataset.empty = "";
      return;
    }
    delete section.dataset.empty;
    const capture = value.capture;
    const only = section.dataset.only?.split("|");
    let rows;
    if (section.dataset.integration === "capture") {
      rows = [
        ["Capture session", capture.session_id], ["Adapter", capture.adapter],
        ["Worker job", capture.job_id], ["Model registration", capture.model_id],
        ["Configuration", capture.config_id], ["Preview result", capture.result_id],
        ["Geometry", "Authored synthetic prism"],
        ["Physical scale, final reconstruction and AR", "Unavailable"],
      ];
      images.replaceChildren(...capture.images.map((image) => {
        const item = element("li", undefined, "integration-image");
        item.dataset.captureSequence = String(image.sequence);
        item.append(
          element("strong", "Image " + image.sequence + " · " + fixtureOutcomes[image.outcome]),
          element("span", [image.revision && "Revision " + image.revision,
            image.attempts + (image.attempts === 1 ? " attempt" : " attempts"),
            image.disposition === "rejected" ? "Rejection recorded" :
              image.evidence_status === "complete" ? "Evidence complete" : "Evidence incomplete"].filter(Boolean).join(" · ")),
        );
        return item;
      }));
      images.hidden = Boolean(only);
      const session = fixtureSession(capture);
      if (session) captureReview?.activate(session, Array.from(images.children));
    } else {
      const evaluation = value.evaluation;
      if (!evaluation) {
        status.textContent = "No evaluation projection is authorized for this workspace.";
        return;
      }
      rows = [
        ["Dataset revision", String(evaluation.dataset_revision)],
        ["Training and validation", evaluation.train_samples + " train / " + evaluation.validation_samples + " validation"],
        ["Checkpoint replay", "Interrupted at " + evaluation.interrupted_epoch + ", resumed through " + evaluation.completed_epoch],
        ["Validation MAE", scoreFormat.format(evaluation.validation_mae_m) + " fixture m"],
        ["Identity baseline MAE", scoreFormat.format(evaluation.baseline_mae_m) + " fixture m"],
        ["Candidate", "Ready for review · Promotion disabled"],
      ];
      if (value.research) rows.push(
        ["Dataset artifact", value.research.dataset_id],
        ["Experiment artifact", value.research.experiment_id],
        ["Candidate artifact", value.research.candidate_id],
      );
    }
    // A page about one part of the run lists only its own rows; the whole run is on four pages.
    if (only) rows = rows.filter(([label]) => only.includes(label));
    details.replaceChildren(...rows.flatMap(([label, value]) => [element("dt", label), element("dd", value)]));
    details.hidden = false;
    status.textContent = section.dataset.integration === "evaluation" && value.evaluation_source === "authorized_synthetic_projection"
      ? "Authorized synthetic summary from research." : "Synthetic development evidence.";
  } catch (error) {
    status.textContent = errorMessage(error);
    retry.hidden = false;
  } finally {
    delete section.dataset.pending;
    section.setAttribute("aria-busy", "false");
  }
}

const menu = document.querySelector(".nav-toggle");
if (menu) initMenu(menu);
if (page) page.verify().catch(() => {});
for (const section of document.querySelectorAll("[data-sessions]")) bindSessions(section);
for (const form of document.querySelectorAll("[data-lookup]")) initLookup(form);
for (const section of document.querySelectorAll("[data-readiness]")) {
  section.querySelector("[data-retry]").addEventListener("click", () => loadReadiness(section));
  loadReadiness(section);
}
for (const section of document.querySelectorAll("[data-operations]")) {
  section.querySelector("[data-refresh]").addEventListener("click", () => loadOperations(section));
  loadOperations(section);
}
for (const section of document.querySelectorAll("[data-integration]")) {
  section.querySelector("[data-refresh]").addEventListener("click", () => loadIntegration(section));
  loadIntegration(section);
}
