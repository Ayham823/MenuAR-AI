import { bindPage, findRecord, integratedEvidence, operationalEvidence, readiness, recentSessions } from "./api.js";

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

async function loadSessions(section) {
  const list = section.querySelector("ul");
  const status = section.querySelector("[role='status']");
  const retry = section.querySelector("[data-retry]");
  section.setAttribute("aria-busy", "true");
  retry.hidden = true;
  list.hidden = true;
  status.hidden = false;
  status.classList.remove("visually-hidden");
  status.textContent = "Loading sessions…";
  try {
    const sessions = await recentSessions(page);
    page.assertCurrent();
    if (sessions.length === 0) {
      status.textContent = copy.empty;
      return;
    }
    const rows = sessions.map((entry) => {
      const item = element("li");
      const link = element("a");
      link.href = `${section.dataset.sessions}?record=${entry.id}`;
      const label = element("span", entry.label, "record-label");
      const state = element("span", copy[entry.status], `badge badge--${entry.status === "open" ? "good" : "neutral"}`);
      link.append(label, state);
      item.append(link);
      return item;
    });
    list.replaceChildren(...rows);
    list.hidden = false;
    status.textContent = `${sessions.length} recent ${sessions.length === 1 ? "session" : "sessions"} loaded.`;
    status.classList.add("visually-hidden");
  } catch (error) {
    status.textContent = errorMessage(error);
    retry.hidden = false;
  } finally {
    section.setAttribute("aria-busy", "false");
  }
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
      return;
    }
    const capture = value.capture;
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
                if (platform === "research") {
          const thumb = document.createElement("img");
          thumb.src = `/workspace-static/demo-thumbs/view-${image.sequence}.png`;
          thumb.alt = `Synthetic capture, view ${image.sequence}`;
          thumb.width = 96;
          thumb.height = 72;
          item.classList.add("with-thumbnail");
          item.append(thumb);
        }
        item.append(
          element("strong", "Image " + image.sequence + " · " + fixtureOutcomes[image.outcome]),
          element("span", [image.revision && "Revision " + image.revision,
            image.attempts + (image.attempts === 1 ? " attempt" : " attempts"),
            image.disposition === "rejected" ? "Rejection recorded" :
              image.evidence_status === "complete" ? "Evidence complete" : "Evidence incomplete"].filter(Boolean).join(" · ")),
        );
        return item;
      }));
      images.hidden = false;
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
    details.replaceChildren(...rows.flatMap(([label, value]) => [element("dt", label), element("dd", value)]));
    details.hidden = false;
    status.textContent = section.dataset.integration === "evaluation" && value.evaluation_source === "authorized_synthetic_projection"
      ? "Authorized synthetic summary from research." : "Synthetic development evidence.";
  } catch (error) {
    status.textContent = errorMessage(error);
    retry.hidden = false;
  } finally {
    section.setAttribute("aria-busy", "false");
  }
}

const menu = document.querySelector(".nav-toggle");
if (menu) initMenu(menu);
if (page) page.verify().catch(() => {});
for (const section of document.querySelectorAll("[data-sessions]")) {
  section.querySelector("[data-retry]").addEventListener("click", () => loadSessions(section));
  loadSessions(section);
}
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
const studio = document.querySelector('[data-integration="capture"]');
if (platform === "research" && studio) {
  const seen = new Set();
  const label = element("label", "Try a photo to check for duplicates ");
  const picker = document.createElement("input");
  picker.type = "file";
  picker.accept = "image/*";

  const message = element("p", "");
  message.setAttribute("role", "status");
  label.append(picker);
  studio.after(label, message);

  picker.addEventListener("change", async () => {
    const file = picker.files[0];
    if (!file) return;
    picker.disabled = true;

    try {
      const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
      const key = new Uint8Array(digest).join(",");

      message.textContent = seen.has(key)
        ? "Duplicate file. Try another angle."
        : "New file. Passed the duplicate check.";

      const lighting = await checkLighting(file);
seen.add(key);
message.textContent += " " + lighting;
    } catch {
      message.textContent = "Could not read this file. Try again.";
    } finally {
      picker.value = "";
      picker.disabled = false;
    }
  });
}
async function checkLighting(file) {
  const size = 32;
  const bitmap = await createImageBitmap(file, { resizeWidth: size, resizeHeight: size });
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext("2d");

  try {
    ctx.drawImage(bitmap, 0, 0);
  } finally {
    bitmap.close();
  }

  const pixels = ctx.getImageData(0, 0, size, size).data;
  let total = 0;
  let weight = 0;

  for (let i = 0; i < pixels.length; i += 4) {
    const alpha = pixels[i + 3] / 255;
    const brightness = 0.299 * pixels[i] + 0.587 * pixels[i + 1] + 0.114 * pixels[i + 2];
    total += brightness * alpha;
    weight += alpha;
  }

  if (weight === 0) return "No visible pixels. Choose another photo.";

  const score = Math.round(total / weight);
  if (score < 35) return `Very dark (${score}/255). Try more light.`;
  if (score > 225) return `Very bright (${score}/255). Try softer light.`;
  return `Lighting check passed (${score}/255).`;
}