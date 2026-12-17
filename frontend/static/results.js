// One result page: pick a photo to see it before and after processing, add photos to the same
// session, run the same photos with another version, and open a run comparison.

const context = () => document.querySelector('meta[name="workspace-context"]').content;

function base64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(",", 2)[1]);
    reader.onerror = () => reject(new Error("Could not read one of the selected photos."));
    reader.readAsDataURL(file);
  });
}

async function start(body, status) {
  const response = await fetch("/api/v1/workspace/research/generation", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Workspace-Context": context() },
    body: JSON.stringify(body),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.message || "The request could not be started.");
  status.textContent = "Started. Opening the new result…";
  window.location.assign(result.url);
}

// Photo strip → the original and processed images in the flow above.
for (const pick of document.querySelectorAll("[data-photo]")) {
  pick.addEventListener("click", () => {
    const index = pick.dataset.photo;
    for (const other of document.querySelectorAll("[data-photo]")) {
      other.setAttribute("aria-pressed", String(other === pick));
    }
    for (const image of document.querySelectorAll("[data-flow]")) {
      image.src = image.src.replace(/\/\d+$/, "/" + index);
      image.alt = image.alt.replace(/\d+$/, String(Number(index) + 1));
    }
    document.querySelector(".flow")?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  });
}

// Same session: this run's photos plus the new ones; the earlier result is kept.
const add = document.querySelector("[data-add]");
if (add) {
  const status = add.querySelector("[data-add-status]");
  const button = add.querySelector("[data-add-start]");
  button.addEventListener("click", async () => {
    const files = Array.from(add.querySelector("input[type=file]").files);
    if (!files.length) {
      status.textContent = "Choose at least one JPEG photo of the same dish.";
      return;
    }
    if (files.some((file) => file.size > 8 * 1024 ** 2)) {
      status.textContent = "Each photo must be a JPEG under 8 MiB.";
      return;
    }
    button.disabled = true;
    status.textContent = "Submitting photos…";
    try {
      const photos = [];
      for (const file of files) photos.push(await base64(file));
      await start({ level: add.dataset.level, parent: add.dataset.parent, photos }, status);
    } catch (error) {
      status.textContent = error.message;
      button.disabled = false;
    }
  });
}

// Same photos, another version.
const rerunStatus = document.querySelector("[data-rerun-status]");
for (const button of document.querySelectorAll("[data-rerun]")) {
  button.addEventListener("click", async () => {
    button.disabled = true;
    rerunStatus.textContent = "Starting…";
    try {
      await start(
        {
          level: button.dataset.level,
          source: button.dataset.source,
          source_level: button.dataset.sourceLevel,
        },
        rerunStatus,
      );
    } catch (error) {
      rerunStatus.textContent = error.message;
      button.disabled = false;
    }
  });
}

// Compare page: two runs → their comparison.
const picker = document.querySelector("[data-run-compare]");
if (picker) {
  const a = picker.querySelector("#run-a");
  const b = picker.querySelector("#run-b");
  if (b.options.length > 1 && a.value === b.value) b.selectedIndex = 1;
  document.querySelector("[data-run-compare-open]").addEventListener("click", () => {
    const query = new URLSearchParams({ a: a.value, b: b.value });
    window.location.assign("/ai/compare?" + query);
  });
}

// While the engine runs, check the status and reload when it finishes.
const running = document.querySelector("[data-run]");
async function poll() {
  try {
    const response = await fetch("/api/v1/workspace/research/generation/" + running.dataset.run, {
      headers: { "X-Workspace-Context": context() },
    });
    if (!response.ok) throw new Error("Run status is unavailable. Refresh to retry.");
    if ((await response.json()).status !== "processing") {
      window.location.reload();
      return;
    }
    window.setTimeout(poll, 2000);
  } catch (error) {
    document.querySelector("#generation-status").textContent = error.message;
  }
}
if (running) window.setTimeout(poll, 1000);
