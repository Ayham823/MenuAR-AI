import { bindPage, findRecord, readiness, recentSessions, signIn } from "./api.js";

const platform = document.body.dataset.platform;
const idPattern = /^[a-f0-9]{32}$/;

addEventListener("pageshow", (event) => {
  if (event.persisted) location.reload();
});

const copy = {
  open: "Open", closed: "Closed", capture_only: "Capture only", awaiting_capture: "Awaiting capture",
  incomplete: "Incomplete", complete: "Complete", staged: "Staged", evidence_complete: "Evidence complete",
  empty: "There are no sessions in this view yet.", unavailable: "This service is unavailable. Try again.",
  signIn: "Sign in to view this workspace.", missing: "No record was found in your authorized view.",
  restricted: "Your workspace credentials do not allow this operation.",
};

function errorMessage(error) {
  return ({ 401: copy.signIn, 403: copy.restricted, 404: copy.missing })[error.status] ?? copy.unavailable;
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
  const actions = element("div", undefined, "context-actions");
  const reload = element("a", "Reload workspace", "button");
  reload.href = location.pathname;
  const signIn = element("a", "Go to sign-in", "button button--secondary");
  signIn.href = "/workspace/sign-in?platform=" + encodeURIComponent(platform);
  const message = element("p", "Workspace records were cleared. Reload the page or sign in to continue.");
  message.id = "workspace-context-message";
  reload.setAttribute("aria-describedby", message.id);
  actions.append(reload, signIn);
  panel.append(element("h1", "Workspace context changed"), message, actions);
  content.replaceChildren(panel);
  document.getElementById("workspace-nav")?.remove();
  document.querySelector(".nav-toggle")?.remove();
  document.querySelector("[data-sign-out]")?.remove();
  document.querySelector('meta[name="workspace-context"]')?.remove();
  document.querySelector("[data-account-status]").textContent = "";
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

function initSignIn(form) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = form.querySelector("button");
    const status = form.querySelector("[data-sign-in-status]");
    submit.disabled = true;
    status.textContent = "Signing in…";
    try {
      const path = await signIn(Object.fromEntries(new FormData(form)));
      form.reset();
      location.assign(path);
    } catch {
      form.elements.token.value = "";
      status.textContent = "Sign-in failed. Check your workspace, scope and access token, then try again.";
      form.elements.token.focus();
    } finally {
      submit.disabled = false;
    }
  });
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
const signInForm = document.querySelector("[data-sign-in]");
if (signInForm) initSignIn(signInForm);
const signOutButton = document.querySelector("[data-sign-out]");
if (signOutButton) signOutButton.addEventListener("click", async () => {
  signOutButton.disabled = true;
  try {
    await page.signOut();
    location.assign("/workspace/sign-in");
  } catch {
    document.querySelector("[data-account-status]").textContent = "Sign-out failed. Try again.";
    signOutButton.disabled = false;
  }
});
